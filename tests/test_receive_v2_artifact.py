import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import receive_v2_artifact as receiver


class ArtifactReceiverTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.downloads = Path(temp.name) / "downloads"
        self.downloads.mkdir()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as out:
            out.writestr("entry", b"fixture")
        self.data = buf.getvalue()
        self.target = self.downloads / "47.zip"
        self.plan = {"packages": [{"mode": "package_artifact", "artifacts": [
            {"id": 47, "sha256": hashlib.sha256(self.data).hexdigest(), "size_bytes": len(self.data)}]}]}
        self.result = {"artifact_id": 47, "file_uri": {"download_url": "https://example.org/opaque?sig=PRIVATE"}}

    def test_connector_envelope_and_validated_replay(self):
        with patch.object(receiver, "open_download", return_value=io.BytesIO(self.data)) as fetch:
            result = receiver.receive(self.plan, 47, self.downloads, response={"structuredContent": self.result})
            self.assertFalse(result["reused"])
            replay = receiver.receive(self.plan, 47, self.downloads, response=self.result)
            self.assertTrue(replay["reused"])
            self.assertEqual(fetch.call_count, 1)
            with self.assertRaisesRegex(ValueError, "ID does not match"):
                receiver.receive(self.plan, 47, self.downloads, response={**self.result, "artifact_id": 48})
        self.assertEqual(self.target.read_bytes(), self.data)

    def test_bad_transfer_preserves_previous_file_and_another_attempt_can_repair(self):
        self.target.write_bytes(b"previous")
        bad_copies = (self.data[:-8], self.data + b"X", b"X" + self.data[1:])
        for damaged in bad_copies:
            with self.subTest(size=len(damaged)), patch.object(receiver, "open_download", return_value=io.BytesIO(damaged)):
                with self.assertRaisesRegex(ValueError, "length or SHA-256 mismatch"):
                    receiver.receive(self.plan, 47, self.downloads, response=self.result)
                self.assertEqual(self.target.read_bytes(), b"previous")
                self.assertEqual(list(self.downloads.iterdir()), [self.target])
        mounted = self.downloads.parent / "reference"
        mounted.write_bytes(self.data)
        receiver.receive(self.plan, 47, self.downloads, mounted=mounted)
        self.assertEqual(self.target.read_bytes(), self.data)

    def test_signed_url_errors_do_not_expose_the_url(self):
        with patch.object(receiver, "open_download", side_effect=ValueError("bad redirect to URL?sig=PRIVATE")):
            with self.assertRaisesRegex(ValueError, "read/write failed") as failure:
                receiver.receive(self.plan, 47, self.downloads, response=self.result)
            self.assertNotIn("PRIVATE", str(failure.exception))
        self.assertFalse(self.target.exists())
