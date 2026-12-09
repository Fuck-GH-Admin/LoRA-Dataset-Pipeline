"""Real byte verification and three-session cache reservations on a disposable database."""
import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_coordination_v2 import Core, RID, author, obj
from test_worker_resource_recovery import sha, zipped
import cache_coordinator as cache
import coordinator_v2_cli as cli
import restore_cached_task


class CacheCoordinatorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "cache"
        self.db = self.base / "coord.sqlite3"
        self.c = Core(self.db, self.base)
        self.addCleanup(self.c.close)
        cli.setup(self.c)
        self.c.open_round(RID, cli.MANIFEST_SHA, "f" * 40, [])
        self.catalog = []
        self.packages = []
        self.raw = []

    def add(self, aid, corrupt=False, rating=None, missing=False):
        a = author(aid)
        pid = a["package_ids"][0]
        wid = aid * 100 + 1
        name = f"{wid}_p0.png"
        data = io.BytesIO()
        Image.new("RGB", (2, 3), "green").save(data, "PNG")
        image = data.getvalue()
        blob = zipped({name: image})
        volume = {"number": 1, "file": "part", "size": len(blob), "sha256": sha(blob)}
        p = {"package_id": pid, "author_id": aid, "asset_type": "image_zip", "author_dir": str(aid),
             "archive_name": "images.zip", "archive_size": len(blob), "archive_sha256": sha(blob), "volumes": [volume],
             "works": [{"work_id": wid, "pages": [{"page": 0, "filename": name, "path": name}]}]}
        if not missing:
            directory = self.root / pid / "archive"
            directory.mkdir(parents=True)
            (directory / "images.zip").write_bytes(blob[::-1] if corrupt else blob)
            (directory.parent / "package.json").write_text(obj({**p, "verified_volumes": [volume], "status": "verified"}))
        meta = self.base / "metadata/pixiv_downloads" / str(aid)
        meta.mkdir(parents=True)
        (meta / f"{wid}.json").write_text(obj({"Tags": [rating] if rating else []}))
        self.catalog.append(a)
        self.packages.append(p)
        self.raw.append({"author_id": aid, "work_id": wid, "page": 0, "filename": name, "source_age_rating": rating,
                         "image_meta": {"sha256": sha(image), "decode_status": "ok", "size_bytes": len(image),
                                        "width": 2, "height": 3},
                         "predictions": {m: {"status": "ok"} for m in ("pixai_v1", "camie_v2")}})

    def inputs(self):
        (self.base / "metadata/author-index.jsonl").write_text("".join(obj(a) + "\n" for a in self.catalog))
        directory = self.base / "tags/raw" / cache.RAW_RUN
        directory.mkdir(parents=True)
        data = "".join(obj(r) + "\n" for r in self.raw).encode()
        (directory / "rows").write_bytes(data)
        (directory / "run-manifest.json").write_text(obj({"shards": [{"path": "rows", "sha256": sha(data)}]}))
        mocked = patch.object(cache, "manifest", return_value=self.packages)
        mocked.start()
        self.addCleanup(mocked.stop)

    def test_cache_receipts_and_partial_failures_survive_restart(self):
        self.add(1)
        self.add(2, corrupt=True)
        self.add(3, rating="R18")
        self.add(4, missing=True)
        self.inputs()
        session = "cache-A"
        # A launcher may have already reserved its first window before the run process starts.
        entries = self.c.reserve(RID, session, cache.op_id(RID, session, 1), self.catalog[:3], 16)
        with redirect_stdout(io.StringIO()):
            result = cache.run(self.c, RID, session, self.root, 16, 1)
            done = cache.run(self.c, RID, session, self.root, 16, None)
            self.assertEqual(cache.run(self.c, RID, session, self.root, 16, None), done)
        self.assertEqual((result["reserved"], result["published"]["pages"], done["available"]), (3, 1, 0))
        self.assertEqual((result["status"], done["status"]), ("batch_limit", "exhausted"))
        self.assertEqual(len(done["exceptions"]), 2)
        statuses = dict(self.c.db.execute("SELECT author_id,status FROM authors"))
        self.assertEqual(statuses, {1: "ready", 2: "preparing", 3: "excluded"})
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM coordinator_requests").fetchone()[0], 0)
        proof = json.loads(self.c.db.execute("SELECT evidence FROM verified_packages").fetchone()[0])
        self.assertEqual((proof["mode"], proof["artifacts"], proof["outer_crc"], proof["archive_name"]),
                         ("server_cache", [], None, "images.zip"))
        self.assertTrue(proof["pages"][0]["decode_ok"])
        self.assertTrue(self.c.db.execute("SELECT image_path FROM verified_pages").fetchone()[0].startswith("server-cache:"))
        self.assertEqual(set(e["author_id"] for e in entries), {1, 2, 3})
        # A fresh session can retry the existing deferred task once. Repair its bytes and reuse its task.
        bad = self.root / "pkg-2/archive/images.zip"
        bad.write_bytes(bad.read_bytes()[::-1])
        with redirect_stdout(io.StringIO()):
            repair = cache.run(self.c, RID, "repair-session", self.root, 16, None)
        self.assertEqual((repair["reserved"], repair["recovered"], repair["published"]["pages"]), (1, 1, 1))

    def test_parallel_cache_recovery_respects_live_leases_and_reuses_tasks(self):
        catalog = [author(i) for i in range(1, 66)]
        old = self.c.reserve(RID, "old", "old-op", catalog[:5], 16)
        expired = old[0]
        self.c.db.execute("UPDATE authors SET lease=0 WHERE author_id=?", (expired["author_id"],))

        def reserve(session):
            c = Core(self.db)
            try:
                op = cache.op_id(RID, session, 1)
                first = c.reserve(RID, session, op, catalog, 16, recover_preparing=True)
                self.assertEqual(c.reserve(RID, session, op, catalog, 16, recover_preparing=True), first)
                return first
            finally:
                c.close()

        with ThreadPoolExecutor(3) as pool:
            entries = sum(pool.map(reserve, ("one", "two", "three")), [])
        ids = [e["author_id"] for e in entries]
        self.assertEqual(len(ids), len(set(ids)))
        recovered, = [e for e in entries if e.get("recovered")]
        self.assertEqual(recovered["task_ids"], expired["task_ids"])
        self.assertGreater(recovered["epoch"], expired["epoch"])
        self.assertTrue(set(ids).isdisjoint(e["author_id"] for e in old[1:]))

    def test_resource_hold_rechecks_original_bytes_and_preserves_epoch(self):
        self.add(1)
        self.inputs()
        with redirect_stdout(io.StringIO()):
            cache.run(self.c, RID, "cache-A", self.root, 16, 1)
        task = self.c.claim(RID, "worker")
        tid, epoch = task["id"], task["epoch"]
        self.c.release(RID, tid, "worker", epoch, "resource unavailable", unavailable=True)
        path = self.root / "pkg-1/archive/images.zip"
        original = path.read_bytes()
        with patch.object(restore_cached_task, "manifest", return_value=self.packages), \
                patch("server_cache.CACHE_ROOT", self.root):
            args = self.c, RID, tid, "cache-A", epoch
            with self.assertRaises(cli.ProtocolError):
                restore_cached_task.restore(self.c, RID, tid, "wrong-owner", epoch)
            path.write_bytes(original[::-1])
            with self.assertRaises(ValueError):
                restore_cached_task.restore(*args)
            self.assertEqual(self.c.task_rows(RID, 1)[0]["stage"], "resource_unavailable")
            path.write_bytes(original)
            result = restore_cached_task.restore(*args)
            self.assertEqual(result["status"], "resource_restored")
            next_task = self.c.claim(RID, "replacement")
            self.assertGreater(next_task["epoch"], epoch)
            self.assertEqual(restore_cached_task.restore(*args), result)


    def test_expired_artifact_can_use_independently_verified_original_cache(self):
        self.add(1);self.inputs()
        with redirect_stdout(io.StringIO()):
            cache.run(self.c,RID,"cache-A",self.root,16,1)
        task=self.c.claim(RID,"worker")
        tid,epoch=task["id"],task["epoch"]
        self.c.release(RID,tid,"worker",epoch,"artifact unavailable",unavailable=True)
        self.c.db.execute("UPDATE verified_packages SET evidence=json_set(evidence,'$.mode','package_artifact')")
        with patch.object(restore_cached_task,"manifest",return_value=self.packages),patch("server_cache.CACHE_ROOT",self.root):
            receipt=restore_cached_task.restore(self.c,RID,tid,"cache-A",epoch)
        self.assertEqual(receipt["mode"],"server_cache")
        self.assertEqual(json.loads(self.c.db.execute("SELECT evidence FROM verified_packages").fetchone()[0])["mode"],"server_cache")
