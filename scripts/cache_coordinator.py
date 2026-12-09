#!/usr/bin/env python3
"""Prepare and publish complete authors from already downloaded private server ZIPs."""
import argparse
import errno
import fcntl
import hashlib
import json
import sqlite3
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

from coordination_v2 import Core, DB, RAW_RUN, ProtocolError, identity, obj, scope_keys
from coordinator_v2_cli import MANIFEST_SHA, jsonl, manifest, need, preflight_author, setup
from server_cache import CACHE_ROOT, SMALL_LIMIT, cache_archive


def inventory(c, root):
    packages = {p["package_id"]: p for p in manifest(c.source)}
    available = set()
    by_author = defaultdict(set)
    for pid, package in packages.items():
        by_author[int(package["author_id"])].add(pid)
        if package["asset_type"] == "image_zip" and 0 < package["archive_size"] < SMALL_LIMIT:
            try:
                archive = cache_archive(package, root)
            except (FileNotFoundError, ValueError):
                continue
            if (archive.parent.parent / "package.json").is_file():
                available.add(pid)
    catalog = [a for a in jsonl(c.source / "metadata/author-index.jsonl")
               if a["static_page_count"] > 0 and not a["ugoira_package_ids"]
               and set(a["package_ids"]) == by_author[a["author_id"]]
               and by_author[a["author_id"]] <= available]
    return packages, catalog


class RawIndex:
    """Keep offsets for cache candidates and read only the needed verified rows for each author."""
    def __init__(self, source, catalog):
        directory = source / "tags/raw" / RAW_RUN
        shards = json.loads((directory / "run-manifest.json").read_text())["shards"]
        self.shards = len(shards)
        wanted = {a["author_id"] for a in catalog}
        self.rows = {}
        for shard in shards:
            path = directory / shard["path"]
            digest = hashlib.sha256()
            with path.open("rb") as f:
                offset = 0
                for line in f:
                    digest.update(line)
                    row = json.loads(line)
                    if row["author_id"] in wanted:
                        key = row["work_id"], row["page"]
                        need(key not in self.rows, "duplicate raw page")
                        self.rows[key] = (path, offset, len(line), hashlib.sha256(line).digest())
                    offset += len(line)
            need(digest.hexdigest() == shard["sha256"], "raw shard digest mismatch")

    def lookup(self, keys):
        found = {}
        for key in sorted(keys & self.rows.keys()):
            path, offset, length, checksum = self.rows[key]
            with path.open("rb") as f:
                f.seek(offset)
                line = f.read(length)
            need(hashlib.sha256(line).digest() == checksum, "verified raw row changed during run")
            found[key] = json.loads(line)
        return found


