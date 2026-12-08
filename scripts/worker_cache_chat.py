#!/usr/bin/env python3
"""Verify a Worker cache lease on the server and stream one real task page to the native image tool."""
import argparse
import fcntl
import hashlib
import io
import json
import re
import sqlite3
import sys
import zipfile
from contextlib import contextmanager
from pathlib import PurePosixPath

import cache_transfer as spool
import worker_v2_cli as worker
from coordination_v2 import Core, DB, ProtocolError, key, obj, require, scope_keys

NATIVE_LIMIT = 1024 * 1024
VIEW_COMMAND = re.compile(re.escape(spool.VIEW_PREFIX) + r" --round " + spool.IDENT + r" --task " + spool.IDENT
                          + r" --session " + spool.IDENT + r" --epoch ([0-9]+) --work ([0-9]+) --page ([0-9]+)"
                          + r"(?: --crop ([0-9]+ [0-9]+ [0-9]+ [0-9]+))? --temporary-output")


@contextmanager
def decode_slot(c):
    # Use the Coordinator's existing lock to bound peak RSS across roles.
    with (c.path.parent / "cache-image-decode.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def cache_plan(c, rid, tid, session, epoch):
    c.assert_session_open(rid, session)
    plan = worker.plan(c, rid, tid, session, epoch)
    require(plan["packages"] and all(e["mode"] == "server_cache" for e in plan["packages"]),
            "server-cache Chat verification requires a cache-only assignment")
    return plan


def verify_lease(c, rid, tid, session, epoch):
    from verify_v2_artifact import verify_archive
    with decode_slot(c):
        plan = cache_plan(c, rid, tid, session, epoch)
        evidence = {field: plan[field] for field in ("round_id", "author_id", "manifest_sha256")}
        evidence["packages"] = [verify_archive(e, worker.cache_archive(e["package"])) for e in plan["packages"]]
    result = worker.verified(c, rid, tid, session, epoch, evidence)
    return {**result, "verification_method": "worker_server_cache", "scope_pages": len(scope_keys(plan["scope"]))}


def native_image(data, crop):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as source:
        if crop is None and source.format in ("PNG", "JPEG") and len(data) <= NATIVE_LIMIT:
            return data
        if crop is not None:
            left, top, right, bottom = crop
            require(0 <= left < right <= source.width and 0 <= top < bottom <= source.height,
                    "crop coordinates outside the original image")
            source = source.crop((left, top, right, bottom))
        # Keep detail for small crops. Larger pages fit the tunnel budget through resizing.
        source.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
        if "A" in source.getbands() or "transparency" in source.info:
            layer = source.convert("RGBA")
            rgb = Image.new("RGB", layer.size, "white")
            rgb.paste(layer, mask=layer.getchannel("A"))
        else:
            rgb = source.convert("RGB")
        while True:
            out = io.BytesIO()
            rgb.save(out, format="JPEG", quality=88)
            if out.tell() <= NATIVE_LIMIT:
                return out.getvalue()
            rgb.thumbnail((max(1, rgb.width * 3 // 4), max(1, rgb.height * 3 // 4)), Image.Resampling.LANCZOS)


def page_bytes(entry, expected):
    from verify_v2_artifact import safe
    package = entry["package"]
    manifest_page, = [p for w in package["works"] for p in w["pages"]
                      if (w["work_id"], p["page"]) == key(expected)]
    # Work from the same bytes we hashed, even if another process replaces the on-disk archive.
    archive = worker._cache_bytes(package, package["archive_size"])
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        members = {safe(i.filename): i for i in z.infolist() if not i.is_dir()}
        name = safe(manifest_page["path"])
        if name not in members:
            matches = [n for n in members if PurePosixPath(n).name == manifest_page["filename"]]
            require(len(matches) == 1, "missing or ambiguous verified image")
            name = matches[0]
        require(members[name].file_size == expected["bytes"], "unexpected image size")
        data = z.read(members[name])
    require(hashlib.sha256(data).hexdigest() == expected["sha256"], "source image hash changed")
    return data


def view(c, rid, tid, session, epoch, work, page, crop, output):
    args = rid, tid, session, epoch
    with decode_slot(c):
        with c.snapshot():
            plan = cache_plan(c, *args)
            require(worker.has_verification(c, *args), "verify this lease before viewing a page")
            require((work, page) in scope_keys(plan["scope"]), "page outside the active task scope")
            matches = [(e, p) for e in plan["packages"] for p in e["expected_pages"] if key(p) == (work, page)]
            require(len(matches) == 1, "page has no unique package")
            entry, expected = matches[0]
            pid = entry["package"]["package_id"]
            registration = worker.package_evidence(c, rid, pid)
        data = native_image(page_bytes(entry, expected), crop)

    # Cache reads and native image previews share one spool budget and cleanup lock.
    with (c.path.parent / "cache-transfer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        spool.reclaim_if_needed(c, spool.FREE_RESERVE + spool.PIPE_RESERVE + len(data))
        with c.tx():
            c.assert_session_open(rid, session)
            task = c.owned_task(*args)
            require((work, page) in scope_keys(json.loads(task["scope"]))
                    and worker.package_evidence(c, rid, pid) == registration, "page registration changed")
            c.event(rid, session, "worker_cache_view", tid,
                    {"epoch": epoch, "work_id": work, "page": page, "crop": crop,
                     "image_sha256": expected["sha256"], "view_sha256": hashlib.sha256(data).hexdigest(),
                     "view_bytes": len(data)})
        output.write(data)
        output.flush()


def discard_view(c, job, row, *, identity=None, abandoned_only=False):
    """Match a canonical opted-in preview against its lease/render receipt. Caller holds the spool lock."""
    match = VIEW_COMMAND.fullmatch(spool.verified_command(job, row))
    require(match, "not a temporary native page view")
    rid, tid, session, epoch, work, page, crop = match.groups()
    epoch, work, page = int(epoch), int(work), int(page)
    crop = list(map(int, crop.split())) if crop else None
    require(identity is None or identity == (rid, tid, session, epoch), "view belongs to another lease")
    if abandoned_only:
        try:
            c.assert_session_open(rid, session)
            c.owned_task(rid, tid, session, epoch)
        except ProtocolError:
            pass
        else:
            return False
    require(row["state"] == "finished" and row["exit_code"] == 0 and row["stdout_dropped"] == 0,
            "successful native image job required")
    receipts = c.db.execute("""SELECT detail FROM events WHERE round_id=? AND entity=? AND actor=?
        AND action='worker_cache_view' AND json_extract(detail,'$.epoch')=?
        AND json_extract(detail,'$.work_id')=? AND json_extract(detail,'$.page')=? ORDER BY seq DESC""",
        (rid, tid, session, epoch, work, page))
    for (detail,) in receipts:
        receipt = json.loads(detail)
        if receipt["crop"] == crop and row["stdout_bytes"] == receipt["view_bytes"]:
            spool.discard(job, row, receipt["view_sha256"], receipt["view_bytes"])
            return True
    raise ProtocolError("no matching scoped page-view receipt")


def ack_view(c, rid, tid, session, epoch, job):
    require(c.path.resolve() == spool.DB.resolve() and re.fullmatch("[a-f0-9]{32}", job),
            "production registry and valid view job required")
    with (c.path.parent / "cache-transfer.lock").open("a") as lock, spool.tunnel_reader() as db:
        fcntl.flock(lock, fcntl.LOCK_EX)
        row = db.execute("SELECT " + spool.JOB_FIELDS + " FROM plans WHERE id=?", (job,)).fetchone()
        discard_view(c, job, row, identity=(rid, tid, session, epoch))
    return {"status": "view_output_released", "job_id": job, "task_id": tid, "epoch": epoch}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("verify", "view", "ack-view"):
        cmd = sub.add_parser(name)
        for field in ("round", "task", "session"):
            cmd.add_argument("--" + field, required=True)
        cmd.add_argument("--epoch", required=True, type=int)
        if name == "view":
            cmd.add_argument("--work", required=True, type=int)
            cmd.add_argument("--page", required=True, type=int)
            cmd.add_argument("--crop", nargs=4, type=int, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
            cmd.add_argument("--temporary-output", action="store_true", required=True)
        if name == "ack-view":
            cmd.add_argument("--job", required=True)
    a = parser.parse_args()
    c = Core(DB)
    args = c, a.round, a.task, a.session, a.epoch
    try:
        if a.command == "view":
            view(*args, a.work, a.page, a.crop, sys.stdout.buffer)
            return
        result = verify_lease(*args) if a.command == "verify" else ack_view(*args, a.job)
        print(obj(result))
    finally:
        c.close()


if __name__ == "__main__":
    try:
        main()
    except (ProtocolError, ImportError, ValueError, OSError, KeyError, sqlite3.Error, zipfile.BadZipFile) as exc:
        print(obj({"status": "error", "error": str(exc)}), file=sys.stderr)
        sys.exit(1)
