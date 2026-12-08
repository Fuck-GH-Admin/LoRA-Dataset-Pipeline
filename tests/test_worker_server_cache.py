"""Dual-source selection, lease-scoped byte transfer and independent client verification."""
import base64
import copy
from contextlib import redirect_stdout
import io
import json
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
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

    def test_source_option_claims_only_tasks_whose_whole_scope_is_accessible(self):
        reserved = self.core.reserve(RID, "coordinator", "source-test", [author(2), author(3)])
        fake_verify(self.core, reserved)
        artifact = {"mode": "package_artifact", "artifacts": [
            {"sha256": SHA, "expires_at": "2099-01-01T00:00:00Z"}]}
        for entry in reserved:
            self.core.db.execute("UPDATE verified_packages SET evidence=? WHERE package_id=?",
                                 (obj(artifact), entry["package_ids"][0]))
        mixed = next(entry for entry in reserved if entry["author_id"] == 3)
        mixed_id, = mixed["task_ids"]
        self.core.db.execute("""UPDATE tasks SET scope=json_insert(scope,'$.package_ids[#]',?) WHERE id=?""",
                             (self.pid, mixed_id))
        artifact_id, = next(entry for entry in reserved if entry["author_id"] == 2)["task_ids"]

        def cli(*args):
            output = io.StringIO()
            with patch.object(sys, "argv", ["worker_v2_cli.py", "--db", str(self.core.path), *args]), redirect_stdout(output):
                worker.main()
            return json.loads(output.getvalue())

        self.assertEqual(cli("state")["claimable_tasks"], 1)
        stats = cli("state", "--source", "any")
        self.assertEqual(stats, cli("state", "--include-server-cache"))
        self.assertEqual((stats["claimable_tasks"], stats["claimable_artifact_tasks"],
                          stats["claimable_server_cache_tasks"]), (3, 1, 1))
        self.assertEqual(cli("state", "--source", "server-cache")["claimable_tasks"], 1)
        def claim(session, *options):
            return cli("claim-next", "--round", RID, "--session", session, "--slot", "1", *options)

        cached = claim("chat-only", "--source", "server-cache")
        self.assertEqual(cached["id"], self.tid)
        self.assertEqual(claim("chat-only", "--source", "any"), cached)
        self.assertEqual(claim("artifact-only")["id"], artifact_id)
        for source in ("server-cache", "artifact"):
            self.assertEqual(claim("empty-" + source, "--source", source)["status"], "empty")
        self.assertEqual(claim("all", "--include-server-cache")["id"], mixed_id)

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
        plan = {"packages": [{**self.entry, "cache_challenge": SHA}]}
        def chunk(start, end):
            return {"job_id": "job", "state": "finished", "stream": "stdout", "encoding": "base64",
                    "dropped_bytes": 0, "available_bytes": size, "offset": start, "next_offset": end,
                    "eof": end == size, "data": base64.b64encode(self.archive[start:end]).decode("ascii")}

        a, b = chunk(0, 7), chunk(7, size)
        def run(*chunks):
            return receive(plan, self.pid, "job", self.root / "downloads", map(obj, chunks), with_proof=True)

        received = run(a, a, b)
        target = Path(received["archive"])
        self.assertEqual(received["cache_proof"], sha(bytes.fromhex(SHA) + self.archive))
        self.assertEqual(target.read_bytes(), self.archive)
        for chunks in ([b], [a], [a, {**b, "job_id": "other"}],
                       [a, {**b, "dropped_bytes": 1}], [{**a, "data": "QUFBQUFBQQ=="}, b]):
            with self.subTest(chunks=len(chunks)), self.assertRaises(ValueError):
                run(*chunks)
            self.assertEqual(target.read_bytes(), self.archive)

    def tunnel(self):
        tunnel = self.root / "tunnel"
        tunnel.mkdir()
        source = self.root / "source"
        source.mkdir()
        for k, v in {"DB": self.core.path, "SOURCE": source, "TUNNEL_STATE": tunnel}.items():
            handle = patch.object(cache_transfer, k, v)
            handle.start()
            self.addCleanup(handle.stop)
        handle = patch.object(cache_transfer, "cache_archive", return_value=self.source)
        handle.start()
        self.addCleanup(handle.stop)
        db = sqlite3.connect(tunnel / "state.sqlite3")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE plans(id PRIMARY KEY, payload, digest, state, exit_code, stdout_bytes, stdout_dropped, expires)")
        return db

    def transfer_job(self, db, job, args, suffix="", state="finished", data=None, command=None):
        _, rid, tid, session, epoch = args
        cmd = command or (f"python3 scripts/worker_v2_cli.py cache-read --round {rid} --task {tid} "
                          f"--session {session} --epoch {epoch} --package {self.pid} --temporary-output" + suffix)
        directory = cache_transfer.TUNNEL_STATE / "jobs" / job
        directory.mkdir(parents=True, exist_ok=True)
        source = cache_transfer.SOURCE
        s = source.stat()
        payload = json.dumps({"id": job, "command": cmd, "cwd": str(source), "cwd_device": s.st_dev,
                              "cwd_inode": s.st_ino, "effective_uid": 0, "input": None})
        data = self.archive if data is None else data
        with db:
            db.execute("INSERT OR REPLACE INTO plans VALUES(?,?,?,?,0,?,0,0)",
                       (job, payload, sha(payload.encode()), state, len(data)))
        stdout = directory / "stdout"
        stdout.write_bytes(data)
        (directory / "stderr").write_bytes(b"separate")
        return stdout

    def test_temporary_stdout_ack_requires_exact_job_and_survives_release(self):
        args = self.claim()
        db = self.tunnel()
        job = "4" * 32
        stdout = self.transfer_job(db, job, args)
        def acknowledge():
            return cache_transfer.ack(*args, self.pid, job)
        with self.assertRaisesRegex(ProtocolError, "independently verify"):
            acknowledge()
        (self.root / (sha(self.archive) + ".zip")).write_bytes(self.archive)
        worker.verified(*args, verify(worker.plan(*args), self.root))
        self.core.release(*args[1:], "fixture stop")
        for other in ({"command": "pwd"}, {"suffix": " && true"}):
            self.transfer_job(db, job, args, **other)
            with self.assertRaisesRegex(ProtocolError, "exact temporary transfer"):
                acknowledge()
            self.assertTrue(stdout.is_file())
        self.transfer_job(db, job, args)
        stdout.write_bytes(b"x" * len(self.archive))
        with self.assertRaisesRegex(ProtocolError, "identity changed"):
            acknowledge()
        stdout.write_bytes(self.archive)
        self.assertEqual(acknowledge(), acknowledge())
        self.assertFalse(stdout.exists())
        self.assertEqual((stdout.parent / "stderr").read_bytes(), b"separate")
        self.assertEqual(self.source.read_bytes(), self.archive)
        self.assertEqual(db.execute("SELECT state FROM plans").fetchone()[0], "finished")

    def test_early_ack_releases_one_validated_copy_before_task_verification(self):
        args = self.claim()
        job = "c" * 32
        stdout = self.transfer_job(self.tunnel(), job, args)
        with self.assertRaisesRegex(ProtocolError, "incorrect cache byte proof"):
            cache_transfer.ack(*args, self.pid, job, "0"*64)
        self.assertTrue(stdout.exists())
        seed = worker.plan(*args)["packages"][0]["cache_challenge"]
        proof = sha(bytes.fromhex(seed) + self.archive)
        first = cache_transfer.ack(*args, self.pid, job, proof)
        self.assertEqual(first, cache_transfer.ack(*args, self.pid, job, proof))
        self.assertFalse(stdout.exists())
        self.assertFalse(worker.has_verification(*args))
        self.assertEqual(self.core.owned_task(*args[1:])["owner"], args[3])

    def test_pressure_reaps_only_abandoned_proven_stdout_and_resumes_index(self):
        args = self.claim()
        db = self.tunnel()
        stale = self.transfer_job(db, "1"*32, args)
        self.core.release(*args[1:], "client interrupted")
        new = worker.claim_next(self.core, RID, "replacement", 1, True)
        active_args = (self.core, RID, self.tid, "replacement", new["epoch"])
        active = self.transfer_job(db, "2"*32, active_args)
        unrelated = self.transfer_job(db, "3"*32, args, suffix=" && true")
        bad = self.transfer_job(db, "4"*32, args, data=b"0"*len(self.archive))
        partial = self.transfer_job(db, "5"*32, args, state="cancelled", data=self.archive[:18])
        with patch.object(cache_transfer, "SCAN_LIMIT", 2), patch.object(cache_transfer.shutil, "disk_usage") as usage:
            usage.return_value.free = 0
            for _ in range(3):
                with self.assertRaisesRegex(ProtocolError, "temporary transfer space"):
                    cache_transfer.reclaim_if_needed(self.core, 1)
            self.assertFalse(stale.exists())
            self.assertFalse(partial.exists())
            self.assertTrue(active.exists())
            self.assertTrue(unrelated.exists())
            self.assertTrue(bad.exists())
            self.assertEqual(db.execute("SELECT count(*) FROM plans").fetchone()[0], 5)
            self.core.release(*active_args[1:], "done")
            with self.assertRaisesRegex(ProtocolError, "temporary transfer space"):
                cache_transfer.reclaim_if_needed(self.core, 1)
            self.assertFalse(active.exists())

    def test_disk_reserve_stops_temporary_output_before_writing(self):
        stream = io.BytesIO()
        self.tunnel()
        with patch.object(cache_transfer.shutil, "disk_usage") as usage:
            usage.return_value.free = cache_transfer.FREE_RESERVE
            with self.assertRaisesRegex(ProtocolError, "temporary transfer space"):
                cache_transfer.send_temporary(lambda: self.archive, stream, self.core)
            self.assertEqual(stream.getvalue(), b"")
            usage.return_value.free += cache_transfer.PIPE_RESERVE + len(self.archive)
            cache_transfer.send_temporary(lambda: self.archive, stream, self.core)
            self.assertEqual(stream.getvalue(), self.archive)

    def test_expired_lease_output_makes_room_for_next_delivery(self):
        old = self.claim()
        stdout = self.transfer_job(self.tunnel(), "1"*32, old)
        self.core.db.execute("UPDATE tasks SET lease=0 WHERE id=?", (self.tid,))
        fresh = worker.claim_next(self.core, RID, "replacement", 1, True)
        def load_current():
            return worker.cache_read(self.core, RID, self.tid, "replacement", fresh["epoch"], self.pid)
        reserve = cache_transfer.FREE_RESERVE + cache_transfer.PIPE_RESERVE
        def actual(_):
            return SimpleNamespace(free=reserve if stdout.exists() else reserve + len(self.archive))
        stream = io.BytesIO()
        with patch.object(cache_transfer.shutil, "disk_usage", side_effect=actual):
            cache_transfer.send_temporary(load_current, stream, self.core)
        self.assertEqual(stream.getvalue(), self.archive)
        self.assertFalse(stdout.exists())
        self.assertEqual(self.source.read_bytes(), self.archive)
