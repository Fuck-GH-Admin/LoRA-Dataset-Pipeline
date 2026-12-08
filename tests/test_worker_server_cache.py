"""Dual-source selection, lease-scoped byte transfer and independent client verification."""
import base64
import copy
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_coordination_v2 import Core, ProtocolError, RID, SHA, author, fake_verify, obj, reserve_all
from test_worker_resource_recovery import zipped, sha
import worker_v2_cli as worker
import cache_transfer
from receive_v2_cache import receive
from verify_v2_artifact import verify, verify_archive


class WorkerCacheTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.core = Core(self.root / "test.sqlite")
        self.addCleanup(self.core.close)
        self.core.bootstrap()
        self.core.open_round(RID, worker.MANIFEST_SHA, "f" * 40, [])
        reservation, = reserve_all(self.core, [author(1)])
        fake_verify(self.core, [reservation])
        self.tid, = reservation["task_ids"]
        self.pid, = reservation["package_ids"]
        self.name = "101_p0.png"
        image = io.BytesIO()
        Image.new("RGB", (13, 9)).save(image, format="PNG")
        self.image = image.getvalue()
        self.archive = zipped({self.name: self.image})
        vol = {"number": 1, "file": "vol.1", "size": len(self.archive), "sha256": sha(self.archive)}
        self.pkg = {"package_id": self.pid, "archive_name": "original.zip", "archive_sha256": sha(self.archive),
                    "archive_size": len(self.archive), "volumes": [vol], "works": [
                        {"work_id": 101, "pages": [{"page": 0, "filename": self.name, "path": self.name}]}]}
        source = self.root / "cache" / self.pid / "archive" / "original.zip"
        source.parent.mkdir(parents=True)
        source.write_bytes(self.archive)
        self.source = source
        self.patch("manifest", return_value=[self.pkg])
        self.patch("cache_archive", return_value=source)
        self.patch("DB", self.core.path)
        page = {"work_id": 101, "page": 0, "filename": self.name, "bytes": len(self.image),
                "sha256": sha(self.image), "width": 13, "height": 9}
        self.entry = {"mode": "server_cache", "package": self.pkg, "run_id": None,
                      "artifacts": [], "expected_pages": [page]}
        registration = verify_archive(self.entry, source)
        registration["archive_name"] = self.pkg["archive_name"]
        self.core.db.execute("UPDATE verified_packages SET evidence=? WHERE package_id=?",
                             (obj(registration), self.pid))

    def patch(self, name, *args, **kwargs):
        handle = patch.object(worker, name, *args, **kwargs)
        self.addCleanup(handle.stop)
        return handle.start()

    def claim(self):
        t = worker.claim_next(self.core, RID, "dual-source", 1, True)
        return self.core, RID, t["id"], "dual-source", t["epoch"]

    def test_claim_transfer_decode_and_epoch_fencing(self):
        self.assertEqual(worker.candidates(self.core, RID), [])
        self.assertEqual(worker.candidates(self.core, RID, True), [self.tid])
        self.assertEqual(worker.claim_next(self.core, RID, "old", 1)["status"], "empty")
        args = self.claim()
        plan = worker.plan(*args)
        entry, = plan["packages"]
        self.assertEqual({k: v for k, v in entry.items() if k != "cache_challenge"}, self.entry)
        self.assertRegex(entry["cache_challenge"], r"^[0-9a-f]{64}$")
        with self.assertRaisesRegex(ProtocolError, "outside task scope"):
            worker.cache_read(*args, "../another-package")
        with self.assertRaisesRegex(ProtocolError, "fenced"):
            worker.cache_read(self.core, RID, self.tid, "other-session", args[-1], self.pid)
        data = worker.cache_read(*args, self.pid)
        self.assertEqual(data, self.archive)
        (self.root / (sha(data) + ".zip")).write_bytes(data)
        proof = verify(plan, self.root, self.root / "images")
        self.assertEqual((self.root / "images" / self.name).read_bytes(), self.image)
        self.assertIsNone(proof["packages"][0]["outer_crc"])
        copied = copy.deepcopy(proof)
        del copied["packages"][0]["cache_proof"]
        with self.assertRaisesRegex(ProtocolError, "cache byte proof"):
            worker.verified(*args, copied)
        bad = copy.deepcopy(proof)
        bad["packages"][0]["outer_crc"] = True
        with self.assertRaisesRegex(ProtocolError, "archive evidence"):
            worker.verified(*args, bad)
        self.assertEqual(worker.verified(*args, proof)["status"], "resource_verified")
        self.core.release(*args[1:], "complete fixture")
        with self.assertRaisesRegex(ProtocolError, "fenced"):
            worker.cache_read(*args, self.pid)
        next_task = worker.claim_next(self.core, RID, "replacement", 1, True)
        with self.assertRaisesRegex(ProtocolError, "cache byte proof"):
            worker.verified(self.core, RID, self.tid, "replacement", next_task["epoch"], proof)

    def test_missing_corrupt_and_wrong_database(self):
        args = self.claim()
        with patch.object(worker, "DB", self.root / "other.sqlite"), self.assertRaisesRegex(ProtocolError, "registry"):
            worker.cache_read(*args, self.pid)
        self.source.write_bytes(b"0" * len(self.archive))
        with self.assertRaisesRegex(ProtocolError, "SHA-256"):
            worker.cache_read(*args, self.pid)
        with self.assertRaisesRegex(ValueError, "archive hash"):
            verify_archive(self.entry, self.source)
        self.source.unlink()
        with self.assertRaisesRegex(ProtocolError, "resource unavailable"):
            worker.plan(*args)

    def test_original_volume_slices_and_page_dimensions(self):
        bad = copy.deepcopy(self.entry)
        bad["package"]["volumes"][0]["sha256"] = SHA
        with self.assertRaisesRegex(ValueError, "volume slice"):
            verify_archive(bad, self.source)
        bad = copy.deepcopy(self.entry)
        bad["expected_pages"][0]["width"] -= 1
        with self.assertRaisesRegex(ValueError, "dimension"):
            verify_archive(bad, self.source)

    def test_mixed_plan_uses_both_sources_and_saves_only_task_scope(self):
        cache_entry = self.entry
        (self.root / (sha(self.archive) + ".zip")).write_bytes(self.archive)
        action_entry = copy.deepcopy(cache_entry)
        pkg = action_entry["package"]
        pid, name = "pkg-2", "201_p0.png"
        archive = zipped({name: self.image})
        volume = {"number": 1, "file": "part.1", "size": len(archive), "sha256": sha(archive)}
        pkg.update(package_id=pid, archive_size=len(archive), archive_sha256=sha(archive), volumes=[volume],
                   works=[{"work_id": 201, "pages": [{"page": 0, "filename": name, "path": name}]}])
        action_entry["expected_pages"][0].update(work_id=201, filename=name)
        report = {"package_id": pid, "status": "verified", "archive_sha256": sha(archive), "verified_volumes": [volume]}
        outer = zipped({"packages/pkg-2/package.json": obj(report), "packages/pkg-2/archive/original.zip": archive})
        (self.root / "100.zip").write_bytes(outer)
        action_entry.update(mode="package_artifact", run_id=10, artifact_set_complete=True,
                            artifacts=[{"id": 100, "size_bytes": len(outer), "sha256": sha(outer)}])
        plan = {"scope": {"pages": [{"work_id": 101, "page": 0}]}, "round_id": RID, "author_id": 1,
                "manifest_sha256": worker.MANIFEST_SHA, "packages": [cache_entry, action_entry]}
        proofs = verify(plan, self.root, self.root / "images")["packages"]
        self.assertEqual([(p["mode"], p["outer_crc"]) for p in proofs], [("server_cache", None), ("package_artifact", True)])
        self.assertEqual([p.name for p in (self.root / "images").iterdir()], [self.name])

    def test_receive_replays_raw_tunnel_output_and_rejects_incomplete_or_corrupt_streams(self):
        size = len(self.archive)
        plan = {"packages": [self.entry]}
        def chunk(start, end):
            return {"job_id": "job", "state": "finished", "stream": "stdout", "encoding": "base64",
                    "dropped_bytes": 0, "available_bytes": size, "offset": start, "next_offset": end,
                    "eof": end == size, "data": base64.b64encode(self.archive[start:end]).decode("ascii")}

        a, b = chunk(0, 7), chunk(7, size)
        def run(*chunks):
            return receive(plan, self.pid, "job", self.root / "downloads", map(obj, chunks))

        target = run(a, a, b)
        self.assertEqual(target.read_bytes(), self.archive)
        for chunks in ([b], [a], [a, {**b, "job_id": "other"}],
                       [a, {**b, "dropped_bytes": 1}], [{**a, "data": "QUFBQUFBQQ=="}, b]):
            with self.subTest(chunks=len(chunks)), self.assertRaises(ValueError):
                run(*chunks)
            self.assertEqual(target.read_bytes(), self.archive)

    def test_temporary_stdout_ack_requires_exact_job_and_survives_release(self):
        args = self.claim()
        tunnel = self.root / "tunnel"
        source = self.root / "source"
        source.mkdir()
        job = "4" * 32
        directory = tunnel / "jobs" / job
        directory.mkdir(parents=True)
        stdout = directory / "stdout"
        stdout.write_bytes(self.archive)
        (directory / "stderr").write_bytes(b"separate")
        db = sqlite3.connect(tunnel / "state.sqlite3")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE plans(id, payload, digest, state, exit_code, stdout_bytes, stdout_dropped)")
        cmd = (f"python3 scripts/worker_v2_cli.py cache-read --round {RID} --task {self.tid} "
               f"--session dual-source --epoch {args[-1]} --package {self.pid} --temporary-output")
        def plan(command):
            s = source.stat()
            payload = json.dumps({"id":job, "command":command, "cwd":str(source), "cwd_device":s.st_dev,
                                  "cwd_inode":s.st_ino, "effective_uid":0, "input":None})
            with db:
                db.execute("DELETE FROM plans")
                db.execute("INSERT INTO plans VALUES(?,?,?,'finished',0,?,0)",
                           (job, payload, sha(payload.encode()), len(self.archive)))

        with patch.object(cache_transfer, "DB", self.core.path), patch.object(cache_transfer, "SOURCE", source), \
                patch.object(cache_transfer, "TUNNEL_STATE", tunnel):
            def acknowledge():
                return cache_transfer.ack(*args, self.pid, job)
            plan(cmd)
            with self.assertRaisesRegex(ProtocolError, "independently verify"):
                acknowledge()
            (self.root / (sha(self.archive) + ".zip")).write_bytes(self.archive)
            worker.verified(*args, verify(worker.plan(*args), self.root))
            self.core.release(*args[1:], "fixture stop")
            for wrong in (cmd.replace("--temporary-output", ""), cmd + " && true",
                          cmd.replace(self.tid, "unrelated-task")):
                plan(wrong)
                with self.assertRaisesRegex(ProtocolError, "exact temporary transfer"):
                    acknowledge()
                self.assertTrue(stdout.is_file())
            plan(cmd)
            stdout.write_bytes(b"x" * len(self.archive))
            with self.assertRaisesRegex(ProtocolError, "identity changed"):
                acknowledge()
            stdout.write_bytes(self.archive)
            self.assertEqual(acknowledge(), acknowledge())
            self.assertFalse(stdout.exists())
            self.assertEqual((directory / "stderr").read_bytes(), b"separate")
            self.assertEqual(self.source.read_bytes(), self.archive)
            self.assertEqual(db.execute("SELECT state FROM plans").fetchone()[0], "finished")

    def test_disk_reserve_stops_temporary_output_before_writing(self):
        stream = io.BytesIO()
        with patch.object(cache_transfer.shutil, "disk_usage") as usage:
            usage.return_value.free = cache_transfer.FREE_RESERVE
            with self.assertRaisesRegex(ProtocolError, "temporary transfer space"):
                cache_transfer.send_temporary(lambda: self.archive, stream, self.root)
            self.assertEqual(stream.getvalue(), b"")
            usage.return_value.free += cache_transfer.PIPE_RESERVE + len(self.archive)
            cache_transfer.send_temporary(lambda: self.archive, stream, self.root)
            self.assertEqual(stream.getvalue(), self.archive)
