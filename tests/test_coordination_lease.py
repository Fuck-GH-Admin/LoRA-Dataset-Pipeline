"""Interrupted checkpoints, session receipts and capacity-limited follow-up slots."""
import concurrent.futures
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from test_coordination_v2 import Core, ProtocolError, RID, SHA, author, bundle, fake_verify, reserve_all
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/vocab"))
import coordinator_v2_cli as coordinator
import worker_v2_cli as worker


class WorkerLeaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "lease.sqlite3"
        self.now = 100000.0
        self.core = Core(self.path, clock=lambda: self.now)
        self.addCleanup(self.core.close)
        self.core.bootstrap()
        self.core.open_round(RID, SHA, "b" * 40, [])

    def publish(self, sizes):
        catalog = [author(aid, (n,)) for aid, n in enumerate(sizes, 1)]
        entries = reserve_all(self.core, catalog)
        fake_verify(self.core, entries)
        return {entry["author_id"]: entry["task_ids"][0] for entry in entries}

    def submit(self, task):
        rows = [bundle(task["author_id"], page["work_id"], page["page"]) for page in task["scope"]["pages"]]
        self.core.save(RID, task["id"], task["owner"], task["epoch"], rows, True, "fixture")

    def archive(self, task):
        with self.core.tx():
            self.core.mark_batch_archived(RID, task["owner"], task["id"], task["epoch"])

    def test_capacity_zero_cannot_close_an_unfinished_or_submitted_unarchived_slot(self):
        ids = self.publish([1, 27])
        state = lambda: self.core.session_state(RID, "batch")
        self.assertEqual(state()["status"], "not_started")
        task = self.core.claim_batch(RID, "batch", 1, [ids[1]])
        self.assertTrue(state()["has_active_lease"])
        with self.assertRaises(ProtocolError):
            self.core.claim_batch(RID, "batch", 2, [], 0)
        self.submit(task)
        self.assertEqual(state()["status"], "submitted")
        self.assertFalse(state()["archive_handled"])
        with self.assertRaises(ProtocolError):
            self.core.claim_batch(RID, "batch", 2, [], 0)
        self.archive(task)
        self.assertTrue(state()["archive_handled"])
        closed = self.core.claim_batch(RID, "batch", 2, [ids[2]], 0)
        self.assertEqual((closed["status"], closed["reason"]), ("batch_complete", "session_capacity"))
        self.assertEqual(self.core.claim_batch(RID, "batch", 2, [ids[2]]), closed)
        self.assertEqual(state()["status"], "batch_complete")
        self.assertFalse(state()["has_active_lease"])
        self.assertEqual(self.core.status()["tasks"]["ready"], 1)

    def test_cap_measures_outstanding_pages_and_preserves_full_scope_limits(self):
        ids = self.publish([1, 27, 30, 27])
        for aid, count in ((2, 25), (3, 29)):
            partial = self.core.claim(RID, str(aid), [ids[aid]])
            args = (RID, partial["id"], partial["owner"], partial["epoch"])
            points = [bundle(aid, p["work_id"], p["page"]) for p in partial["scope"]["pages"][:count]]
            self.core.save(*args, points)
            self.core.release(*args, "paused")
        first = self.core.claim_batch(RID, "batch", 1, [ids[1]])
        self.submit(first)
        self.archive(first)
        second = self.core.claim_batch(RID, "batch", 2, [ids[2], ids[3], ids[4]], 2)
        self.assertEqual(second["id"], ids[2])
        self.assertEqual(len(second["remaining"]), 2)
        self.assertEqual(second["batch"]["pages"], 28)
        self.assertEqual(self.core.claim_batch(RID, "batch", 2, [], 0), second)
        self.submit(second)
        self.archive(second)
        result = self.core.claim_batch(RID, "batch", 3, [ids[3], ids[4]], 2)
        self.assertEqual(result["reason"], "no_fit_within_capacity")

    def test_same_slot_close_racing_claim_has_one_outcome(self):
        ids = self.publish([1, 5])
        first = self.core.claim_batch(RID, "batch", 1, [ids[1]])
        self.submit(first)
        self.archive(first)
        barrier = threading.Barrier(2, timeout=10)

        def request(capacity):
            conn = Core(self.path, clock=lambda: self.now)
            try:
                barrier.wait()
                return conn.claim_batch(RID, "batch", 2, [ids[2]], capacity)
            finally:
                conn.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.map(request, (0, 5))
        self.assertEqual(a, b)
        active = a["status"] == "claimed"
        self.assertEqual(self.core.session_state(RID, "batch")["has_active_lease"], active)
        self.assertEqual(self.core.status()["tasks"].get("claimed", 0), int(active))

    def test_duplicate_checkpoint_does_not_renew_and_delayed_retry_after_submit_is_read_only(self):
        tid = self.publish([2])[1]
        t = self.core.claim_batch(RID, "batch", 1, [tid])
        args = (RID, tid, "batch", t["epoch"])
        first = bundle(1, 101, 0)
        saved = self.core.save(*args, [first])
        self.now += 60
        with self.assertRaises(ProtocolError):
            self.core.save(*args, [])
        replay = self.core.save(*args, [first])
        self.assertEqual(saved["lease"], replay["lease"])
        events = self.core.db.execute("SELECT count(*) FROM events WHERE action='checkpoint'").fetchone()[0]
        self.assertEqual(events, 1)
        self.core.save(*args, [bundle(1, 101, 1)], True, "report")
        self.assertEqual(self.core.save(*args, [first])["status"], "submitted")
        first["refined"]["caption"] = "conflict"
        with self.assertRaises(ProtocolError):
            self.core.save(*args, [first])
        state = self.core.session_state(RID, "batch")
        self.assertEqual((state["saved_pages"], state["remaining_pages"], state["has_active_lease"]), (2, 0, False))

    def test_read_only_receipts_follow_release_expiry_and_fencing(self):
        tid = self.publish([2])[1]
        old = self.core.claim(RID, "legacy", [tid])
        self.core.save(RID, tid, "legacy", old["epoch"], [bundle(1, 101, 0)])
        self.now += 10800
        state = self.core.session_state(RID, "legacy")
        self.assertEqual((state["status"], state["saved_pages"], state["remaining_pages"]), ("expired", 1, 1))
        self.assertFalse(state["has_active_lease"])
        new = self.core.claim_batch(RID, "replacement", 1, [tid])
        self.core.save(RID, tid, "replacement", new["epoch"], [bundle(1, 101, 1)])
        old_state = self.core.session_state(RID, "legacy")
        self.assertEqual(old_state["status"], "fenced")
        self.assertNotIn("saved_pages", old_state)
        with self.assertRaises(ProtocolError):
            self.core.save(RID, tid, "legacy", old["epoch"], [bundle(1, 101, 1)])
        self.core.release(RID, tid, "replacement", new["epoch"], "interrupted")
        state = self.core.session_state(RID, "replacement")
        self.assertEqual((state["status"], state["saved_pages"], state["remaining_pages"]), ("released", 2, 0))
        self.assertFalse(state["has_active_lease"])

    def test_resume_reads_records_and_progress_from_the_same_snapshot(self):
        tid = self.publish([2])[1]
        task = self.core.claim_batch(RID, "batch", 1, [tid])
        args = (RID, tid, "batch", task["epoch"])
        self.core.save(*args, [bundle(1, 101, 0)])
        other = Core(self.path, clock=lambda: self.now)
        self.addCleanup(other.close)
        detail = self.core.detail

        def save_between_queries(row):
            snapshot = detail(row)
            other.save(*args, [bundle(1, 101, 1)])
            return snapshot

        with patch.object(self.core, "detail", side_effect=save_between_queries):
            result = worker.resume(self.core, *args)
        self.assertEqual(result["completed"], [[101, 0]])
        self.assertEqual([r["refined"]["page"] for r in result["records"]], [0])
        full = worker.resume(self.core, *args)
        self.assertEqual(full["remaining"], [])
        self.assertEqual(worker.resume(self.core, *args, keys_only=True),
                         {name: value for name, value in full.items() if name != "records"})

    def test_orphaned_archive_recovers_lost_remote_response_without_acknowledging_worker_slot(self):
        ids = self.publish([1, 2])
        t = self.core.claim_batch(RID, "batch", 1, [ids[1]])
        self.submit(t)
        self.assertEqual(coordinator.pending_archives(self.core, RID)["authors"], [1])
        root = self.path.parent
        (root / "state").mkdir()
        remote = {"tasks/registry/retained-submissions.json": b'{"submissions":[]}'}
        head = "b" * 40
        commit = "c" * 40
        patches = []
        output_exists = True

        def api(path, method="GET", body=None, missing=False):
            nonlocal head
            if path == "git/ref/heads/main":
                return {"object": {"sha": head}}
            if path == "git/commits/" + head:
                return {"tree": {"sha": "old-tree"}}
            if missing and path.startswith("contents/tasks/results/"):
                return [{"name": "refined.jsonl"}] if output_exists else None
            if path == "git/trees" and method == "POST":
                remote.update({r["path"]: r["content"].encode() for r in body["tree"]})
                return {"sha": "new-tree"}
            if path == "git/commits" and method == "POST":
                return {"sha": commit}
            if path == "git/refs/heads/main" and method == "PATCH":
                self.assertEqual(body, {"sha": commit, "force": False})
                head = commit
                patches.append(body)
                raise TimeoutError("ref update succeeded before the reply was lost")
            if path.startswith("commits?sha=" + commit):
                return [{"sha": commit}]
            self.fail(f"unexpected mocked GitHub route {method} {path}")

        def read(path, ref):
            self.assertEqual(ref, head)
            return remote[path]

        with (patch.object(coordinator, "DB", self.path), patch.object(worker, "DB", self.path),
              patch.object(coordinator, "ROOT", root), patch.object(coordinator, "gh", side_effect=api) as gh,
              patch.object(coordinator, "raw_remote", side_effect=read)):
            with self.assertRaises(ProtocolError):
                coordinator.archive_complete_author(self.core, RID, 1, "unregistered")
            with self.assertRaises(ProtocolError):
                coordinator.archive_complete_author(self.core, RID, 2, "coordinator")
            gh.assert_not_called()
            with self.assertRaisesRegex(ProtocolError, "unregistered archive output"):
                coordinator.archive_complete_author(self.core, RID, 1, "coordinator")
            self.assertEqual(patches, [])
            output_exists = False
            with self.assertRaises(TimeoutError):
                worker.archive(self.core, RID, t["id"], "batch", t["epoch"])
            self.assertEqual(coordinator.pending_archives(self.core, RID)["authors"], [1])
            # Another *registered* coordinator can recover after both original sessions exit.
            self.core.reserve(RID, "second-coord", "only-retained", [author(1)])
            receipt = coordinator.archive_complete_author(self.core, RID, 1, "second-coord")
            self.assertEqual(receipt["commit"], commit)
            self.assertFalse(self.core.session_state(RID, "batch")["archive_handled"])
            self.assertEqual(coordinator.pending_archives(self.core, RID)["authors"], [])
            self.assertEqual(worker.archive(self.core, RID, t["id"], "batch", t["epoch"]), receipt)
            self.assertTrue(self.core.session_state(RID, "batch")["archive_handled"])
            self.assertEqual(coordinator.archive_complete_author(self.core, RID, 1, "coordinator"), receipt)
            self.assertEqual(len(patches), 1)
            events = self.core.db.execute("SELECT actor FROM events WHERE action='archive'").fetchall()
            self.assertEqual([e["actor"] for e in events], ["second-coord"])
            retained = self.core.db.execute("SELECT source FROM retained WHERE author_id=1").fetchone()
            self.assertEqual(json.loads(retained["source"])["result_commit"], commit)
            remote[receipt["path"] + "refined.jsonl"] = b"corrupt readback"
            with self.assertRaisesRegex(ProtocolError, "readback mismatch"):
                coordinator.archive_complete_author(self.core, RID, 1, "coordinator")


if __name__ == "__main__":
    unittest.main()
