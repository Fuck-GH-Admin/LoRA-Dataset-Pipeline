"""Bound temporary cache transfers to disk capacity and verified task leases."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat

from coordination_v2 import DB, SOURCE, ProtocolError


TUNNEL_STATE = Path("/var/lib/bash-mcp")
FREE_RESERVE = 3 * 1024**3
# The tunnel keeps at most 32 jobs. Allow for pipe data still draining after flush.
PIPE_RESERVE = 32 * 1024**2


def send_temporary(load_archive, output, state_dir):
    with (state_dir / "cache-transfer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load_archive()
        if shutil.disk_usage(TUNNEL_STATE).free < FREE_RESERVE + PIPE_RESERVE + len(data):
            raise ProtocolError("insufficient temporary transfer space; acknowledge verified transfers and retry")
        output.write(data)
        output.flush()


def ack(c, rid, tid, session, epoch, pid, job):
    """Discard just the verified temporary transfer's stdout. Keep the tunnel's plan and audit metadata."""
    if c.path.resolve() != DB.resolve() or not re.fullmatch(r"[a-f0-9]{32}", job):
        raise ProtocolError("production registry and valid cache transfer job ID required")
    # A valid per-package proof survives takeover and release. Pre-upgrade events cannot authorize cleanup.
    event = c.db.execute("""SELECT detail FROM events WHERE round_id=? AND entity=? AND actor=?
                            AND action='worker_resource_verified' AND json_extract(detail,'$.epoch')=?
                            ORDER BY seq DESC LIMIT 1""", (rid, tid, session, epoch)).fetchone()
    receipt = json.loads(event[0]).get("cache_packages", {}).get(pid) if event else None
    if not receipt:
        raise ProtocolError("this lease must independently verify the cache package before acknowledgement")
    cmd = (f"python3 scripts/worker_v2_cli.py cache-read --round {rid} --task {tid} --session {session}"
           f" --epoch {epoch} --package {pid} --temporary-output")
    with contextlib.closing(sqlite3.connect((TUNNEL_STATE / "state.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("""SELECT payload,digest,state,exit_code,stdout_bytes,stdout_dropped
                            FROM plans WHERE id=?""", (job,)).fetchone()
    if row is None or row["state"] != "finished" or row["exit_code"] != 0 or row["stdout_dropped"] != 0:
        raise ProtocolError("completed cache transfer job required")
    payload = json.loads(row["payload"])
    source = SOURCE.stat()
    if (hashlib.sha256(row["payload"].encode()).hexdigest() != row["digest"] or payload["id"] != job
            or payload["command"] != cmd or payload["input"] is not None or payload["cwd"] != str(SOURCE)
            or (payload["cwd_device"], payload["cwd_inode"]) != (source.st_dev, source.st_ino)
            or payload["effective_uid"] != 0 or row["stdout_bytes"] != receipt["bytes"]):
        raise ProtocolError("job is not the exact temporary transfer for this verified lease")
    directory = TUNNEL_STATE / "jobs" / job
    if directory.resolve(strict=True) != directory:
        raise ProtocolError("unexpected transfer directory")
    stdout = directory / "stdout"
    with (c.path.parent / "cache-transfer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            fd = os.open(stdout, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            pass  # The same acknowledgement may already have removed exactly this output.
        else:
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(stream.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != receipt["bytes"]
                        or hashlib.file_digest(stream, "sha256").hexdigest() != receipt["sha256"]
                        or not os.path.samestat(info, stdout.lstat())):
                    raise ProtocolError("temporary output identity changed")
                stdout.unlink()
    return {"status": "cache_output_released", "job_id": job, "task_id": tid, "epoch": epoch, "package_id": pid}
