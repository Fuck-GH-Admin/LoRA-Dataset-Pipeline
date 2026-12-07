"""Round-scoped operator retirement against a disposable SQLite database."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_coordination_v2 import Core, ProtocolError, RID, SHA, author, bundle, fake_verify, reserve_all


class CutoverTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "cutover.sqlite3"
        self.c = Core(self.path)
        self.addCleanup(self.c.close)
        self.c.bootstrap()
        self.c.open_round(RID, SHA, "b" * 40, [])
        self.entries = {r["author_id"]: r for r in reserve_all(self.c, [author(i, (3,)) for i in (1, 2, 3)])}
        fake_verify(self.c, [self.entries[1], self.entries[2]])
        self.tid = self.entries[1]["task_ids"][0]
        self.task = self.c.claim_batch(RID, "oldworker", 1, [self.tid])
        self.args = (RID, self.tid, "oldworker", self.task["epoch"])
        self.c.save(*self.args, [bundle(1, 101, 0)])

    def test_cutover_preserves_checkpoints_and_fences_all_previous_modes(self):
        tid2 = self.entries[2]["task_ids"][0]
        second = self.c.claim_next(RID, "other", 1, [tid2])
        before = self.c.detail(self.c.task_rows(RID, 1)[0])
        cmd = [sys.executable, str(Path(__file__).resolve().parents[1] / "scripts/coordination_v2.py"),
               "--db", str(self.path), "retire-sessions", "--round", RID, "--worker", "oldworker",
               "--coordinator", "coordinator"]
        receipt = json.loads(subprocess.check_output(cmd))
        self.assertEqual(json.loads(subprocess.check_output(cmd)), receipt)
        self.assertEqual((receipt["released_tasks"], receipt["saved_pages_retained"], receipt["preparing_authors_released"]),
                         (1, 1, 1))
        self.assertEqual(receipt["sessions"][0]["tasks"], [{"id": self.tid, "epoch": self.task["epoch"], "saved_pages": 1}])
        new = self.c.claim_next(RID, "newworker", 1, [self.tid])
        self.assertGreater(new["epoch"], self.task["epoch"])
        self.assertEqual((new["inherited_pages"], new["completed"], new["scope"]), (1, before["completed"], before["scope"]))
        self.assertEqual(self.c.claim_next(RID, "other", 1, [])["epoch"], second["epoch"])
        for operation in (lambda: self.c.claim(RID, "oldworker"),
                          lambda: self.c.claim_batch(RID, "oldworker", 1, []),
                          lambda: self.c.claim_next(RID, "oldworker", 1, []),
                          lambda: self.c.heartbeat(*self.args),
                          lambda: self.c.reserve(RID, "coordinator", "newop", [author(4)]),
                          lambda: self.c.renew_author(RID, 3, "coordinator", self.entries[3]["epoch"]),
                          lambda: self.c.recover_author(RID, 3, "coordinator")):
            with self.assertRaises(ProtocolError):
                operation()
        self.assertGreater(self.c.recover_author(RID, 3, "replacement"), self.entries[3]["epoch"])
        maintenance_epoch = self.c.recover_author(RID, 1, "replacement")
        self.assertEqual(self.c.recover_author(RID, 1, "replacement"), maintenance_epoch)
        with self.assertRaises(ProtocolError):
            self.c.recover_author(RID, 1, "stranger")
        published = self.c.db.execute("SELECT status,lease FROM authors WHERE round_id=? AND author_id=1", (RID,)).fetchone()
        self.assertEqual(tuple(published), ("ready", 0))
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM verified_pages").fetchone()[0], 6)

    def test_unknown_or_wrong_role_rolls_back_everything(self):
        for names in (["unknown"], ["oldworker"]):
            with self.assertRaises(ProtocolError):
                self.c.retire_sessions(RID, ["oldworker"], names)
            self.c.assert_session_open(RID, "oldworker")
            self.assertEqual(self.c.claim_batch(RID, "oldworker", 1, [])["epoch"], self.task["epoch"])
        with self.assertRaises(ProtocolError):
            self.c.recover_author(RID, 2, "stranger")
