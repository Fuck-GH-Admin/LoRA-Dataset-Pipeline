"""Worker session batching against an isolated SQLite database and synthetic resources."""
import concurrent.futures
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from test_coordination_v2 import Core, ProtocolError, RID, SHA, author, bundle, fake_verify, obj, reserve_all, scope_keys
import worker_v2_cli as worker


class WorkerBatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "batch.sqlite3"
        self.now = 100000.0
        self.core = Core(self.path, clock=lambda: self.now)
        self.addCleanup(self.core.close)
        self.core.bootstrap()
        self.core.open_round(RID, SHA, "b" * 40, [])

    def publish(self, catalog):
        entries = reserve_all(self.core, catalog)
        fake_verify(self.core, entries)
        return {entry["author_id"]: entry["task_ids"] for entry in entries}

    def claim(self, slot, eligible, session="batch"):
        return self.core.claim_batch(RID, session, slot, eligible)

    def submit(self, task):
        rows = [bundle(task["author_id"], *page) for page in scope_keys(task["scope"])]
        self.core.save(RID, task["id"], task["owner"], task["epoch"], rows, True, "Fixture")

    def acknowledge_archive(self, task):
        # Both normal archive outcomes call this hook after the real result is known.
        with self.core.tx():
            self.core.mark_batch_archived(RID, task["owner"], task["id"], task["epoch"])

    def finish(self, task):
        self.submit(task)
        self.acknowledge_archive(task)

    def test_advance_requires_submit_and_archive_and_replays_exact_slot(self):
        ids = self.publish([author(1), author(2), author(3)])
        first = self.claim(1, ids[1])
        self.assertEqual(first["id"], self.claim(1, ids[2])["id"])
        with self.assertRaises(ProtocolError):
            self.claim(2, ids[2])
        self.submit(first)
        with self.assertRaises(ProtocolError):
            self.claim(2, ids[2])
        self.acknowledge_archive(first)
        self.acknowledge_archive(first)
        with self.assertRaises(ProtocolError):
            self.claim(3, ids[3])
        second = self.claim(2, ids[2])
        self.assertEqual(second["id"], ids[2][0])
        self.assertEqual(second["batch"]["slot"], 2)
        self.assertEqual(second["batch"]["pages"], 2)
        self.assertEqual(second["batch"]["authors"], 2)
        self.assertEqual(self.claim(1, [])["id"], first["id"])
        self.assertEqual(self.claim(2, [])["id"], second["id"])
        self.assertEqual(self.core.status()["tasks"], {"submitted": 1, "claimed": 1, "ready": 1})

    def test_size_boundaries_and_replay_after_target(self):
        ids = self.publish([author(i, (n,)) for i, n in enumerate((25, 16, 15, 1, 29, 7), 1)])
        self.finish(self.claim(1, ids[1]))
        second = self.claim(2, ids[2] + ids[3])
        self.assertEqual(second["id"], ids[3][0])  # 25+16 would exceed 40
        self.assertEqual(second["batch"]["pages"], 40)
        self.finish(second)
        end = self.claim(3, ids[4])
        self.assertEqual(end["status"], "batch_complete")
        self.assertEqual(self.claim(3, ids[2]), end)
        self.finish(self.claim(1, ids[5], "target"))
        self.finish(self.claim(2, ids[6], "target"))
        self.assertEqual(self.claim(3, ids[4], "target")["status"], "batch_complete")  # exactly 36

    def test_thirty_page_and_oversized_tasks_each_run_alone(self):
        ids = self.publish([author(1, (30,)), author(2, (71,)), author(3)])
        for aid in (1, 2):
            with self.subTest(aid=aid):
                session = f"large-{aid}"
                task = self.claim(1, ids[aid], session)
                self.assertEqual(task["batch"]["pages"], len(task["scope"]["pages"]))
                self.finish(task)
                self.assertEqual(self.claim(2, ids[3], session)["status"], "batch_complete")
        self.assertEqual(self.core.status()["tasks"]["ready"], 1)

    def test_small_tail_finishes_without_taking_large_task_or_reopening_on_retry(self):
        ids = self.publish([author(1), author(2, (30,)), author(3)])
        self.finish(self.claim(1, ids[1]))
        end = self.claim(2, ids[2])
        self.assertEqual(end["status"], "batch_complete")
        self.assertEqual(self.claim(2, ids[3]), end)
        empty = self.claim(1, [], "initially-empty")
        self.assertEqual(empty["status"], "empty")
        self.assertEqual(self.claim(1, ids[3], "initially-empty"), empty)

    def test_author_cap_allows_second_task_from_an_existing_author(self):
        # The 60-page middle work splits author 1 into [1], [60], [1].
        ids = self.publish([author(1, (1, 60, 1))] + [author(i) for i in range(2, 26)])
        self.finish(self.claim(1, [ids[1][0]]))
        for aid in range(2, 25):
            self.finish(self.claim(aid, ids[aid]))
        final = self.claim(25, ids[25] + [ids[1][2]])
        self.assertEqual(final["id"], ids[1][2])
        self.assertEqual(final["batch"]["authors"], 24)
        self.assertEqual(final["batch"]["pages"], 25)
        self.finish(final)
        self.assertEqual(self.claim(26, ids[25])["status"], "batch_complete")
        with self.assertRaises(ProtocolError):
            self.core.export_author(RID, 1)  # middle work remains outstanding

    def test_legacy_modes_release_and_lease_recovery(self):
        ids = self.publish([author(1, (12,)), author(2), author(3)])
        old = self.core.claim(RID, "legacy", ids[1])
        self.assertEqual(old["id"], self.core.claim(RID, "legacy", ids[2])["id"])
        with self.assertRaises(ProtocolError):
            self.claim(1, ids[2], "legacy")
        page = min(scope_keys(old["scope"]))
        self.core.save(RID, old["id"], "legacy", old["epoch"], [bundle(1, *page)])
        self.now += 10801
        takeover = self.claim(1, ids[1])
        self.assertEqual(takeover["completed"], [list(page)])
        self.assertEqual(takeover["batch"]["pages"], 12)
        self.assertEqual(takeover["epoch"], old["epoch"] + 1)
        with self.assertRaises(ProtocolError):
            self.core.heartbeat(RID, old["id"], "legacy", old["epoch"])
        with self.assertRaises(ProtocolError):
            self.core.claim(RID, "batch", ids[2])
        self.core.release(RID, takeover["id"], "batch", takeover["epoch"], "fixture interruption")
        with self.assertRaises(ProtocolError):
            self.claim(1, ids[2])
        with self.assertRaises(ProtocolError):
            self.claim(2, ids[2])
        new = self.claim(1, ids[1], "replacement")
        self.assertEqual(new["epoch"], takeover["epoch"] + 1)
        self.assertEqual(new["completed"], [list(page)])

    def test_ineligible_or_newly_quarantined_tasks_are_skipped(self):
        ids = self.publish([author(1), author(2), author(3)])
        # A release can quarantine a resource between candidate discovery and claim.
        with self.core.tx():
            self.core.db.execute("UPDATE tasks SET stage='resource_unavailable' WHERE id=?", ids[1])
        task = self.claim(1, ids[1] + ids[2])
        self.assertEqual(task["id"], ids[2][0])
        self.assertEqual(self.claim(1, ids[1], "quarantined-only")["status"], "empty")

    def test_simultaneous_claims_and_same_slot_retries(self):
        ids = self.publish([author(i) for i in range(1, 10)])
        self.finish(self.claim(1, ids[1]))
        requests = [("batch", 2)] * 5 + [(f"other-{i}", 1) for i in range(4)]
        eligible = [tid for aid, tasks in ids.items() if aid != 1 for tid in tasks]
        barrier = threading.Barrier(len(requests), timeout=15)

        def request(args):
            session, slot = args
            core = Core(self.path, clock=lambda: self.now)
            try:
                barrier.wait()
                return core.claim_batch(RID, session, slot, eligible)["id"]
            finally:
                core.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(requests)) as pool:
            result = list(pool.map(request, requests))
        self.assertEqual(len(set(result[:5])), 1)
        self.assertEqual(len(set(result)), 5)
        self.assertEqual(self.core.status()["tasks"]["claimed"], 5)

    def test_continuous_claims_past_old_task_session_and_slot_limits(self):
        catalog = [author(1, (30,)), author(2, (71,))] + [author(i) for i in range(3, 43)]
        ids = self.publish(catalog)
        for slot in range(1, 43):
            task = self.core.claim_next(RID, "continuous", slot, ids[slot])
            self.assertEqual(task["id"], ids[slot][0])
            self.assertEqual(task["slot"], slot)
            self.assertEqual(task["inherited_pages"], 0)
            self.finish(task)
        end = self.core.claim_next(RID, "continuous", 43, [])
        self.assertEqual(end, {"status": "batch_complete", "reason": "no_claimable_task", "slot": 43})
        self.assertEqual(self.core.claim_next(RID, "continuous", 43, []), end)
        self.assertEqual(self.core.status()["tasks"], {"submitted": 42})

    def test_continuous_retry_archive_gate_and_terminal_replay(self):
        ids = self.publish([author(1), author(2)])
        empty = self.core.claim_next(RID, "empty", 1, [])
        self.assertEqual(empty, {"status": "empty", "reason": "no_claimable_task", "slot": 1})
        self.assertEqual(self.core.claim_next(RID, "empty", 1, ids[1]), empty)
        with self.assertRaises(ProtocolError):
            self.core.claim_next(RID, "empty", 2, ids[1])

        first = self.core.claim_next(RID, "continuous", 1, ids[1])
        self.assertEqual(self.core.claim_next(RID, "continuous", 1, ids[2])["id"], first["id"])
        with self.assertRaises(ProtocolError):
            self.core.claim_next(RID, "continuous", 2, ids[2])
        self.submit(first)
        with self.assertRaises(ProtocolError):
            self.core.claim_next(RID, "continuous", 2, ids[2])
        self.acknowledge_archive(first)
        with self.assertRaises(ProtocolError):
            self.core.claim_next(RID, "continuous", 3, ids[2])
        second = self.core.claim_next(RID, "continuous", 2, ids[2])
        self.assertEqual(second["id"], ids[2][0])
        self.assertEqual(self.core.claim_next(RID, "continuous", 1, [])["epoch"], first["epoch"])
        self.assertEqual(self.core.session_state(RID, "continuous")["task_id"], second["id"])

    def test_continuous_release_receipt_survives_reassignment_and_excludes_earlier_tasks(self):
        ids = self.publish([author(1, (4,)), author(2)])
        tid = ids[1][0]
        seed = self.core.claim(RID, "seed", [tid])
        self.core.save(RID, tid, "seed", seed["epoch"], [bundle(1, 101, 0)])
        self.core.release(RID, tid, "seed", seed["epoch"], "handoff")

        task = self.core.claim_next(RID, "continuous", 1, [tid])
        args = (RID, tid, "continuous", task["epoch"])
        self.core.save(*args, [bundle(1, 101, 1)])
        released = self.core.release(*args, "page blocked", continue_session=True)
        self.assertTrue(released["continue_session"])
        with self.assertRaises(ProtocolError):
            self.core.claim_next(RID, "continuous", 3, ids[2])
        with self.assertRaises(ProtocolError):
            self.core.save(*args, [bundle(1, 101, 2)])

        replacement = self.core.claim_next(RID, "replacement", 1, [tid])
        self.assertEqual(replacement["inherited_pages"], 2)
        self.assertGreater(replacement["epoch"], task["epoch"])
        self.core.save(RID, tid, "replacement", replacement["epoch"], [bundle(1, 101, 2)])
        self.assertEqual(self.core.release(*args, "page blocked", continue_session=True), released)
        with self.assertRaises(ProtocolError):
            self.core.release(*args, "page blocked")
        fields = ("status", "stage", "task_id", "epoch", "slot", "has_active_lease", "continue_session",
                  "inherited_pages", "saved_pages", "remaining_pages")
        expected = ("released", "released", tid, task["epoch"], 1, False, True, 1, 2, 2)
        state = self.core.session_state(RID, "continuous")
        replay = self.core.claim_next(RID, "continuous", 1, [])
        for receipt in (state, replay):
            self.assertEqual(tuple(receipt[k] for k in fields), expected)

        # Advance while the old task has a different owner. Later it is ready again.
        second = self.core.claim_next(RID, "continuous", 2, ids[2])
        self.assertEqual(self.core.claim_next(RID, "continuous", 2, []), second)
        self.assertEqual(self.core.claim_next(RID, "continuous", 1, []), replay)
        self.finish(second)
        self.core.release(RID, tid, "replacement", replacement["epoch"], "handoff")
        end = {"status": "batch_complete", "slot": 3, "reason": "no_claimable_task"}
        self.assertEqual(self.core.claim_next(RID, "continuous", 3, [tid]), end)
        self.assertEqual(self.core.claim_next(RID, "continuous", 3, []), end)
        self.assertEqual(self.core.claim(RID, "third", [tid])["completed"], [[101, 0], [101, 1], [101, 2]])

    def test_continuous_release_keeps_resource_and_review_dispositions(self):
        self.now = time.time()  # The CLI opens its own connection with the real clock.
        ids = self.publish([author(1), author(2), author(3)])
        first = self.core.claim_next(RID, "continuous", 1, ids[1])
        output = subprocess.check_output([
            sys.executable, worker.__file__, "--db", str(self.path), "release", "--round", RID,
            "--session", "continuous", "--task", first["id"], "--epoch", str(first["epoch"]),
            "--reason", "artifact expired", "--resource-unavailable", "--continue-session",
        ], text=True)
        released = json.loads(output)
        self.assertTrue(released["resource_unavailable"])
        self.assertTrue(released["continue_session"])
        self.assertEqual(self.core.session_state(RID, "continuous")["stage"], "resource_unavailable")
        self.assertIsNone(self.core.claim(RID, "other", ids[1]))

        second = self.core.claim_next(RID, "continuous", 2, ids[2])
        args = (RID, second["id"], "continuous", second["epoch"])
        with self.assertRaises(ProtocolError):
            self.core.release(*args, "unverified page", review_pages=[(201, 0)], continue_session=True)
        self.assertTrue(self.core.session_state(RID, "continuous")["has_active_lease"])
        with self.core.tx():
            self.core.event(RID, "continuous", "worker_resource_verified", second["id"], {"epoch": second["epoch"]})
        held = self.core.release(*args, "review", review_pages=[(201, 0)], continue_session=True)
        self.assertEqual((held["status"], held["review_pages"]), ("review_required", [[201, 0]]))
        self.assertEqual(self.core.session_state(RID, "continuous")["stage"], "review_required")
        self.assertIsNone(self.core.claim(RID, "other", ids[2]))
        self.assertEqual(self.core.claim_next(RID, "continuous", 3, ids[1] + ids[2] + ids[3])["id"], ids[3][0])

    def test_continuation_requires_opt_in_by_a_live_continuous_session(self):
        ids = self.publish([author(i) for i in range(1, 5)])
        stopped = self.core.claim_next(RID, "stopped", 1, ids[1])
        args = (RID, stopped["id"], "stopped", stopped["epoch"])
        old_receipt = self.core.release(*args, "user stopped")
        self.assertEqual(self.core.release(*args, "user stopped"), old_receipt)
        with self.assertRaises(ProtocolError):
            self.core.release(*args, "user stopped", continue_session=True)
        with self.assertRaises(ProtocolError):
            self.core.claim_next(RID, "stopped", 2, ids[4])

        for legacy in (self.core.claim(RID, "single", ids[1]), self.claim(1, ids[2])):
            args = (RID, legacy["id"], legacy["owner"], legacy["epoch"])
            with self.assertRaises(ProtocolError):
                self.core.release(*args, "local block", continue_session=True)
            self.assertEqual(self.core.owned_task(*args)["owner"], legacy["owner"])

        expired = self.core.claim_next(RID, "expired", 1, ids[3])
        args = (RID, expired["id"], "expired", expired["epoch"])
        self.now += 10801
        with self.assertRaises(ProtocolError):
            self.core.release(*args, "late", continue_session=True)
        with self.assertRaises(ProtocolError):
            self.core.claim_next(RID, "expired", 2, ids[4])
        fresh = self.core.claim_next(RID, "fresh", 1, ids[3])
        with self.assertRaises(ProtocolError):
            self.core.release(*args, "late", continue_session=True)
        self.core.release(RID, fresh["id"], "fresh", fresh["epoch"], "local block", continue_session=True)
        self.core.retire_sessions(RID, ["fresh"], [])
        retired = self.core.session_state(RID, "fresh")
        self.assertEqual((retired["status"], retired["continue_session"], retired["has_active_lease"]),
                         ("retired", False, False))
        with self.assertRaises(ProtocolError):
            self.core.claim_next(RID, "fresh", 2, ids[4])

    def test_claim_modes_cannot_switch_or_reopen_a_closed_legacy_session(self):
        ids = self.publish([author(i) for i in range(1, 5)])
        old = self.claim(1, ids[1])
        with self.assertRaises(ProtocolError):
            self.core.claim_next(RID, "batch", 1, ids[2])
        self.finish(old)
        closed = self.core.claim_batch(RID, "batch", 2, ids[2], max_new_pages=0)
        self.assertEqual(closed["reason"], "session_capacity")
        for slot in (1, 2, 3):
            with self.subTest(slot=slot), self.assertRaises(ProtocolError):
                self.core.claim_next(RID, "batch", slot, ids[2])
        self.assertEqual(self.claim(2, ids[2]), closed)

        single = self.core.claim(RID, "single", ids[2])
        with self.assertRaises(ProtocolError):
            self.core.claim_next(RID, "single", 1, ids[3])
        self.assertEqual(self.core.claim(RID, "single", [])["id"], single["id"])
        current = self.core.claim_next(RID, "continuous", 1, ids[3])
        with self.assertRaises(ProtocolError):
            self.claim(1, ids[4], "continuous")
        with self.assertRaises(ProtocolError):
            self.core.claim(RID, "continuous", ids[4])
        self.assertEqual(self.core.claim_next(RID, "continuous", 1, [])["id"], current["id"])

    def test_continuous_takeover_preserves_checkpoint_baseline_across_replays(self):
        ids = self.publish([author(1, (3,))])
        old = self.core.claim_next(RID, "original", 1, ids[1])
        first, second, third = sorted(scope_keys(old["scope"]))
        self.core.save(RID, old["id"], "original", old["epoch"], [bundle(1, *first)])
        self.now += 10801
        new = self.core.claim_next(RID, "replacement", 1, ids[1])
        self.assertEqual(new["id"], old["id"])
        self.assertEqual(new["epoch"], old["epoch"] + 1)
        self.assertEqual(new["inherited_pages"], 1)
        self.assertEqual(new["completed"], [list(first)])
        with self.assertRaises(ProtocolError):
            self.core.save(RID, old["id"], "original", old["epoch"], [bundle(1, *second)])
        with self.assertRaises(ProtocolError):
            self.core.claim_next(RID, "original", 1, [])
        self.core.save(RID, new["id"], "replacement", new["epoch"], [bundle(1, *second)])
        replay = self.core.claim_next(RID, "replacement", 1, [])
        self.assertEqual(replay["inherited_pages"], 1)
        self.assertEqual(replay["completed"], [list(first), list(second)])
        self.assertEqual(replay["remaining"], [list(third)])

    def test_continuous_and_legacy_workers_compete_for_one_task(self):
        ids = self.publish([author(1)])
        requests = [("continuous", 1)] * 3 + [("legacy", 1)]
        barrier = threading.Barrier(len(requests), timeout=15)

        def request(args):
            session, slot = args
            core = Core(self.path, clock=lambda: self.now)
            try:
                barrier.wait()
                claim = core.claim_batch if session == "legacy" else core.claim_next
                return claim(RID, session, slot, ids[1])
            finally:
                core.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(requests)) as pool:
            results = list(pool.map(request, requests))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[1], results[2])
        self.assertEqual(sum("id" in row for row in (results[0], results[3])), 1)
        self.assertEqual(self.core.status()["tasks"], {"claimed": 1})

    def test_continuous_cli_checks_every_package_and_replays_after_expiry(self):
        entry = author(1)
        entry["package_ids"].append("second")
        entry["works"][0]["package_ids"].append("second")
        ids = self.publish([entry])
        live = {"sha256": SHA, "expires_at": "2100-01-01T00:00:00Z"}

        def evidence(*artifacts):
            return obj({"mode": "volume_artifacts", "artifacts": artifacts})

        with self.core.tx():
            self.core.db.execute("UPDATE verified_packages SET evidence=? WHERE round_id=? AND package_id=?",
                                 (evidence(live), RID, "pkg-1"))
            self.core.db.execute("DELETE FROM verified_packages WHERE round_id=? AND package_id=?", (RID, "second"))
        end = {"status": "empty", "reason": "no_claimable_task", "slot": 1}
        self.assertEqual(worker.claim_next(self.core, RID, "missing-package", 1), end)

        expired = {**live, "expires_at": "2000-01-01T00:00:00Z"}
        for session, artifact in (("missing-sha", {"expires_at": live["expires_at"]}), ("expired-volume", expired)):
            with self.subTest(session=session):
                self.core.db.execute("INSERT OR REPLACE INTO verified_packages VALUES(?,?,?)",
                                     (RID, "second", evidence(live, artifact)))
                self.assertEqual(worker.claim_next(self.core, RID, session, 1), end)
        self.core.db.execute("UPDATE verified_packages SET evidence=? WHERE round_id=? AND package_id=?",
                             (evidence(live, live), RID, "second"))
        task = worker.claim_next(self.core, RID, "worker", 1)
        self.assertEqual(task["id"], ids[1][0])
        self.core.db.execute("UPDATE verified_packages SET evidence=? WHERE round_id=? AND package_id=?",
                             (evidence(live, expired), RID, "second"))
        self.assertEqual(worker.claim_next(self.core, RID, "worker", 1), task)


if __name__ == "__main__":
    unittest.main()