def verified_packages(c, rid, aid, packages, root=None, only_packages=None):
    """Verify original cache ZIPs against this author's immutable tasks and fixed dual-model inputs."""
    from verify_v2_artifact import verify_archive
    pids, expected = set(), {}
    for task in c.task_rows(rid, aid):
        row = c.db.execute("SELECT payload FROM task_inputs WHERE task_id=?", (task["id"],)).fetchone()
        need(row, "missing preflight inputs")
        payload = json.loads(row[0])
        need(payload["scope"] == json.loads(task["scope"]), "preflight scope changed")
        pids.update(payload["scope"]["package_ids"])
        for r in payload["raw"]:
            key = r["work_id"], r["page"]
            need(key not in expected and r["author_id"] == aid, "unexpected preflight page")
            im = r["image_meta"]
            expected[key] = {"work_id": key[0], "page": key[1], "filename": r["filename"],
                             "sha256": im["sha256"], "bytes": im["size_bytes"], "width": im["width"], "height": im["height"]}
    if only_packages is not None:
        need(only_packages and only_packages <= pids, "recovery packages outside cache author scope")
        pids = only_packages
    result = []
    seen = set()
    for pid in sorted(pids):
        p = packages[pid]
        need(p["author_id"] == aid and p["asset_type"] == "image_zip" and 0 < p["archive_size"] < SMALL_LIMIT,
             "package outside static small-cache scope")
        archive = cache_archive(p, root)
        report_path = archive.parent.parent / "package.json"
        need(report_path.resolve(strict=True) == report_path and report_path.is_file(), "unsafe cache report")
        report = json.loads(report_path.read_text())
        need(report["status"] == "verified" and report["verified_volumes"] == p["volumes"]
             and all(report[k] == p[k] for k in ("package_id", "archive_name", "archive_size", "archive_sha256")),
             "cache retrieval report mismatch")
        keys = {(w["work_id"], pg["page"]) for w in p["works"] for pg in w["pages"]}
        need(keys and keys <= expected.keys() and not seen.intersection(keys), "cache package scope mismatch")
        seen.update(keys)
        entry = {"package": p, "mode": "server_cache", "artifacts": [], "run_id": None,
                 "expected_pages": [expected[k] for k in sorted(keys)]}
        # Only decoding peaks are serialized across sessions on the small server.
        with (c.path.parent / "cache-image-decode.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            proof = verify_archive(entry, archive)
        proof.update(archive_name=p["archive_name"], verification="server_cache_original_zip_byte_validation")
        result.append((pid, proof, proof["pages"]))
    if only_packages is None:
        need(seen == expected.keys(), "cache does not cover all author pages")
    return result


def op_id(rid, session, batch):
    return "cache-" + hashlib.sha256(obj([rid, session, batch]).encode()).hexdigest()[:32]


def process_author(c, rid, session, entry, packages, root, raw):
    from PIL import Image
    aid = entry["author_id"]
    a = c.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?", (rid, aid)).fetchone()
    if a["owner"] != session:
        return {"author_id": aid, "status": "transferred"}
    if a["status"] != "preparing" or (a["reason"] or "").startswith("cache deferred: "):
        return {"author_id": aid, "status": a["status"], "reason": a["reason"], "replayed": True}
    epoch = a["epoch"]
    if a["lease"] <= c.clock():
        epoch = c.recover_author(rid, aid, session)
    c.renew_author(rid, aid, session, epoch)
    tasks = c.task_rows(rid, aid)
    keys = set().union(*(scope_keys(json.loads(t["scope"])) for t in tasks))
    found = raw.lookup(keys)
    try:
        # A previously committed reservation can outlive a file. Record that as a cache fault before preflight.
        for pid in entry["package_ids"]:
            cache_archive(packages[pid], root)
        rejection = preflight_author(c, rid, session, {**entry, "epoch": epoch},
                                     [packages[pid] for pid in entry["package_ids"]], packages, found, raw.shards)
        if rejection:
            return rejection
        prepared = verified_packages(c, rid, aid, packages, root)
        state = c.publish(rid, aid, session, epoch, prepared)
        return {"author_id": aid, "epoch": epoch, "status": state, "task_ids": [t["id"] for t in tasks],
                "pages": len(keys), "packages": len(prepared), "bytes": sum(p["archive_bytes"] for _, p, _ in prepared)}
    except (ValueError, KeyError, zipfile.BadZipFile, Image.DecompressionBombError, AssertionError, ProtocolError, OSError) as exc:
        # A missing/bad cache copy does not permanently exclude an author from the ordinary source.
        if isinstance(exc, OSError) and exc.errno not in (None, errno.ENOENT):
            raise
        reason = f"{type(exc).__name__}: {str(exc)[:320]}"
        with c.tx():
            c.assert_session_open(rid, session)
            c.owned_author(rid, aid, session, epoch)
            c.db.execute("UPDATE authors SET lease=0,reason=? WHERE round_id=? AND author_id=?",
                         ("cache deferred: " + reason, rid, aid))
            c.event(rid, session, "cache_deferred", aid, {"epoch": epoch, "reason": reason})
        return {"author_id": aid, "status": "cache_deferred", "reason": reason}


def status(c, rid, catalog, session=None):
    c.active(rid)
    owned = {r["author_id"]: r for r in c.db.execute("SELECT * FROM authors WHERE round_id=?", (rid,))}
    retained = {r[0] for r in c.db.execute("SELECT author_id FROM retained")}
    deferred = {int(r[0]) for r in c.db.execute("""SELECT DISTINCT entity FROM events WHERE round_id=?
                AND actor=? AND action='cache_deferred'""", (rid, session))}
    new = recoverable = active = deferred_here = 0
    for a in catalog:
        aid = a["author_id"]
        if aid in retained:
            continue
        row = owned.get(aid)
        if row is None:
            new += 1
        elif row["status"] == "preparing":
            if row["lease"] > c.clock():
                active += 1
            elif aid in deferred:
                deferred_here += 1
            else:
                recoverable += 1
    result = {"round_id": rid, "unreserved": new, "recoverable": recoverable,
              "preparing_leased": active, "deferred_by_session": deferred_here, "available": new + recoverable}
    if session:
        events = c.db.execute("""SELECT action,entity,detail FROM events WHERE round_id=? AND actor=?
                                 AND action IN ('publish','cache_deferred','exclude','block') ORDER BY seq""",
                              (rid, session))
        sums = dict(authors=0, tasks=0, pages=0, packages=0, bytes=0)
        exceptions = []
        for event in events:
            aid = int(event["entity"])
            if event["action"] != "publish":
                exceptions.append({"author_id": aid, "status": event["action"], **json.loads(event["detail"])})
                continue
            scope = json.loads(owned[aid]["scope"])
            sums["authors"] += 1
            sums["tasks"] += json.loads(event["detail"])["tasks"]
            sums["pages"] += scope["static_page_count"]
            sums["packages"] += len(scope["package_ids"])
            sums["bytes"] += sum(r[0] for r in c.db.execute("""SELECT json_extract(evidence,'$.archive_bytes')
                                   FROM verified_packages WHERE round_id=? AND package_id IN (SELECT value FROM json_each(?))""",
                                   (rid, obj(scope["package_ids"]))))
        rows = c.db.execute("SELECT result FROM reservations WHERE round_id=? AND session=?", (rid, session))
        entries = [entry for r in rows for entry in json.loads(r[0])]
        result.update(session=session, reserved=len(entries), recovered=sum(1 for e in entries if e.get("recovered")),
                      published=sums, exceptions=exceptions)
    return result


def run(c, rid, session, root, window, max_batches):
    from verify_v2_artifact import verify_archive  # Verify the deployed verifier and Pillow before taking a lease.
    identity(session)
    c.active(rid)
    c.assert_session_open(rid, session)
    packages, catalog = inventory(c, root)
    last = c.db.execute("""SELECT detail FROM events WHERE round_id=? AND actor=? AND action='cache_batch_complete'
                           ORDER BY seq DESC LIMIT 1""", (rid, session)).fetchone()
    previous = json.loads(last[0]) if last else {}
    if previous.get("exhausted"):
        return {"status": "exhausted", **status(c, rid, catalog, session)}
    batch = previous.get("batch", 0)
    raw = None
    batches = 0
    while max_batches is None or batches < max_batches:
        batch += 1
        op = op_id(rid, session, batch)
        existing = c.db.execute("SELECT session,result FROM reservations WHERE round_id=? AND op_id=?", (rid, op)).fetchone()
        if existing:
            need(existing["session"] == session, "reservation identity collision")
            entries = json.loads(existing["result"])
        else:
            entries = c.reserve(rid, session, op, catalog, window, recover_preparing=True, recovery_source="cache") if catalog else []
        if entries and raw is None:
            raw = RawIndex(c.source, [*catalog, *entries])
        for entry in entries:
            try:
                receipt = process_author(c, rid, session, entry, packages, root, raw)
            except ProtocolError:
                c.assert_session_open(rid, session)
                owner = c.db.execute("SELECT owner FROM authors WHERE round_id=? AND author_id=?",
                                     (rid, entry["author_id"])).fetchone()
                if owner is None or owner[0] == session:
                    raise
                receipt = {"author_id": entry["author_id"], "status": "transferred"}
            print(obj({"session": session, "op": op, **receipt}), flush=True)
        with c.tx():
            c.active(rid)
            c.assert_session_open(rid, session)
            c.event(rid, session, "cache_batch_complete", op, {"batch": batch, "exhausted": not entries})
        batches += 1
        if not entries:
            return {"status": "exhausted", **status(c, rid, catalog, session)}
    return {"status": "batch_limit", **status(c, rid, catalog, session)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("run", "status"):
        cmd = sub.add_parser(command)
        cmd.add_argument("--round", required=True)
        cmd.add_argument("--session", required=command == "run")
        if command == "run":
            cmd.add_argument("--window", default=96, type=int, choices=range(16, 97), metavar="16..96")
            cmd.add_argument("--max-batches", type=int)
    args = parser.parse_args()
    c = Core(args.db)
    try:
        if args.command == "status":
            _, catalog = inventory(c, CACHE_ROOT)
            with c.snapshot():
                result = status(c, args.round, catalog, args.session)
        else:
            need(args.max_batches is None or args.max_batches > 0, "max-batches must be positive")
            identity(args.session)
            setup(c)
            name = op_id(args.round, args.session, 0) + ".lock"
            with (c.path.parent / name).open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                result = run(c, args.round, args.session, CACHE_ROOT, args.window, args.max_batches)
        print(obj(result), flush=True)
    finally:
        c.close()


if __name__ == "__main__":
    try:
        main()
    except (ProtocolError, OSError, ValueError, KeyError, sqlite3.Error) as exc:
        print(obj({"status": "error", "error": str(exc)}), file=sys.stderr)
        sys.exit(1)
