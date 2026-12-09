#!/usr/bin/env python3
"""Revalidate original server archives before restoring a cache task held for a resource failure."""
import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

from cache_coordinator import verified_packages
from coordination_v2 import Core, DB, ProtocolError, obj
from coordinator_v2_cli import manifest, need, resource_hold, resource_registry_digest


def restore(c, rid, tid, session, epoch):
    def prior_receipt():
        row = c.db.execute("""SELECT detail FROM events
            WHERE round_id=? AND entity=? AND actor=? AND action='resource_restored'
              AND json_extract(detail,'$.epoch')=? AND json_extract(detail,'$.mode')='server_cache'
            ORDER BY seq DESC LIMIT 1""", (rid, tid, session, epoch)).fetchone()
        return json.loads(row[0]) if row else None

    with c.snapshot():
        c.active(rid)
        c.assert_session_open(rid, session)
        previous = prior_receipt()
        if previous:
            return previous
        task = resource_hold(c, rid, tid, session, epoch)
        pids = set(json.loads(task["scope"])["package_ids"])
        registered = c.db.execute("""SELECT package_id FROM verified_packages
            WHERE round_id=? AND package_id IN (SELECT value FROM json_each(?))""", (rid, obj(sorted(pids))))
        need(pids and {row[0] for row in registered} == pids, "task package registration missing")
        # A registered Artifact may expire while the identical original ZIP is available in cache.
        # Actual manifest, archive and every page are independently verified below.
        registry = resource_registry_digest(c, rid, pids)

    packages = {p["package_id"]: p for p in manifest(c.source) if p["package_id"] in pids}
    prepared = verified_packages(c, rid, task["author_id"], packages, only_packages=pids)
    need({pid for pid, _, _ in prepared} == pids, "restored package coverage mismatch")
    receipt = {"status": "resource_restored", "mode": "server_cache", "task_id": tid,
               "epoch": epoch, "package_ids": sorted(pids),
               "evidence_sha256": hashlib.sha256(obj([ev for _, ev, _ in prepared]).encode()).hexdigest()}
    with c.tx():
        c.active(rid)
        c.assert_session_open(rid, session)
        previous = prior_receipt()
        if previous:
            return previous
        resource_hold(c, rid, tid, session, epoch)
        need(resource_registry_digest(c, rid, pids) == registry, "package registry changed during validation")
        c.write_verified_packages(rid, prepared)
        c.db.execute("""UPDATE tasks SET status='ready',owner=NULL,lease=0,stage='resource_restored',reason=NULL
                        WHERE round_id=? AND id=?""", (rid, tid))
        c.event(rid, session, "resource_restored", tid, receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB)
    parser.add_argument("--round", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--epoch", required=True, type=int)
    args = parser.parse_args()
    c = Core(args.db)
    try:
        print(obj(restore(c, args.round, args.task, args.session, args.epoch)))
    finally:
        c.close()


if __name__ == "__main__":
    try:
        main()
    except (ProtocolError, ValueError, OSError, sqlite3.Error) as error:
        print(obj({"status": "error", "error": str(error)}), file=sys.stderr)
        sys.exit(1)
