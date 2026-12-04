#!/usr/bin/env python3
"""Reassemble a manifest package from separately downloaded <=45 MB volume Artifacts."""
import argparse
import json
import shutil
import zipfile
from pathlib import Path

try:
    from .quark_package_export import (
        ExportError,
        load_manifest,
        verify_file,
        verify_image_zip_archive,
        verify_and_extract_image_zip,
    )
except ImportError:
    from quark_package_export import (
        ExportError, load_manifest, verify_file,
        verify_image_zip_archive, verify_and_extract_image_zip,
    )


def recover(artifacts, manifest, package_id, output, extract):
    packages = load_manifest(manifest)
    if package_id not in packages:
        raise ExportError(f"Package {package_id!r} is not in the Manifest.")
    package = packages[package_id]
    expected = {item["number"]: item for item in package["volumes"]}
    if not expected:
        raise ExportError(f"Package {package_id} has no Manifest volumes.")

    output.mkdir(parents=True, exist_ok=True)
    volume_dir = output / ".volume-parts"
    if volume_dir.exists():
        shutil.rmtree(volume_dir)
    volume_dir.mkdir(parents=True)
    recovered = {}

    for artifact_path in artifacts:
        with zipfile.ZipFile(artifact_path, "r") as artifact:
            bad = artifact.testzip()
            if bad:
                raise ExportError(f"Outer volume Artifact CRC failed at {bad!r}.")
            prefix = f"packages/{package_id}"
            report_path = prefix + "/volume.json"
            if report_path not in artifact.namelist():
                raise ExportError(f"{artifact_path.name} has no {report_path}.")
            report = json.loads(artifact.read(report_path))
            if report.get("package_id") != package_id:
                raise ExportError("Volume Artifact package_id mismatch.")
            if report.get("archive_name") != package["archive_name"]:
                raise ExportError("Volume Artifact archive_name mismatch.")
            if report.get("archive_size") != package["archive_size"]:
                raise ExportError("Volume Artifact archive_size mismatch.")
            if report.get("archive_sha256") != package["archive_sha256"]:
                raise ExportError("Volume Artifact archive SHA-256 mismatch.")
            volume = report.get("volume") or {}
            number = volume.get("number")
            if number not in expected:
                raise ExportError(f"Unexpected volume number {number!r}.")
            manifest_volume = expected[number]
            for key in ("file", "size", "sha256"):
                if volume.get(key) != manifest_volume[key]:
                    raise ExportError(f"Volume {number} {key} differs from Manifest.")
            if number in recovered:
                raise ExportError(f"Duplicate volume Artifact for number {number}.")
            member = f"{prefix}/volumes/{manifest_volume['file']}"
            if member not in artifact.namelist():
                raise ExportError(f"Artifact is missing volume bytes {member}.")
            destination = volume_dir / manifest_volume["file"]
            with artifact.open(member) as source, destination.open("xb") as target:
                shutil.copyfileobj(source, target, 8 * 1024 * 1024)
            verify_file(
                destination,
                manifest_volume["size"],
                manifest_volume["sha256"],
                manifest_volume["file"],
            )
            recovered[number] = destination

    missing = sorted(set(expected) - set(recovered))
    extra = sorted(set(recovered) - set(expected))
    if missing or extra:
        raise ExportError(f"Volume set mismatch; missing={missing}, extra={extra}.")

    archive_path = output / package["archive_name"]
    if archive_path.exists():
        raise ExportError("Output archive already exists.")
    with archive_path.open("xb") as target:
        for number in sorted(expected):
            with recovered[number].open("rb") as source:
                shutil.copyfileobj(source, target, 8 * 1024 * 1024)

    verify_file(
        archive_path,
        package["archive_size"],
        package["archive_sha256"],
        f"reassembled archive for {package_id}",
    )
    if not zipfile.is_zipfile(archive_path):
        raise ExportError("Reassembled package is not a valid ZIP.")
    with zipfile.ZipFile(archive_path, "r") as archive:
        bad = archive.testzip()
        if bad:
            raise ExportError(f"Inner ZIP CRC failed at {bad!r}.")

    if package["asset_type"] == "image_zip":
        counts = verify_image_zip_archive(archive_path, package)
        if counts["archive_image_member_count"] != counts["expected_page_count"]:
            raise ExportError("Image count differs from Manifest page count.")
        if extract:
            verify_and_extract_image_zip(archive_path, package, output / "images")
    else:
        counts = {"expected_page_count": 0}

    report = {
        "package_id": package_id,
        "status": "verified",
        "delivery_mode": "volume_artifacts",
        "archive_name": package["archive_name"],
        "archive_size": package["archive_size"],
        "archive_sha256": package["archive_sha256"],
        "volume_count": len(expected),
        "verified_volumes": [
            {
                "number": number,
                "file": expected[number]["file"],
                "size": expected[number]["size"],
                "sha256": expected[number]["sha256"],
            }
            for number in sorted(expected)
        ],
        **counts,
    }
    (output / "recovery.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    shutil.rmtree(volume_dir, ignore_errors=True)
    print(json.dumps(report, ensure_ascii=False))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--package-id", required=True)
    parser.add_argument("--artifact", required=True, action="append", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--extract", action="store_true")
    args = parser.parse_args()
    recover(args.artifact, args.manifest, args.package_id, args.output, args.extract)


if __name__ == "__main__":
    main()
