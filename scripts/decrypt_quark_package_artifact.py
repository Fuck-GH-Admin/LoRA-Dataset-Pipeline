#!/usr/bin/env python3
"""Verify, decrypt, merge, and safely extract Quark package-export Artifacts."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

try:
    from .quark_package_export import verify_and_extract_image_zip
except ImportError:
    from quark_package_export import verify_and_extract_image_zip


class DecryptError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _run_checked(command: list[str]) -> None:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[-1200:]
        raise DecryptError(f"OpenSSL command failed: {detail}")


def _safe_parts(name: str) -> tuple[str, ...]:
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or (len(normalized) > 1 and normalized[1] == ":"):
        raise DecryptError(f"Unsafe absolute archive path: {name!r}")
    trimmed = normalized[:-1] if normalized.endswith("/") else normalized
    parts = tuple(trimmed.split("/"))
    if not trimmed or any(part in {"", ".", ".."} for part in parts):
        raise DecryptError(f"Unsafe archive path: {name!r}")
    return parts


def safe_extract_tar(archive_path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    with tarfile.open(archive_path, "r:") as archive:
        for member in archive.getmembers():
            target = destination.joinpath(*_safe_parts(member.name))
            if not target.resolve().is_relative_to(root):
                raise DecryptError(f"Tar member escapes output directory: {member.name!r}")
            if member.issym() or member.islnk() or member.isdev() or member.isfifo():
                raise DecryptError(f"Tar contains an unsupported special member: {member.name!r}")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if not member.isfile():
                raise DecryptError(f"Tar contains an unsupported member: {member.name!r}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise DecryptError(f"Tar extraction would overwrite: {member.name!r}")
            source = archive.extractfile(member)
            if source is None:
                raise DecryptError(f"Could not read tar member: {member.name!r}")
            with source, target.open("wb") as output:
                shutil.copyfileobj(source, output, length=8 * 1024 * 1024)


def _discover_artifact_dirs(root: Path) -> list[Path]:
    required = ("key.enc", "iv.bin", "hmac.txt", "encryption.json")

    def is_artifact_dir(path: Path) -> bool:
        return all((path / name).is_file() for name in required)

    if is_artifact_dir(root):
        return [root]
    candidates = sorted({
        path.parent
        for path in root.rglob("key.enc")
        if is_artifact_dir(path.parent)
    })
    if not candidates:
        raise DecryptError("No complete encrypted package Artifacts found in the supplied directory.")
    return candidates


def _decrypt_one_artifact(
    artifact_dir: Path,
    private_key: Path,
    extracted_dir: Path,
) -> None:
    parts = []
    for path in artifact_dir.iterdir():
        if path.is_file() and path.name.startswith("bundle.part-"):
            suffix = path.name.removeprefix("bundle.part-")
            if not suffix.isdigit():
                raise DecryptError(f"Unexpected bundle part filename: {path.name}")
            parts.append((int(suffix), path))
    parts.sort(key=lambda item: item[0])
    if not parts:
        raise DecryptError(f"No encrypted bundle parts found in {artifact_dir}.")
    if [number for number, _ in parts] != list(range(len(parts))):
        raise DecryptError(f"Encrypted bundle parts are missing or out of sequence in {artifact_dir}.")

    key_enc = artifact_dir / "key.enc"
    iv_path = artifact_dir / "iv.bin"
    hmac_path = artifact_dir / "hmac.txt"
    info_path = artifact_dir / "encryption.json"
    encryption_info = json.loads(info_path.read_text(encoding="utf-8"))
    declared_parts = encryption_info.get("parts") or []
    if len(declared_parts) != len(parts):
        raise DecryptError("Artifact part count differs from encryption metadata.")
    for declared, (number, path) in zip(declared_parts, parts):
        if declared.get("file") != path.name:
            raise DecryptError("Artifact part order differs from encryption metadata.")
        if path.stat().st_size != int(declared.get("size", -1)):
            raise DecryptError(f"Artifact part size mismatch: {path.name}")
        if sha256_file(path) != declared.get("sha256"):
            raise DecryptError(f"Artifact part SHA-256 mismatch: {path.name}")

    with tempfile.TemporaryDirectory(prefix="quark-export-decrypt-", dir=extracted_dir.parent) as temp:
        temp_dir = Path(temp)
        ciphertext = temp_dir / "bundle.tar.enc"
        key_path = temp_dir / "key.bin"
        tar_path = temp_dir / "bundle.tar"
        with ciphertext.open("wb") as output:
            for _, part in parts:
                with part.open("rb") as source:
                    shutil.copyfileobj(source, output, length=8 * 1024 * 1024)

        expected_cipher_sha = encryption_info.get("ciphertext_sha256")
        if expected_cipher_sha and sha256_file(ciphertext) != expected_cipher_sha:
            raise DecryptError("Encrypted bundle SHA-256 differs from encryption metadata.")

        _run_checked([
            "openssl", "pkeyutl", "-decrypt",
            "-inkey", str(private_key), "-in", str(key_enc), "-out", str(key_path),
            "-pkeyopt", "rsa_padding_mode:oaep", "-pkeyopt", "rsa_oaep_md:sha256",
        ])
        key = key_path.read_bytes()
        iv = iv_path.read_bytes()
        if len(key) != 64 or len(iv) != 16:
            raise DecryptError("Decrypted key or IV has an invalid length.")

        mac = hmac.new(key[32:], iv, hashlib.sha256)
        with ciphertext.open("rb") as source:
            for block in iter(lambda: source.read(8 * 1024 * 1024), b""):
                mac.update(block)
        expected_hmac = hmac_path.read_text(encoding="ascii").strip().lower()
        if not hmac.compare_digest(mac.hexdigest(), expected_hmac):
            raise DecryptError("HMAC verification failed; refusing to decrypt the bundle.")

        _run_checked([
            "openssl", "enc", "-d", "-aes-256-cbc",
            "-K", key[:32].hex(), "-iv", iv.hex(),
            "-in", str(ciphertext), "-out", str(tar_path),
        ])
        safe_extract_tar(tar_path, extracted_dir)


def _recover_package_images(payload_dir: Path) -> list[dict[str, object]]:
    packages_dir = payload_dir / "packages"
    if not packages_dir.is_dir():
        raise DecryptError("Decrypted Artifact does not contain payload/packages.")
    reports: list[dict[str, object]] = []
    for package_dir in sorted(path for path in packages_dir.iterdir() if path.is_dir()):
        report_path = package_dir / "package.json"
        if not report_path.is_file():
            raise DecryptError(f"Package report is missing: {package_dir.name}")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("asset_type") == "image_zip":
            archive_path = package_dir / "archive" / str(report.get("archive_name", ""))
            package_context = {
                "package_id": report.get("package_id", package_dir.name),
                "works": report.get("works") or [],
            }
            extracted = verify_and_extract_image_zip(
                archive_path, package_context, package_dir / "images"
            )
            report["local_image_extraction"] = "complete"
            report["recovered_file_count"] = len(extracted)
            report["recovered_image_count"] = sum(1 for item in extracted if item["is_image"])
            report["recovered_files"] = extracted
        else:
            report["local_image_extraction"] = "not_applicable"
            report["recovered_file_count"] = 0
            report["recovered_image_count"] = 0
            report["recovered_files"] = []
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        reports.append(report)
    return reports


def decrypt_and_extract(
    artifact_dir: Path,
    private_key: Path,
    output_dir: Path,
    work_dir: Path | None = None,
) -> Path:
    artifact_dir = artifact_dir.resolve()
    private_key = private_key.resolve()
    output_dir = output_dir.resolve()
    if not artifact_dir.is_dir() or not private_key.is_file():
        raise DecryptError("Artifact directory or RSA private key is missing.")
    if output_dir.exists() and any(output_dir.iterdir()):
        raise DecryptError("Output directory must be empty; refusing to overwrite existing files.")
    output_dir.mkdir(parents=True, exist_ok=True)

    artifact_dirs = _discover_artifact_dirs(artifact_dir)
    work_parent = work_dir.resolve() if work_dir else output_dir.parent
    work_parent.mkdir(parents=True, exist_ok=True)
    package_root = output_dir / "payload" / "packages"
    package_root.mkdir(parents=True, exist_ok=True)

    for index, one_artifact in enumerate(artifact_dirs, start=1):
        with tempfile.TemporaryDirectory(prefix=f"quark-export-{index}-", dir=work_parent) as temp:
            extracted_dir = Path(temp) / "extracted"
            _decrypt_one_artifact(one_artifact, private_key, extracted_dir)
            source_packages = extracted_dir / "payload" / "packages"
            if not source_packages.is_dir():
                raise DecryptError(f"Artifact {one_artifact.name} has no payload/packages directory.")
            for package_dir in sorted(path for path in source_packages.iterdir() if path.is_dir()):
                destination = package_root / package_dir.name
                if destination.exists():
                    raise DecryptError(f"Duplicate package_id across Artifacts: {package_dir.name}")
                shutil.move(str(package_dir), str(destination))

    reports = _recover_package_images(output_dir / "payload")
    summary = {
        "status": "complete",
        "source_artifact_count": len(artifact_dirs),
        "selected_package_count": len(reports),
        "selected_package_ids": [str(item["package_id"]) for item in reports],
        "total_archive_bytes": sum(int(item.get("archive_size", 0)) for item in reports),
        "total_volume_count": sum(int(item.get("volume_count", 0)) for item in reports),
        "total_recovered_images": sum(int(item.get("recovered_image_count", 0)) for item in reports),
        "packages": reports,
    }
    (output_dir / "payload" / "export-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Decrypted {len(reports)} package(s); recovered "
        f"{summary['total_recovered_images']} image(s) to {output_dir}"
    )
    return output_dir


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-dir", required=True, help="Directory created by gh run download; may contain multiple per-package Artifacts.")
    parser.add_argument("--private-key", required=True, help="Local RSA private key; never commit this file.")
    parser.add_argument("--output-dir", required=True, help="New or empty destination directory.")
    args = parser.parse_args()
    try:
        decrypt_and_extract(Path(args.artifact_dir), Path(args.private_key), Path(args.output_dir))
        return 0
    except (DecryptError, OSError, subprocess.SubprocessError, tarfile.TarError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
