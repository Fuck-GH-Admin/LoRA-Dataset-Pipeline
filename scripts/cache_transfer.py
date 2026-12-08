"""Bound temporary cache transfers to disk capacity and verified task leases."""
import contextlib
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat

from coordination_v2 import DB, SOURCE, ProtocolError, obj
from server_cache import SMALL_LIMIT, cache_archive


TUNNEL_STATE = Path("/var/lib/bash-mcp")
FREE_RESERVE = 3 * 1024**3
# The tunnel keeps at most 32 jobs. Allow for pipe data still draining after flush.
PIPE_RESERVE = 32 * 1024**2
PREFIX = "python3 scripts/worker_v2_cli.py cache-read"
VIEW_PREFIX = "/opt/ppt-slide-extract/venv/bin/python3 scripts/worker_cache_chat.py view"
IDENT = r"([A-Za-z0-9][A-Za-z0-9_.-]*)"
COMMAND = re.compile(re.escape(PREFIX) + r" --round " + IDENT + r" --task " + IDENT
                     + r" --session " + IDENT + r" --epoch ([0-9]+) --package " + IDENT + r" --temporary-output")
JOB_FIELDS = "payload,digest,state,exit_code,stdout_bytes,stdout_dropped,expires"
TERMINAL = {"finished", "failed", "cancelled", "timed_out", "interrupted", "expired"}
SCAN_LIMIT = 2048
REAP_LIMIT = 32


def challenge(rid, tid, session, epoch, pid, digest):
    return hashlib.sha256(obj(["worker-cache-v1", rid, tid, session, epoch, pid, digest]).encode()).hexdigest()


