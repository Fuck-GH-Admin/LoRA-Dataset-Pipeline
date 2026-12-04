import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from scripts.quark_package_export import (  # noqa: E402
    ExportError,
    command_encrypt,
    command_export,
    command_export_volume,
    load_manifest,
    parse_package_ids,
    select_packages,
    validate_package_record,
    verify_and_extract_image_zip,
)
from scripts.decrypt_quark_package_artifact import (  # noqa: E402
    decrypt_and_extract,
)


def sample_package():
    return {
        "package_id": "author-1-work-11-0001",
        "asset_type": "image_zip",
        "author_id": 1,
        "author_name": "Artist",
        "quark_directory": "traindata/pixiv_downloads/Artist (1)",
        "archive_name": "package-0001.zip",
        "archive_size": 7,
        "archive_sha256": "a" * 64,
        "volumes": [
            {"number": 2, "file": "package-0001.zip.002", "size": 4, "sha256": "b" * 64},
            {"number": 1, "file": "package-0001.zip.001", "size": 3, "sha256": "c" * 64},
        ],
        "works": [
            {
                "work_id": 11,
                "page_count": 1,
                "pages": [
                    {"page": 0, "filename": "11_p0.jpg", "path": "Artist (1)/11_p0.jpg"}
                ],
            }
        ],
    }


class PackageManifestTests(unittest.TestCase):
    def test_parse_package_ids_accepts_multiple_separators_and_deduplicates(self):
        self.assertEqual(
            parse_package_ids("pkg-a, pkg-b\npkg-a;pkg-c"),
            ["pkg-a", "pkg-b", "pkg-c"],
        )

    def test_parse_package_ids_rejects_empty_input(self):
        with self.assertRaises(ExportError):
            parse_package_ids(" , ; \n ")

    def test_parse_package_ids_has_no_500_item_limit(self):
        package_ids = [f"pkg-{index:04d}" for index in range(600)]
        self.assertEqual(parse_package_ids("\n".join(package_ids)), package_ids)

    def test_manifest_record_sorts_volumes_by_number(self):
        package = validate_package_record(sample_package())
        self.assertEqual(
            [item["number"] for item in package["volumes"]],
            [1, 2],
        )

    def test_manifest_rejects_path_traversal(self):
        package = sample_package()
        package["quark_directory"] = "traindata/../outside"
        with self.assertRaises(ExportError):
            validate_package_record(package)

    def test_manifest_rejects_volume_size_mismatch(self):
        package = sample_package()
        package["volumes"][0]["size"] = 5
        with self.assertRaises(ExportError):
            validate_package_record(package)

    def test_unknown_package_id_is_rejected(self):
        package = validate_package_record(sample_package())
        with self.assertRaises(ExportError):
            select_packages({package["package_id"]: package}, "not-in-manifest")

    def test_repository_manifest_is_valid_and_contains_static_and_ugoira_assets(self):
        manifest = load_manifest(REPO_ROOT / "metadata" / "package-manifest.jsonl")
        self.assertGreater(len(manifest), 0)
        self.assertIn("100098857-f1c6f6f4b272-0001", manifest)
        ugoira = [
            package for package in manifest.values()
            if package["asset_type"] == "ugoira_archive"
        ]
        self.assertGreater(len(ugoira), 0)
        selected = select_packages(
            manifest,
            "100098857-f1c6f6f4b272-0001," + ugoira[0]["package_id"],
        )
        self.assertEqual(len(selected), 2)


class ArchiveValidationTests(unittest.TestCase):
    def test_valid_image_zip_is_checked_and_extracted(self):
        package = validate_package_record(sample_package())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive_path = root / "package.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("Artist (1)/11_p0.jpg", b"not-a-real-jpeg-but-a-test-payload")
            output = root / "images"
            extracted = verify_and_extract_image_zip(archive_path, package, output)
            self.assertEqual(len(extracted), 1)
            self.assertEqual(
                (output / "Artist (1)" / "11_p0.jpg").read_bytes(),
                b"not-a-real-jpeg-but-a-test-payload",
            )

    def test_zip_path_traversal_is_rejected(self):
        package = validate_package_record(sample_package())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive_path = root / "malicious.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("../escape.txt", b"escape")
            with self.assertRaises(ExportError):
                verify_and_extract_image_zip(archive_path, package, root / "images")


