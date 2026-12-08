"""Acceptance and failure paths for a real cache ZIP, a disposable lease and native view jobs."""
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
import test_worker_server_cache as cache_fixtures
import worker_cache_chat as chat
import worker_v2_cli as worker
from coordination_v2 import ProtocolError


class NativeCacheTests(unittest.TestCase):
    def setUp(self):
        fixture = cache_fixtures.WorkerCacheTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture = fixture
        self.args = fixture.claim()
        self.tunnel = fixture.tunnel()
        free = patch.object(chat.spool.shutil, "disk_usage", return_value=SimpleNamespace(free=5 * 1024**3))
        self.usage = free.start()
        self.addCleanup(free.stop)

    def view(self, work=101, page=0, crop=None):
        out = io.BytesIO()
        chat.view(*self.args, work, page, crop, out)
        return out.getvalue()

    def job(self, job="b" * 32, data=None, command=None):
        _, rid, tid, session, epoch = self.args
        cmd = (f"{chat.spool.VIEW_PREFIX} --round {rid} --task {tid} --session {session} "
               f"--epoch {epoch} --work 101 --page 0 --temporary-output")
        return self.fixture.transfer_job(self.tunnel, job, self.args, command=command or cmd,
                                         data=self.fixture.image if data is None else data)

    def test_cache_bytes_verify_then_scope_limited_actual_original(self):
        with self.assertRaisesRegex(ProtocolError, "verify this lease"):
            self.view()
        result = chat.verify_lease(*self.args)
        self.assertEqual(result["verification_method"], "worker_server_cache")
        self.assertEqual(result, chat.verify_lease(*self.args))
        self.assertEqual(self.view(), self.fixture.image)
        with self.assertRaisesRegex(ProtocolError, "outside"):
            self.view(page=1)
        detail = self.view(crop=[3, 2, 7, 5])
        with Image.open(io.BytesIO(detail)) as image:
            self.assertEqual(image.size, (4, 3))
        with self.assertRaisesRegex(ProtocolError, "outside the original"):
            self.view(crop=[0, 0, 14, 3])
        self.fixture.source.write_bytes(b"x" * len(self.fixture.archive))
        with self.assertRaisesRegex((ProtocolError,ValueError), "archive"):
            self.view()
        with self.assertRaisesRegex((ProtocolError,ValueError), "archive"):
            chat.verify_lease(*self.args)

    def test_fence_during_render_does_not_emit_old_lease_image(self):
        chat.verify_lease(*self.args)
        def interrupt(data, crop):
            self.fixture.core.release(*self.args[1:], "fixture interruption")
            return data
        out = io.BytesIO()
        with patch.object(chat, "native_image", interrupt), self.assertRaisesRegex(ProtocolError, "fenced"):
            chat.view(*self.args, 101, 0, None, out)
        self.assertEqual(out.getvalue(), b"")

    def test_validated_ack_after_release_and_incremental_stale_output_recovery(self):
        chat.verify_lease(*self.args)
        self.view()
        received = self.job()
        stale = self.job("c" * 32)
        other = self.job("d" * 32, command="echo unrelated")
        corrupt = self.job("e" * 32, data=b"x" * len(self.fixture.image))
        self.assertEqual(chat.ack_view(*self.args, "b"*32)["status"], "view_output_released")
        self.assertFalse(received.exists())
        self.assertEqual(chat.ack_view(*self.args, "b"*32)["status"], "view_output_released")
        with self.assertRaisesRegex(ProtocolError, "another lease"):
            chat.ack_view(*self.args[:-1], self.args[-1]+1, "c"*32)
        with self.assertRaisesRegex(ProtocolError, "identity changed"):
            chat.ack_view(*self.args, "e"*32)
        self.usage.return_value.free = 0
        with self.assertRaisesRegex(ProtocolError, "insufficient"):
            chat.spool.reclaim_if_needed(self.fixture.core, 1)
        self.assertTrue(stale.exists())
        self.fixture.core.release(*self.args[1:], "fixture stop")
        with self.assertRaisesRegex(ProtocolError, "insufficient"):
            chat.spool.reclaim_if_needed(self.fixture.core, 1)
        self.assertFalse(stale.exists())
        self.assertTrue(other.exists())
        self.assertTrue(corrupt.exists())
        self.assertTrue(self.fixture.source.is_file())

    def test_native_budget_and_non_cache_plan(self):
        image = Image.effect_noise((1500, 1500), 100)
        file = io.BytesIO()
        image.save(file, format="PNG")
        self.assertGreater(file.tell(), chat.NATIVE_LIMIT)
        data = chat.native_image(file.getvalue(), None)
        self.assertLessEqual(len(data), chat.NATIVE_LIMIT)
        with Image.open(io.BytesIO(data)) as preview:
            preview.load()
            self.assertEqual(preview.format, "JPEG")
        plan = worker.plan(*self.args)
        plan["packages"][0]["mode"] = "package_artifact"
        with patch.object(worker, "plan", return_value=plan), self.assertRaisesRegex(ProtocolError, "cache-only"):
            chat.verify_lease(*self.args)


if __name__ == "__main__":
    unittest.main()
