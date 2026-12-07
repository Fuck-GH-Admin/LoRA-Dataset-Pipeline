"""Resource proof, publication and Coordinator replay against temporary databases."""
import concurrent.futures
import copy
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from test_coordination_v2 import Core, ProtocolError, RID, SHA, author, bundle, obj, reserve_all
import coordinator_v2_cli as coordinator
import worker_v2_cli as worker


class VerificationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 100000
        self.core = Core(self.root / "test.db", source=self.root, clock=lambda: self.now)
        self.addCleanup(self.core.close)
        coordinator.setup(self.core)
        self.core.open_round(RID, SHA, "b" * 40, [])
        self.aid = 1
        self.pid = "pkg-1"
        self.page = {"work_id": 101, "page": 0, "sha256": SHA, "filename": "101_p0.jpg",
                     "bytes": 1024, "width": 32, "height": 32}
        self.package = {"package_id": self.pid, "volumes": [], "archive_sha256": SHA, "archive_size": 2048}
        artifact = {"id": 101, "sha256": SHA, "size_bytes": 2048, "expired": False,
                    "name": "valid", "expires_at": "2199-01-01T00:00:00Z"}
        self.ev = {"package_id": self.pid, "archive_sha256": SHA, "archive_bytes": 2048, "mode": "package_artifact",
                   "run_id": 3, "outer_crc": True, "archive_crc": True, "verified_volumes": [],
                   "artifacts": [artifact], "pages": [{**self.page, "decode_ok": True}]}
        self.envelope = {"author_id": self.aid, "round_id": RID, "manifest_sha256": coordinator.MANIFEST_SHA,
                         "packages": [self.ev]}
        self.prepared = [(self.pid, self.ev, self.ev["pages"])]

    def reserve(self):
        return reserve_all(self.core, [author(self.aid)])[0]["task_ids"][0]

    def preflight(self, tid):
        with self.core.tx():
            self.core.db.execute("INSERT INTO preflight VALUES(?,?)", (tid, obj({"status": "pass", "static_pages": 1})))

    def test_publish_and_registration_roll_back_together_and_replay_once(self):
        tid = self.reserve()
        with self.assertRaisesRegex(ProtocolError, "preflight"):
            self.core.publish(RID, self.aid, "coordinator", 1, self.prepared)
        self.assertEqual(self.core.db.execute("SELECT count(*) FROM verified_packages").fetchone()[0], 0)
        self.assertEqual(self.core.db.execute("SELECT count(*) FROM verified_pages").fetchone()[0], 0)
        self.assertEqual(self.core.status()["tasks"], {"draft": 1})
        self.preflight(tid)
        gate = threading.Barrier(2)
        def publish(_):
            core = Core(self.core.path, clock=lambda: self.now)
            try:
                gate.wait(timeout=10)
                return core.publish(RID, self.aid, "coordinator", 1, self.prepared)
            finally:
                core.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(publish, range(2))), ["ready", "ready"])
        self.assertEqual(self.core.db.execute("SELECT count(*) FROM events WHERE action='publish'").fetchone()[0], 1)
        with self.assertRaisesRegex(ProtocolError, "fenced"):
            self.core.publish(RID, self.aid, "other-coordinator", 1, self.prepared)
        corrupt = [{**self.page, "sha256": "c" * 64}]
        with self.assertRaisesRegex(ProtocolError, "content or package changed"), self.core.tx():
            self.core.write_verified_packages(RID, [(self.pid, self.ev, corrupt)])
        self.assertEqual(self.core.db.execute("SELECT sha256 FROM verified_pages").fetchone()[0], SHA)

    def test_verifier_retries_preserve_checkpoint_stage_and_lease(self):
        tid = self.reserve()
        self.preflight(tid)
        self.core.publish(RID, self.aid, "coordinator", 1, self.prepared)
        t = self.core.claim(RID, "worker")
        args = (self.core, RID, tid, "worker", t["epoch"])
        with patch.object(worker, "manifest", return_value=[self.package]):
            proof = worker.verified(*args, self.envelope)
        self.now += 15
        before = self.core.save(RID, tid, "worker", t["epoch"], [bundle(self.aid, 101, 0)])
        self.now += 90
        self.assertEqual(worker.verified(*args, self.envelope), proof)
        after = self.core.owned_task(RID, tid, "worker", t["epoch"])
        self.assertEqual((after["stage"], after["lease"]), ("checkpoint", before["lease"]))
        other = copy.deepcopy(self.envelope)
        other["packages"][0]["archive_crc"] = False
        with self.assertRaisesRegex(ProtocolError, "conflicting"):
            worker.verified(*args, other)
        self.assertEqual(self.core.db.execute("SELECT count(*) FROM events WHERE action='worker_resource_verified'").fetchone()[0], 1)
        self.core.release(RID, tid, "worker", t["epoch"], "fixture")
        with self.assertRaisesRegex(ProtocolError, "fenced"):
            worker.verified(*args, self.envelope)

    def test_concurrent_prepare_same_operation_returns_one_request(self):
        metadata = self.root / "metadata"
        metadata.mkdir()
        (metadata / "author-index.jsonl").write_text(obj(author(1)) + "\n")
        directory = metadata / "pixiv_downloads" / "author"
        directory.mkdir(parents=True)
        (directory / "101.json").write_text('{"Tags":[]}')
        raw = self.root / "tags" / "raw" / coordinator.RAW_RUN
        raw.mkdir(parents=True)
        row = {"work_id": 101, "page": 0, "author_id": 1, "image_meta": {"sha256": SHA, "decode_status": "ok"},
               "predictions": {"pixai_v1": {"status": "ok"}, "camie_v2": {"status": "ok"}}}
        (raw / "shard.jsonl").write_text(obj(row) + "\n")
        (raw / "run-manifest.json").write_text(obj({"shards": [{"path": "shard.jsonl", "sha256": coordinator.sha(raw / "shard.jsonl")}]}))
        package = {**self.package, "author_id": 1, "author_dir": "author", "asset_type": "image_zip",
                   "works": [{"work_id": 101, "pages": [{"page": 0}]}]}
        gate = threading.Barrier(2)
        def manifest(_):
            gate.wait(timeout=10)
            return [package]
        def prepare(_):
            core = Core(self.core.path, self.root, clock=lambda: self.now)
            try:
                return coordinator.batch_plan(core, RID, "coordinator", "replay", 96)
            finally:
                core.close()
        with patch.object(coordinator, "manifest", side_effect=manifest), concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            left, right = pool.map(prepare, range(2))
        self.assertEqual(left, right)
        self.assertEqual(len(left["requests"]), 1)
        for table in ("coordinator_plans", "coordinator_requests", "coordinator_package_requests", "reservations"):
            self.assertEqual(self.core.db.execute("SELECT count(*) FROM " + table).fetchone()[0], 1)