class MockQuarkCliTests(unittest.TestCase):
    def test_selected_multi_volume_package_is_downloaded_and_recovered_end_to_end(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_dir = root / "quark-source"
            source_dir.mkdir()
            archive_path = source_dir / "package-0001.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("Artist (1)/11_p0.jpg", b"mock image bytes")
            archive_bytes = archive_path.read_bytes()
            split_at = max(1, len(archive_bytes) // 2)
            volume_bytes = {
                1: archive_bytes[:split_at],
                2: archive_bytes[split_at:],
            }
            volume_paths = {}
            for number, data in volume_bytes.items():
                volume_path = source_dir / f"package-0001.zip.{number:03d}"
                volume_path.write_bytes(data)
                volume_paths[number] = volume_path

            import hashlib
            package = {
                "package_id": "author-1-work-11-0001",
                "asset_type": "image_zip",
                "author_id": 1,
                "author_name": "Artist",
                "quark_directory": "traindata/pixiv_downloads/Artist (1)",
                "archive_name": "package-0001.zip",
                "archive_size": len(archive_bytes),
                "archive_sha256": hashlib.sha256(archive_bytes).hexdigest(),
                "volumes": [
                    {
                        "number": 2,
                        "file": "package-0001.zip.002",
                        "size": len(volume_bytes[2]),
                        "sha256": hashlib.sha256(volume_bytes[2]).hexdigest(),
                    },
                    {
                        "number": 1,
                        "file": "package-0001.zip.001",
                        "size": len(volume_bytes[1]),
                        "sha256": hashlib.sha256(volume_bytes[1]).hexdigest(),
                    },
                ],
                "works": [{
                    "work_id": 11,
                    "page_count": 1,
                    "pages": [{
                        "page": 0,
                        "filename": "11_p0.jpg",
                        "path": "Artist (1)/11_p0.jpg",
                    }],
                }],
            }
            manifest_path = root / "manifest.jsonl"
            manifest_path.write_text(json.dumps(package) + "\n", encoding="utf-8")

            cli_root = root / "fake-cli"
            cli_dir = cli_root / "scripts"
            cli_dir.mkdir(parents=True)
            cli_path = cli_dir / "quark-drive.cjs"
            source_literal = json.dumps({
                "4": {
                    "source": str(volume_paths[1]),
                    "filename": "package-0001.zip.001",
                },
                "5": {
                    "source": str(volume_paths[2]),
                    "filename": "package-0001.zip.002",
                },
            })
            fake_cli = (
                r"""
const fs = require("node:fs");
const path = require("node:path");
const argv = process.argv.slice(2);
const value = (flag) => argv[argv.indexOf(flag) + 1];
const sources = SOURCE_VOLUMES;
if (argv[0] === "browse") {
  const parent = value("--parent-fid");
  const task = value("--task-dir");
  const tree = {
    "0": [{filename:"traindata", fid:"1", file_type:"0"}],
    "1": [{filename:"pixiv_downloads", fid:"2", file_type:"0"}],
    "2": [{filename:"Artist (1)", fid:"3", file_type:"0"}],
    "3": [
      {filename:"package-0001.zip.002", fid:"5", file_type:"1", size: VOLUME2_SIZE},
      {filename:"package-0001.zip.001", fid:"4", file_type:"1", size: VOLUME1_SIZE}
    ]
  };
  if (!tree[parent]) process.exit(4);
  fs.mkdirSync(task, {recursive:true});
  const inventory = path.join(task, "inventory.jsonl");
  fs.writeFileSync(inventory, tree[parent].map(x => JSON.stringify(x)).join("\n") + "\n");
  console.log(JSON.stringify({action:"browse", type:"result", code:0, data:{file_path:inventory}}));
} else if (argv[0] === "download") {
  const source = sources[value("--fid")];
  if (!source) process.exit(5);
  const out = value("--output-dir");
  fs.mkdirSync(out, {recursive:true});
  fs.copyFileSync(source.source, path.join(out, source.filename));
  console.log(JSON.stringify({action:"download", type:"result", code:0}));
} else {
  process.exit(6);
}
"""
                .replace("SOURCE_VOLUMES", source_literal)
                .replace("VOLUME1_SIZE", str(len(volume_bytes[1])))
                .replace("VOLUME2_SIZE", str(len(volume_bytes[2])))
            )
            cli_path.write_text(fake_cli, encoding="utf-8")

            output_dir = root / "export"
            work_dir = root / "work"
            args = type("Args", (), {
                "manifest": str(manifest_path),
                "package_ids": "author-1-work-11-0001",
                "cli": str(cli_path),
                "work_dir": str(work_dir),
                "output_dir": str(output_dir),
            })()
            command_export(args)

            recovered_archive = (
                output_dir / "packages" / package["package_id"]
                / "archive" / "package-0001.zip"
            )
            self.assertEqual(recovered_archive.read_bytes(), archive_bytes)
            package_report = json.loads(
                (output_dir / "packages" / package["package_id"] / "package.json")
                .read_text(encoding="utf-8")
            )
            self.assertEqual(package_report["archive_image_member_count"], 1)
            self.assertEqual(package_report["expected_page_count"], 1)
            self.assertEqual(package_report["volume_count"], 2)
            self.assertEqual(
                [volume["number"] for volume in package_report["verified_volumes"]],
                [1, 2],
            )
            self.assertFalse(
                (output_dir / "packages" / package["package_id"] / "images").exists()
            )
            summary = json.loads(
                (output_dir / "export-summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(summary["selected_package_ids"], [package["package_id"]])
            self.assertEqual(summary["total_volume_count"], 2)
            self.assertEqual(summary["total_archive_image_members"], 1)


    def test_export_volume_writes_only_one_verified_original_volume(self):
        import hashlib
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "package-0001.zip.001"
            source_bytes = b"original volume bytes"
            source.write_bytes(source_bytes)
            package = sample_package()
            package["volumes"] = [{
                "number": 1,
                "file": source.name,
                "size": len(source_bytes),
                "sha256": hashlib.sha256(source_bytes).hexdigest(),
            }]
            package["archive_size"] = len(source_bytes)
            package["archive_sha256"] = "a" * 64
            manifest = root / "manifest.jsonl"
            manifest.write_text(json.dumps(package)+"\\n",encoding="utf-8")
            cli = root / "quark-drive.cjs"
            cli.write_text("// fake",encoding="utf-8")
            args = type("Args", (), {
                "manifest":str(manifest),
                "package_id":package["package_id"],
                "volume_number":1,
                "cli":str(cli),
                "work_dir":str(root/"work"),
                "output_dir":str(root/"payload"),
            })()
            with patch("scripts.quark_package_export.QuarkBrowser.resolve_directory", return_value="fid"), \\
                 patch("scripts.quark_package_export.download_volume", return_value=source):
                command_export_volume(args)
            payload = root/"payload"/"packages"/package["package_id"]
            self.assertEqual((payload/"volumes"/source.name).read_bytes(),source_bytes)
            report=json.loads((payload/"volume.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"],"volume_verified")
            self.assertEqual(report["volume"]["sha256"],hashlib.sha256(source_bytes).hexdigest())


class ArtifactCryptoTests(unittest.TestCase):
    def test_multi_package_bundle_decrypts_and_extracts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            private_key = root / "private.pem"
            public_key = root / "public.pem"
            subprocess.run(
                [
                    "openssl", "genpkey", "-algorithm", "RSA",
                    "-pkeyopt", "rsa_keygen_bits:2048",
                    "-out", str(private_key),
                ],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["openssl", "pkey", "-in", str(private_key), "-pubout", "-out", str(public_key)],
                check=True,
                capture_output=True,
            )

            payload = root / "payload"
            package_ids = ["package-a", "package-b"]
            for package_id in package_ids:
                package_root = payload / "packages" / package_id
                archive_dir = package_root / "archive"
                archive_dir.mkdir(parents=True)
                archive_name = f"{package_id}.zip"
                archive_path = archive_dir / archive_name
                member_path = f"Artist ({package_id})/{package_id}_p0.jpg"
                with zipfile.ZipFile(archive_path, "w") as archive:
                    archive.writestr(member_path, f"image bytes for {package_id}".encode())
                report = {
                    "package_id": package_id,
                    "asset_type": "image_zip",
                    "archive_name": archive_name,
                    "archive_size": archive_path.stat().st_size,
                    "archive_sha256": __import__("hashlib").sha256(archive_path.read_bytes()).hexdigest(),
                    "volume_count": 1,
                    "works": [{
                        "work_id": 100,
                        "page_count": 1,
                        "pages": [{
                            "page": 0,
                            "filename": f"{package_id}_p0.jpg",
                            "path": member_path,
                        }],
                    }],
                }
                (package_root / "package.json").write_text(
                    json.dumps(report), encoding="utf-8"
                )

            (payload / "export-summary.json").write_text(
                json.dumps({"selected_package_ids": package_ids}),
                encoding="utf-8",
            )
            artifact_dir = root / "artifact"
            args = type(
                "Args",
                (),
                {
                    "payload_dir": str(payload),
                    "public_key": str(public_key),
                    "artifact_dir": str(artifact_dir),
                    "work_dir": str(root / "work"),
                },
            )()
            command_encrypt(args)

            output = root / "recovered"
            decrypt_and_extract(artifact_dir, private_key, output, root)
            for package_id in package_ids:
                image_path = (
                    output / "payload" / "packages" / package_id / "images"
                    / f"Artist ({package_id})" / f"{package_id}_p0.jpg"
                )
                self.assertEqual(
                    image_path.read_bytes(),
                    f"image bytes for {package_id}".encode(),
                )
            summary = json.loads(
                (output / "payload" / "export-summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(summary["selected_package_ids"], package_ids)
            self.assertEqual(summary["total_recovered_images"], 2)


if __name__ == "__main__":
    unittest.main()