@contextlib.contextmanager
def tunnel_reader():
    with contextlib.closing(sqlite3.connect((TUNNEL_STATE / "state.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        yield db


def verified_command(job, row):
    if not re.fullmatch(r"[a-f0-9]{32}", job) or row is None:
        raise ProtocolError("invalid cache transfer job")
    payload = json.loads(row["payload"])
    source = SOURCE.stat()
    if (hashlib.sha256(row["payload"].encode()).hexdigest() != row["digest"]
            or payload["id"] != job or payload["input"] is not None or payload["cwd"] != str(SOURCE)
            or (payload["cwd_device"], payload["cwd_inode"]) != (source.st_dev, source.st_ino)
            or payload["effective_uid"] != 0):
        raise ProtocolError("job is not the exact temporary transfer for this verified lease")
    return payload["command"]


def job_identity(job, row):
    match = COMMAND.fullmatch(verified_command(job, row))
    if not match:
        raise ProtocolError("job is not the exact temporary transfer for this verified lease")
    rid, tid, session, epoch, pid = match.groups()
    return rid, tid, session, int(epoch), pid


def package_for_lease(c, rid, tid, session, epoch, pid):
    row = c.db.execute("""SELECT t.owner,t.epoch,t.status,t.lease,r.active,p.evidence
        FROM tasks t JOIN rounds r ON r.id=t.round_id JOIN verified_packages p ON p.round_id=t.round_id
        WHERE t.round_id=? AND t.id=? AND p.package_id=? AND p.package_id IN
        (SELECT value FROM json_each(t.scope,'$.package_ids')) AND EXISTS
        (SELECT 1 FROM events e WHERE e.round_id=t.round_id AND e.entity=t.id AND e.action='claim'
         AND e.actor=? AND json_extract(e.detail,'$.epoch')=?)""", (rid, tid, pid, session, epoch)).fetchone()
    if row is None:
        raise ProtocolError("no matching claim and registered package for transfer")
    package = json.loads(row["evidence"])
    if (package.get("package_id") != pid or package.get("mode") != "server_cache"
            or not 0 < package["archive_bytes"] < SMALL_LIMIT or not re.fullmatch("[a-f0-9]{64}", package["archive_sha256"])):
        raise ProtocolError("unexpected cache registration")
    live = (row["active"] and row["owner"] == session and row["epoch"] == epoch
            and row["status"] in ("claimed", "running") and row["lease"] > c.clock())
    return package, live


def discard(job, row, digest, size, *, partial_source=None):
    """Unlink only the original archive (or a proven prefix after a failed job). Caller holds the cache lock."""
    directory = TUNNEL_STATE / "jobs" / job
    stdout = directory / "stdout"
    if not directory.exists():
        return
    if directory.resolve(strict=True) != directory:
        raise ProtocolError("unexpected transfer directory")
    try:
        fd = os.open(stdout, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 <= info.st_size <= size:
            raise ProtocolError("temporary output identity changed")
        fingerprint = hashlib.file_digest(stream, "sha256").hexdigest()
        if info.st_size == size:
            matches = fingerprint == digest
        elif partial_source is not None and row["state"] != "finished":
            # An interrupted tunnel may leave a partial or empty file with unfinalized byte counters.
            with cache_archive(partial_source).open("rb") as original:
                data = original.read(size + 1)
            matches = (len(data) == size and hashlib.sha256(data).hexdigest() == digest
                       and hashlib.sha256(data[:info.st_size]).hexdigest() == fingerprint)
        else:
            matches = False
        if not matches or not os.path.samestat(info, stdout.lstat()):
            raise ProtocolError("temporary output identity changed")
        stdout.unlink()


def reclaim_if_needed(c, required):
    """Discover only explicit cache-read jobs, advancing a durable rowid cursor under disk pressure."""
    if shutil.disk_usage(TUNNEL_STATE).free >= required:
        return False
    if c.path.resolve() != DB.resolve():
        raise ProtocolError("production registry required for temporary output recovery")
    with contextlib.closing(sqlite3.connect(c.path.parent / "cache-transfer-index.sqlite3")) as index, tunnel_reader() as db:
        with index:
            index.execute("CREATE TABLE IF NOT EXISTS progress (id INTEGER PRIMARY KEY, cursor INTEGER NOT NULL)")
            index.execute("CREATE TABLE IF NOT EXISTS pending (job TEXT PRIMARY KEY, checked REAL NOT NULL DEFAULT 0)")
            index.execute("INSERT OR IGNORE INTO progress VALUES(1,0)")
            cursor = index.execute("SELECT cursor FROM progress WHERE id=1").fetchone()[0]
            high = min(db.execute("SELECT coalesce(max(rowid),0) FROM plans").fetchone()[0], cursor + SCAN_LIMIT)
            if high > cursor:
                hits = db.execute("""SELECT id FROM plans WHERE rowid>? AND rowid<=?
                    AND json_extract(payload,'$.cwd')=? AND (json_extract(payload,'$.command') GLOB ?
                    OR json_extract(payload,'$.command') GLOB ?)""",
                    (cursor, high, str(SOURCE), PREFIX + " --round * --temporary-output",
                     VIEW_PREFIX + " --round * --temporary-output"))
                index.executemany("INSERT OR IGNORE INTO pending(job) VALUES(?)", hits)
                index.execute("UPDATE progress SET cursor=? WHERE id=1", (high,))
        now = c.clock()
        jobs = list(index.execute("SELECT job FROM pending ORDER BY checked,job LIMIT ?", (REAP_LIMIT,)))
        for (job,) in jobs:
            row = db.execute("SELECT " + JOB_FIELDS + " FROM plans WHERE id=?", (job,)).fetchone()
            with index:
                index.execute("UPDATE pending SET checked=? WHERE job=?", (now, job))
                if row and row["state"] not in TERMINAL:
                    if row["state"] != "previewed" or row["expires"] > now:
                        continue
                try:
                    if row["state"] in TERMINAL and verified_command(job, row).startswith(VIEW_PREFIX + " "):
                        from worker_cache_chat import discard_view
                        if not discard_view(c, job, row, abandoned_only=True):
                            continue
                    elif row["state"] in TERMINAL:
                        identity = job_identity(job, row)
                        package, live = package_for_lease(c, *identity)
                        if live:
                            continue
                        discard(job, row, package["archive_sha256"], package["archive_bytes"], partial_source=package)
                except OSError:
                    continue  # A temporary filesystem failure can be retried on the next scan.
                except (KeyError, ValueError, ProtocolError):
                    # An unprovable/unrelated output is never touched.
                    pass
                index.execute("DELETE FROM pending WHERE job=?", (job,))
            if shutil.disk_usage(TUNNEL_STATE).free >= required:
                return True
    if shutil.disk_usage(TUNNEL_STATE).free < required:
        raise ProtocolError("insufficient temporary transfer space; acknowledge received packages and retry")
    return True


def send_temporary(load_archive, output, c):
    with (c.path.parent / "cache-transfer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load_archive()
        if reclaim_if_needed(c, FREE_RESERVE + PIPE_RESERVE + len(data)):
            data = load_archive()  # Recovery can span a lease expiry; fence again before output.
        output.write(data)
        output.flush()


def ack(c, rid, tid, session, epoch, pid, job, byte_proof=None):
    """Release a received original immediately, or use the verified task's historical proof."""
    if c.path.resolve() != DB.resolve() or not re.fullmatch(r"[a-f0-9]{32}", job):
        raise ProtocolError("production registry and valid cache transfer job ID required")
    args = rid, tid, session, epoch, pid
    with tunnel_reader() as db:
        row = db.execute("SELECT " + JOB_FIELDS + " FROM plans WHERE id=?", (job,)).fetchone()
    if row is None or row["state"] != "finished" or row["exit_code"] != 0 or row["stdout_dropped"] != 0:
        raise ProtocolError("completed cache transfer job required")
    if job_identity(job, row) != args:
        raise ProtocolError("job is not the exact temporary transfer for this verified lease")
    if byte_proof is None:
        event = c.db.execute("""SELECT detail FROM events WHERE round_id=? AND entity=? AND actor=?
                                AND action='worker_resource_verified' AND json_extract(detail,'$.epoch')=?
                                ORDER BY seq DESC LIMIT 1""", (rid, tid, session, epoch)).fetchone()
        receipt = json.loads(event[0]).get("cache_packages", {}).get(pid) if event else None
        if not receipt:
            raise ProtocolError("this lease must independently verify the cache package before acknowledgement")
        digest, size = receipt["sha256"], receipt["bytes"]
    else:
        package, _ = package_for_lease(c, *args)
        digest, size = package["archive_sha256"], package["archive_bytes"]
        with cache_archive(package).open("rb") as original:
            seed = bytes.fromhex(challenge(*args, digest))
            data = original.read(size + 1)
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise ProtocolError("cache archive size or SHA-256 changed")
        expected = hashlib.sha256(seed + data).hexdigest()
        if not re.fullmatch("[a-f0-9]{64}", byte_proof) or not hmac.compare_digest(byte_proof, expected):
            raise ProtocolError("incorrect cache byte proof for transfer acknowledgement")
    if row["stdout_bytes"] != size:
        raise ProtocolError("temporary output identity changed")
    with (c.path.parent / "cache-transfer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        discard(job, row, digest, size)
    return {"status": "cache_output_released", "job_id": job, "task_id": tid, "epoch": epoch, "package_id": pid}
