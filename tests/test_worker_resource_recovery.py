"""Exercise byte-verified recovery of a held task in a disposable SQLite database."""
import copy
import hashlib
import io
import tempfile
import threading
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from test_coordination_v2 import Core, ProtocolError, RID, author, bundle, obj, reserve_all
import coordinator_v2_cli as cli
from PIL import Image
from verify_v2_artifact import verify


def zipped(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return data.getvalue()


def sha(data):
    return hashlib.sha256(data).hexdigest()


class ResourceRecoveryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.db = self.path / "test.sqlite"
        self.c = Core(self.db)
        self.addCleanup(self.c.close)
        cli.setup(self.c)
        self.c.open_round(RID, cli.MANIFEST_SHA, "f" * 40, [])
        entry, = reserve_all(self.c, [author(1)])
        self.tid, = entry["task_ids"]
        self.pid, = entry["package_ids"]
        picture = io.BytesIO()
        Image.new("RGB", (1, 1)).save(picture, "PNG")
        image = picture.getvalue()
        name = "101_p0.png"
        archive = zipped({name: image})
        volume = {"number": 1, "file": "vol.1", "size": len(archive), "sha256": sha(archive)}
        self.pkg = {"package_id": self.pid, "archive_name": "img.zip", "archive_size": len(archive),
                    "archive_sha256": sha(archive), "volumes": [volume], "works": [
                        {"work_id": 101, "pages": [{"page": 0, "path": name, "filename": name}]}]}
        prefix = "packages/" + self.pid
        report = {"package_id": self.pid, "status": "verified", "archive_sha256": sha(archive),
                  "verified_volumes": [volume]}
        outer = zipped({prefix + "/package.json": obj(report), prefix + "/archive/img.zip": archive})
        self.art = {"id": 500, "name": "quark-package-" + self.pid + "-10", "sha256": sha(outer),
                    "size_bytes": len(outer), "expired": False, "expires_at": "2100-01-01T00:00:00Z"}
        (self.path / "500.zip").write_bytes(outer)
        self.run = {"status": "completed", "conclusion": "success", "run_id": 10, "artifacts": [self.art]}
        self.start_patch("manifest", return_value=[self.pkg])
        self.start_patch("runs_for", return_value=self.run)
        inputs = {"scope": {"package_ids": [self.pid]}, "raw": [{"work_id": 101, "page": 0, "filename": name,
                  "image_meta": {"sha256": sha(image), "size_bytes": len(image), "height": 1, "width": 1}}]}
        with self.c.tx():
            self.c.db.execute("INSERT INTO task_inputs VALUES(?,?)", (self.tid, obj(inputs)))
            self.c.db.execute("INSERT INTO preflight VALUES(?,?)", (self.tid, obj({"status": "pass", "static_pages": 1})))
            self.c.db.execute("INSERT INTO coordinator_requests VALUES(?,?,?,?,?,?)",
                              ("req", RID, "coordinator", "op", obj({"delivery_mode": "package_artifact"}), "abc"))
            self.c.db.execute("INSERT INTO coordinator_package_requests VALUES(?,?,?)", (RID, self.pid, "req"))
        first = verify(cli.verification_plan(self.c, RID, 1, "coordinator", 1), self.path)
        cli.publish(self.c, RID, 1, "coordinator", 1, first)
        self.image_sha = sha(image)
        self.epoch = 0
        self.art["id"] = 501
        (self.path / "501.zip").write_bytes(outer)

    def start_patch(self, name, **kwargs):
        handle = patch.object(cli, name, **kwargs)
        result = handle.start()
        self.addCleanup(handle.stop)
        return result

    def release_for_recovery(self):
        task = self.c.claim(RID, "worker")
        self.epoch = task["epoch"]
        saved = bundle(1, 101, 0)
        saved["refined"]["image_sha256"] = self.image_sha
        self.c.save(RID, self.tid, "worker", self.epoch, [saved])
        self.c.release(RID, self.tid, "worker", self.epoch, "actual resource failure", unavailable=True)

    def proof(self):
        plan = cli.resource_plan(self.c, RID, self.tid, "coordinator", self.epoch)
        return verify(plan, self.path)

    def restore(self, proof, session="coordinator", epoch=None):
        return cli.restore_resource(self.c, RID, self.tid, session, epoch or self.epoch, proof)

    def test_recovery_validates_bytes_owner_epoch_and_current_artifacts(self):
        self.release_for_recovery()
        self.assertEqual(cli.resource_queue(self.c, RID)["tasks"][0]["package_ids"], [self.pid])
        proof = self.proof()
        for key in ("resource_recovery", "packages"):
            wrong = dict(proof)
            wrong.pop(key)
            with self.assertRaises(ProtocolError):
                self.restore(wrong)
        with self.assertRaises(ProtocolError):
            self.restore(proof, "other-coordinator")
        with self.assertRaises(ProtocolError):
            self.restore(proof, epoch=self.epoch + 1)
        bad = copy.deepcopy(proof)
        bad["packages"][0]["pages"][0]["decode_ok"] = False
        with self.assertRaises(ProtocolError):
            self.restore(bad)
        self.art["expired"] = True
        with self.assertRaises(ProtocolError):
            self.restore(proof)
        self.assertIsNone(self.c.claim(RID, "another-worker"))
        self.art["expired"] = False
        receipt = self.restore(proof)
        self.assertEqual(receipt["status"], "resource_restored")
        self.assertEqual(cli.resource_queue(self.c, RID)["tasks"], [])
        t = self.c.claim(RID, "replacement")
        self.assertGreater(t["epoch"], self.epoch)
        self.assertEqual(t["completed"], [[101, 0]])
        self.assertEqual(self.restore(proof), receipt)
        with self.assertRaises(ProtocolError):
            self.restore(bad)
        self.assertIn("501#", self.c.db.execute("SELECT image_path FROM verified_pages").fetchone()[0])

    def test_changed_registry_rejects_stale_plan(self):
        self.release_for_recovery()
        stale = self.proof()
        with self.c.tx():
            self.c.db.execute("UPDATE verified_packages SET evidence=json_set(evidence,'$.marker',1)")
        with self.assertRaisesRegex(ProtocolError, "changed registry"):
            self.restore(stale)
        self.assertEqual(len(cli.resource_queue(self.c, RID)["tasks"]), 1)
        self.assertEqual(self.restore(self.proof())["status"], "resource_restored")

    def test_concurrent_identical_restore_has_one_event(self):
        self.release_for_recovery()
        proof = self.proof()
        start = threading.Barrier(2, timeout=10)

        def submit(_):
            c = Core(self.db)
            try:
                start.wait()
                return cli.restore_resource(c, RID, self.tid, "coordinator", self.epoch, proof)
            finally:
                c.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            left, right = pool.map(submit, range(2))
        self.assertEqual(left, right)
        count = self.c.db.execute("SELECT count(*) FROM events WHERE action='resource_restored'").fetchone()[0]
        self.assertEqual(count, 1)

    def test_expiry_before_first_claim_can_be_refreshed_and_never_steals_a_lease(self):
        self.assertEqual(cli.resource_queue(self.c, RID)["tasks"], [])
        with self.assertRaises(ProtocolError):
            self.proof()
        expiry = "2000-01-01T00:00:00Z"
        with self.c.tx():
            self.c.db.execute("UPDATE verified_packages SET evidence=json_set(evidence,'$.artifacts[0].expires_at',?)", (expiry,))
        issue, = cli.resource_queue(self.c, RID)["tasks"]
        self.assertEqual((issue["cause"], issue["epoch"]), ("artifact_expired", 0))
        self.assertEqual(self.restore(self.proof())["status"], "resource_restored")
        self.assertEqual(cli.resource_queue(self.c, RID)["tasks"], [])
        # The replacement itself can expire before this task has ever been claimed.
        with self.c.tx():
            self.c.db.execute("UPDATE verified_packages SET evidence=json_set(evidence,'$.artifacts[0].expires_at',?)", (expiry,))
        self.art["id"] = 502
        (self.path / "502.zip").write_bytes((self.path / "501.zip").read_bytes())
        self.assertEqual(self.restore(self.proof())["status"], "resource_restored")
        self.c.claim(RID, "active-worker")
        with self.c.tx():
            self.c.db.execute("UPDATE verified_packages SET evidence=json_set(evidence,'$.artifacts[0].expires_at',?)", (expiry,))
        self.assertEqual(cli.resource_queue(self.c, RID)["tasks"], [])
        with self.assertRaises(ProtocolError):
            cli.resource_plan(self.c, RID, self.tid, "coordinator", 1)

    def test_double_expiry_restores_only_after_lease_deadline(self):
        self.epoch = self.c.claim(RID, "expired-worker")["epoch"]
        self.c.heartbeat(RID, self.tid, "expired-worker", self.epoch)
        with self.c.tx():
            self.c.db.execute("UPDATE verified_packages SET evidence=json_set(evidence,'$.artifacts[0].expired',json('true'))")
        self.assertEqual(cli.resource_queue(self.c, RID)["tasks"], [])
        with self.assertRaises(ProtocolError):
            self.proof()
        with self.c.tx():
            self.c.db.execute("UPDATE tasks SET lease=0 WHERE id=?", (self.tid,))
        issue, = cli.resource_queue(self.c, RID)["tasks"]
        self.assertEqual((issue["status"], issue["cause"]), ("running", "artifact_expired"))
        self.restore(self.proof())
        t = self.c.claim(RID, "new-worker")
        self.assertEqual(t["epoch"], self.epoch + 1)
        with self.assertRaises(ProtocolError):
            self.c.heartbeat(RID, self.tid, "expired-worker", self.epoch)
