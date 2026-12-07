"""Task review, release receipts and coordinator decisions in isolated SQLite."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

from test_coordination_v2 import Core, ProtocolError, RID, SHA, author, bundle, fake_verify, reserve_all


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "queue.sqlite3"
        self.core = Core(self.db)
        self.addCleanup(self.core.close)
        self.core.bootstrap()
        self.core.open_round(RID, SHA, "b" * 40, [])
        # Author 1 has a 5-page task and a separate, independently claimable task.
        entries = reserve_all(self.core, [author(1, (5, 60))])
        fake_verify(self.core, entries)
        self.task, self.sibling = entries[0]["task_ids"]
        self.claim = self.core.claim_batch(RID, "worker", 1, [self.task])
        self.args = (RID, self.task, "worker", self.claim["epoch"])
        with self.core.tx():
            self.core.event(RID, "worker", "worker_resource_verified", self.task, {"epoch": self.claim["epoch"]})
        self.core.save(*self.args, [bundle(1, 101, page) for page in (1, 2, 4)])

    def test_hold_fences_writes_and_stale_claims_but_keeps_checkpoints_and_siblings(self):
        pages = [(101, 3), (101, 0)]
        receipt = self.core.release(*self.args, "review needed", review_pages=pages)
        self.assertEqual(receipt["status"], "review_required")
        self.assertEqual(self.core.release(*self.args, "review needed", review_pages=list(reversed(pages))), receipt)
        self.assertEqual(self.core.status()["saved_pages"], 3)
        held = self.core.review_queue(RID)["tasks"][0]
        self.assertEqual((held["review_pages"], held["other_pending_pages"]), ([[101, 0], [101, 3]], []))
        self.assertEqual((held["saved_pages"], held["remaining_pages"]), (3, 2))
        self.assertIsNone(self.core.claim(RID, "legacy", [self.task]))
        self.assertEqual(self.core.claim_batch(RID, "other", 1, [self.task])["status"], "empty")
        self.assertEqual(self.core.claim(RID, "sibling", [self.sibling])["id"], self.sibling)
        with self.assertRaises(ProtocolError):
            self.core.save(*self.args, [bundle(1, 101, 0)])
        with self.assertRaises(ProtocolError):
            self.core.export_author(RID, 1)

    def test_invalid_pages_do_not_release_lease(self):
        for pages in ([(999, 0)], [(101, 1)], [(101, 0), (101, 0)], [(True, 0)]):
            with self.subTest(pages=pages), self.assertRaises(ProtocolError):
                self.core.release(*self.args, "hold", review_pages=pages)
        with self.assertRaises(ProtocolError):
            self.core.release(*self.args, "hold", True, [(101, 0)])
        self.assertEqual(self.core.owned_task(*self.args)["owner"], "worker")

    def test_new_lease_cannot_request_page_review_using_prior_verification(self):
        self.core.release(*self.args, "client interruption")
        new = self.core.claim(RID, "new-worker", [self.task])
        args = (RID, self.task, "new-worker", new["epoch"])
        with self.assertRaisesRegex(ProtocolError, "independent resource verification"):
            self.core.release(*args, "metadata suspicion", review_pages=[(101, 0)])
        self.assertEqual(self.core.owned_task(*args)["owner"], "new-worker")

    def test_only_coordinator_can_resolve_current_hold_and_retry_decision(self):
        self.core.release(*self.args, "review", review_pages=[(101, 0)])
        with self.assertRaises(ProtocolError):
            self.core.resolve_review(*self.args, "clear", "incorrect role")
        operator = (RID, self.task, "coordinator", self.claim["epoch"])
        excluded = self.core.resolve_review(*operator, "exclude", "human confirmed")
        self.assertEqual(self.core.resolve_review(*operator, "exclude", "human confirmed"), excluded)
        with self.assertRaises(ProtocolError):
            self.core.resolve_review(*operator, "clear", "different instruction")
        held = self.core.review_queue(RID)["tasks"][0]
        self.assertEqual((held["status"], held["other_pending_pages"]), ("review_excluded", [[101, 3]]))
        self.assertIsNone(self.core.claim(RID, "legacy", [self.task]))
        self.assertEqual(self.core.status()["saved_pages"], 3)
        with self.assertRaises(ProtocolError):
            self.core.export_author(RID, 1)

    def test_clear_and_reassign_fences_old_review_and_old_release_retries(self):
        previous = self.core.release(*self.args, "review", review_pages=[(101, 0)])
        self.core.resolve_review(RID, self.task, "coordinator", self.claim["epoch"], "clear", "human cleared")
        fresh = self.core.claim(RID, "next", [self.task])
        self.assertEqual((fresh["epoch"], fresh["remaining"]), (self.claim["epoch"] + 1, [[101, 0], [101, 3]]))
        self.assertEqual(self.core.release(*self.args, "review", review_pages=[(101, 0)]), previous)
        with self.assertRaises(ProtocolError):
            self.core.release(*self.args, "different disposition")
        with self.assertRaises(ProtocolError):
            self.core.resolve_review(RID, self.task, "coordinator", self.claim["epoch"], "exclude", "stale")
        self.assertEqual(self.core.owned_task(RID, self.task, "next", fresh["epoch"])["owner"], "next")
        self.assertEqual(self.core.review_queue(RID)["tasks"], [])

    def test_cli_review_pages_queue_and_resolution(self):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        env = {**os.environ, "PYTHONPATH": str(scripts / "vocab")}

        def run(role, *args):
            proc = subprocess.run([sys.executable, str(scripts / (role + "_v2_cli.py")), "--db", str(self.db), *args],
                                  env=env, capture_output=True, text=True, check=True)
            return json.loads(proc.stdout)

        args = ("--round", RID, "--task", self.task, "--epoch", str(self.claim["epoch"]))
        r = run("worker", "release", *args, "--session", "worker", "--reason", "review",
                "--review-page", "101", "3", "--review-page", "101", "0")
        self.assertEqual(r["review_pages"], [[101, 0], [101, 3]])
        r = run("coordinator", "review-queue", "--round", RID)
        self.assertEqual(r["tasks"][0]["status"], "review_required")
        r = run("coordinator", "review-resolve", *args, "--session", "coordinator",
                "--reason", "human decision", "--decision", "clear")
        self.assertEqual(r["status"], "ready")

    def test_normal_and_resource_release_keep_existing_semantics(self):
        released = self.core.release(*self.args, "client unavailable")
        self.assertEqual(self.core.release(*self.args, "client unavailable"), released)
        fresh = self.core.claim(RID, "next", [self.task])
        args = (RID, self.task, "next", fresh["epoch"])
        bad = self.core.release(*args, "artifact missing", True)
        self.assertTrue(bad["resource_unavailable"])
        self.assertEqual(self.core.release(*args, "artifact missing", True), bad)
        self.assertEqual(self.core.release(*self.args, "client unavailable"), released)
        self.assertIsNone(self.core.claim(RID, "third", [self.task]))
        self.assertEqual(self.core.review_queue(RID)["tasks"], [])

    def historical_release(self):
        # Pre-upgrade ordinary release didn't put the epoch in its audit record.
        with self.core.tx():
            self.core.owned_task(*self.args)
            self.core.db.execute("UPDATE tasks SET status='ready',stage='released',owner=NULL,lease=0,reason=? WHERE id=?",
                                 ("old report", self.task))
            self.core.event(RID, "worker", "release", self.task, {"reason": "old report", "resource_unavailable": False})
            return self.core.db.execute("SELECT last_insert_rowid()").fetchone()[0]

    def test_import_requires_matching_snapshot_verification_and_registration(self):
        seq = self.historical_release()
        saved = [[101, 1], [101, 2], [101, 4]]
        pages = [[101, 0], [101, 3]]
        prefix = (RID, self.task)
        for actor, epoch, source, observed, flagged in (
            ("wrong", 1, seq, saved, pages), ("coordinator", 2, seq, saved, pages),
            ("coordinator", 1, seq - 1, saved, pages), ("coordinator", 1, seq, saved[:1], pages),
            ("coordinator", 1, seq, saved, [[101, 4]])
        ):
            with self.subTest(actor=actor, epoch=epoch, source=source), self.assertRaises(ProtocolError):
                self.core.hold_released_for_review(*prefix, actor, epoch, source, observed, flagged, "human requested review")
        self.assertEqual(self.core.status()["tasks"]["ready"], 2)
        args = (*prefix, "coordinator", 1, seq, saved, pages, "human requested review")
        receipt = self.core.hold_released_for_review(*args)
        self.assertEqual(self.core.hold_released_for_review(*args), receipt)
        queue = self.core.review_queue(RID)["tasks"]
        self.assertEqual([(x["task_id"], x["saved_pages"], x["review_pages"]) for x in queue], [(self.task, 3, pages)])
        self.assertIsNone(self.core.claim(RID, "late-worker", [self.task]))
        self.assertEqual(self.core.db.execute("SELECT count(*) FROM events WHERE action='review_import'").fetchone()[0], 1)
        self.assertEqual(self.core.resolve_review(*prefix, "coordinator", 1, "exclude", "confirmed")["status"],
                         "review_excluded")

    def test_import_cannot_confiscate_lease_or_infer_verification(self):
        seq = self.historical_release()
        args = (RID, self.task, "coordinator", 1, seq, [[101, 1], [101, 2], [101, 4]], [[101, 0]], "review")
        with self.core.tx():
            self.core.db.execute("DELETE FROM events WHERE action='worker_resource_verified'")
        with self.assertRaisesRegex(ProtocolError, "did not verify"):
            self.core.hold_released_for_review(*args)
        new = self.core.claim(RID, "claim-race-winner", [self.task])
        with self.assertRaisesRegex(ProtocolError, "epoch changed or task is owned"):
            self.core.hold_released_for_review(*args)
        self.assertEqual(self.core.owned_task(RID, self.task, "claim-race-winner", new["epoch"])["epoch"], 2)

    def test_simultaneous_legacy_hold_and_new_claim_have_only_one_winner(self):
        seq = self.historical_release()
        barrier = threading.Barrier(2, timeout=5)

        def run(kind):
            c = Core(self.db)
            try:
                barrier.wait()
                if kind == "claim":
                    return bool(c.claim(RID, "racing-worker", [self.task]))
                try:
                    c.hold_released_for_review(RID, self.task, "coordinator", 1, seq,
                                               [(101, p) for p in (1, 2, 4)], [(101, 0)], "review")
                except ProtocolError:
                    return False
                return True
            finally:
                c.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            claimed, held = pool.map(run, ("claim", "review"))
        self.assertNotEqual(claimed, held)
        state = self.core.status()["tasks"]
        self.assertEqual(state["claimed" if claimed else "review_required"], 1)
        self.assertEqual(self.core.status()["saved_pages"], 3)


if __name__ == "__main__":
    unittest.main()
