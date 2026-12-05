import subprocess
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from quark_package_export import (
    QUARK_MAX_ATTEMPTS,
    QuarkBrowser,
    _quark_retryable,
    _quark_retry_delay,
    run_cli,
    download_volume,
)


class QuarkRetryTests(unittest.TestCase):
    def process(self, code=1, stderr=""):
        return subprocess.CompletedProcess(["quark"], code, "", stderr)

    def test_known_transient_codes_retry(self):
        for code in (1007, 53000, 429, 500, 502, 503, 504):
            self.assertTrue(_quark_retryable({"code": code}, self.process()))

    def test_network_errors_retry(self):
        for message in ("ETIMEDOUT", "ECONNRESET", "socket hang up", "network error", "请求超时"):
            self.assertTrue(_quark_retryable({"code": 1, "msg": message}, self.process()))

    def test_permanent_auth_and_permission_errors_do_not_retry(self):
        for message in ("invalid token", "permission denied", "file not found", "无权限"):
            self.assertFalse(_quark_retryable({"code": 1, "msg": message}, self.process()))

    def test_opaque_nonzero_quark_errors_get_bounded_retries(self):
        self.assertTrue(_quark_retryable({"code": 7777}, self.process()))
        self.assertEqual(QUARK_MAX_ATTEMPTS, 6)

    def test_retry_after_is_respected(self):
        self.assertGreaterEqual(_quark_retry_delay(1, {"retry_after": 12}), 12)

    def test_run_cli_converts_timeout_into_retryable_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            cli = Path(tmp) / "scripts" / "quark-drive.cjs"
            cli.parent.mkdir(parents=True)
            cli.write_text("", encoding="utf-8")
            with patch("quark_package_export.subprocess.run", side_effect=subprocess.TimeoutExpired(["node"], 1)):
                process, rows = run_cli(cli, ["browse"], {}, timeout=1)
        self.assertEqual(process.returncode, 124)
        self.assertTrue(_quark_retryable(None, process))
        self.assertEqual(rows, [])

    def test_browse_retries_1007_until_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            cli = Path(tmp) / "scripts" / "quark-drive.cjs"
            cli.parent.mkdir(parents=True)
            cli.write_text("", encoding="utf-8")
            work = Path(tmp) / "work"
            attempts = {"count": 0}

            def fake_run_cli(cli_path, args, env, timeout=1800):
                attempts["count"] += 1
                task_dir = Path(args[args.index("--task-dir") + 1])
                task_dir.mkdir(parents=True, exist_ok=True)
                if attempts["count"] < 5:
                    proc = subprocess.CompletedProcess(["node"], 1, "", "")
                    return proc, [{"action": "browse", "type": "result", "code": 1007, "msg": "temporary"}]
                inventory = task_dir / "inventory.jsonl"
                inventory.write_text('{"filename":"one.zip","fid":"123","file_type":"1"}\n', encoding="utf-8")
                proc = subprocess.CompletedProcess(["node"], 0, "", "")
                return proc, [{"action": "browse", "type": "result", "code": 0, "data": {"file_path": str(inventory)}}]

            browser = QuarkBrowser(cli, work, {})
            with patch("quark_package_export.run_cli", side_effect=fake_run_cli), patch("quark_package_export.time.sleep"):
                items = browser.browse("root")
            self.assertEqual(attempts["count"], 5)
            self.assertEqual(items[0]["filename"], "one.zip")


    def test_download_retries_transient_quark_error_then_verifies_sha(self):
        payload = b"verified-quark-volume"
        expected_sha = hashlib.sha256(payload).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = root / "scripts" / "quark-drive.cjs"
            cli.parent.mkdir(parents=True)
            cli.write_text("", encoding="utf-8")
            work = root / "work"
            browser = QuarkBrowser(cli, work, {})
            browser.browse = lambda fid: [{
                "filename": "volume.zip.001", "fid": "file-fid",
                "file_type": "1", "size": len(payload)
            }]
            attempts = {"count": 0}

            def fake_run_cli(cli_path, args, env, timeout=1800):
                attempts["count"] += 1
                output_dir = Path(args[args.index("--output-dir") + 1])
                if attempts["count"] < 3:
                    return (
                        subprocess.CompletedProcess(["node"], 1, "", ""),
                        [{"action":"download","type":"result","code":53000,"msg":"server internal error"}],
                    )
                output_dir.mkdir(parents=True, exist_ok=True)
                (output_dir / "volume.zip.001").write_bytes(payload)
                return (
                    subprocess.CompletedProcess(["node"], 0, "", ""),
                    [{"action":"download","type":"result","code":0,"msg":"ok"}],
                )

            with patch("quark_package_export.run_cli", side_effect=fake_run_cli), patch("quark_package_export.time.sleep"):
                result = download_volume(
                    browser, "folder-fid",
                    {"file":"volume.zip.001","size":len(payload),"sha256":expected_sha},
                    work / "volumes", {},
                )
            self.assertEqual(attempts["count"], 3)
            self.assertEqual(result.read_bytes(), payload)

    def test_download_stops_immediately_on_permanent_permission_error(self):
        payload = b"unused"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = root / "scripts" / "quark-drive.cjs"
            cli.parent.mkdir(parents=True)
            cli.write_text("", encoding="utf-8")
            browser = QuarkBrowser(cli, root / "work", {})
            browser.browse = lambda fid: [{
                "filename":"volume.zip.001","fid":"file-fid","file_type":"1","size":len(payload)
            }]
            attempts = {"count":0}
            def fake_run_cli(cli_path,args,env,timeout=1800):
                attempts["count"] += 1
                return (
                    subprocess.CompletedProcess(["node"],1,"",""),
                    [{"action":"download","type":"result","code":403,"msg":"permission denied"}],
                )
            with patch("quark_package_export.run_cli",side_effect=fake_run_cli), patch("quark_package_export.time.sleep"):
                with self.assertRaises(Exception):
                    download_volume(
                        browser,"folder-fid",
                        {"file":"volume.zip.001","size":len(payload),"sha256":hashlib.sha256(payload).hexdigest()},
                        root/"volumes",{},
                    )
            self.assertEqual(attempts["count"],1)


    def test_download_retries_temporary_listing_miss_until_volume_appears(self):
        payload = b"eventually-visible-volume"
        expected_sha = hashlib.sha256(payload).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = root / "scripts" / "quark-drive.cjs"
            cli.parent.mkdir(parents=True)
            cli.write_text("", encoding="utf-8")
            browser = QuarkBrowser(cli, root / "work", {})
            listing = {"count":0}
            def fake_browse(fid):
                listing["count"] += 1
                if listing["count"] < 4:
                    return []
                return [{"filename":"volume.zip.001","fid":"file-fid","file_type":"1","size":len(payload)}]
            browser.browse = fake_browse
            attempts = {"count":0}
            def fake_run_cli(cli_path,args,env,timeout=1800):
                attempts["count"] += 1
                output_dir = Path(args[args.index("--output-dir") + 1])
                output_dir.mkdir(parents=True,exist_ok=True)
                (output_dir / "volume.zip.001").write_bytes(payload)
                return (
                    subprocess.CompletedProcess(["node"],0,"",""),
                    [{"action":"download","type":"result","code":0,"msg":"ok"}],
                )
            with patch("quark_package_export.run_cli",side_effect=fake_run_cli), patch("quark_package_export.time.sleep"):
                result=download_volume(
                    browser,"folder-fid",
                    {"file":"volume.zip.001","size":len(payload),"sha256":expected_sha},
                    root/"volumes",{},
                )
            self.assertEqual(listing["count"],4)
            self.assertEqual(attempts["count"],1)
            self.assertEqual(result.read_bytes(),payload)



if __name__ == "__main__":
    unittest.main()
