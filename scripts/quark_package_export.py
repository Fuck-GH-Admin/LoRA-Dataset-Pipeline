#!/usr/bin/env python3
"""Manifest-driven, package-scoped Quark export.

No image-count, file-count, folder-count, or per-file-size cap is imposed here.
The manifest selects the exact package; the workflow downloads only its volumes.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import random
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
PACKAGE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")
IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp",
    ".tif", ".tiff", ".avif"
}
ARTIFACT_PART_BYTES = 400 * 1024 * 1024


class ExportError(RuntimeError):
    pass


def parse_package_ids(raw: str) -> list[str]:
    values = [value for value in re.split(r"[\s,;]+", raw.strip()) if value]
    if not values:
        raise ExportError("Provide at least one package_id.")
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if not PACKAGE_ID_RE.fullmatch(value):
            raise ExportError(f"Invalid package_id syntax: {value!r}")
        if value not in seen:
            result.append(value)
            seen.add(value)
    return result


def _safe_relative_directory(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ExportError("Manifest package has no quark_directory.")
    normalized = value.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise ExportError(f"Unsafe absolute Quark path: {value!r}")
    parts = normalized.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ExportError(f"Unsafe Quark path component in {value!r}")
    return "/".join(parts)


def _safe_basename(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or value in {".", ".."}:
        raise ExportError(f"Manifest field {field} must be a non-empty filename.")
    if "/" in value or "\\" in value or "\x00" in value:
        raise ExportError(f"Manifest field {field} must not contain a path: {value!r}")
    return value


def validate_package_record(source: dict[str, Any]) -> dict[str, Any]:
    record = dict(source)
    package_id = record.get("package_id")
    if not isinstance(package_id, str) or not PACKAGE_ID_RE.fullmatch(package_id):
        raise ExportError("Manifest row has an invalid package_id.")

    asset_type = record.get("asset_type") or "image_zip"
    if asset_type not in {"image_zip", "ugoira_archive"}:
        raise ExportError(f"Unsupported asset_type for {package_id}: {asset_type!r}")
    record["asset_type"] = asset_type
    record["quark_directory"] = _safe_relative_directory(record.get("quark_directory"))
    record["archive_name"] = _safe_basename(record.get("archive_name"), "archive_name")

    expected_size = record.get("archive_size")
    if expected_size is None:
        expected_size = record.get("original_size")
    try:
        expected_size = int(expected_size)
    except (TypeError, ValueError):
        raise ExportError(f"Package {package_id} has no valid archive_size.")
    if expected_size <= 0:
        raise ExportError(f"Package {package_id} archive_size must be positive.")

    expected_sha = record.get("archive_sha256") or record.get("original_sha256")
    if not isinstance(expected_sha, str) or not SHA256_RE.fullmatch(expected_sha):
        raise ExportError(f"Package {package_id} has no valid archive SHA-256.")

    raw_volumes = record.get("volumes")
    if not isinstance(raw_volumes, list) or not raw_volumes:
        raise ExportError(f"Package {package_id} has no volume records.")

    volumes: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    seen_numbers: set[int] = set()
    for volume in raw_volumes:
        if not isinstance(volume, dict):
            raise ExportError(f"Package {package_id} contains a malformed volume record.")
        name = _safe_basename(volume.get("file"), "volumes[].file")
        try:
            number = int(volume.get("number"))
            size = int(volume.get("size"))
        except (TypeError, ValueError):
            raise ExportError(f"Package {package_id} has an invalid volume number or size.")
        digest = volume.get("sha256")
        if number < 1 or size <= 0 or not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
            raise ExportError(f"Package {package_id} has invalid metadata for volume {name}.")
        if number in seen_numbers or name in seen_names:
            raise ExportError(f"Package {package_id} has duplicate volume numbers or filenames.")
        seen_numbers.add(number)
        seen_names.add(name)
        volumes.append({"number": number, "file": name, "size": size, "sha256": digest.lower()})

    volumes.sort(key=lambda item: item["number"])
    expected_numbers = list(range(1, len(volumes) + 1))
    if [volume["number"] for volume in volumes] != expected_numbers:
        raise ExportError(f"Package {package_id} volume numbers must be contiguous from 1.")
    if sum(volume["size"] for volume in volumes) != expected_size:
        raise ExportError(f"Package {package_id} volume sizes do not sum to archive_size.")

    record["archive_size"] = expected_size
    record["archive_sha256"] = expected_sha.lower()
    record["volumes"] = volumes
    return record


def load_manifest(path: Path) -> dict[str, dict[str, Any]]:
    packages: dict[str, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ExportError(f"Invalid JSON in manifest line {line_number}: {exc}") from exc
            if not isinstance(raw, dict):
                raise ExportError(f"Manifest line {line_number} is not a JSON object.")
            package = validate_package_record(raw)
            package_id = package["package_id"]
            if package_id in packages:
                raise ExportError(f"Duplicate package_id in manifest: {package_id}")
            packages[package_id] = package
    if not packages:
        raise ExportError("Package manifest is empty.")
    return packages


def select_packages(manifest: dict[str, dict[str, Any]], raw_ids: str) -> list[dict[str, Any]]:
    requested = parse_package_ids(raw_ids)
    missing = [package_id for package_id in requested if package_id not in manifest]
    if missing:
        raise ExportError("Unknown package_id value(s): " + ", ".join(missing))
    return [manifest[package_id] for package_id in requested]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_file(path: Path, expected_size: int, expected_sha256: str, description: str) -> None:
    if not path.is_file():
        raise ExportError(f"{description} is missing.")
    actual_size = path.stat().st_size
    if actual_size != expected_size:
        raise ExportError(f"{description} size mismatch: expected {expected_size}, got {actual_size}.")
    actual_sha = sha256_file(path)
    if actual_sha.lower() != expected_sha256.lower():
        raise ExportError(f"{description} SHA-256 mismatch.")


def _cli_result(rows: list[dict[str, Any]], action: str) -> dict[str, Any] | None:
    return next(
        (row for row in reversed(rows)
         if row.get("action") == action and row.get("type") == "result"),
        None,
    )




QUARK_MAX_ATTEMPTS = 6
QUARK_RETRYABLE_CODES = {1007, 408, 409, 425, 429, 500, 502, 503, 504, 520, 521, 522, 524}
QUARK_PERMANENT_ERROR = re.compile(
    r"unauthori[sz]ed|invalid token|token expired|permission denied|access denied|forbidden|"
    r"file not found|no such file|not found|invalid fid|invalid parameter|"
    r"无权限|授权失效|令牌失效|token过期|文件不存在|目录不存在",
    re.IGNORECASE,
)
QUARK_TRANSIENT_ERROR = re.compile(
    r"1007|53000|429|\\b(?:http|status code|status)\\s*[:=]?\\s*5\\d\\d\\b|"
    r"etimedout|econnreset|econnrefused|eai_again|enotfound|ehostunreach|epipe|"
    r"socket hang up|connection reset|connection refused|network error|network unavailable|"
    r"fetch failed|timed out|timeout|temporary|temporarily|try again|server busy|"
    r"internal server|too many requests|rate limit|"
    r"服务器内部异常|网络异常|网络错误|请求超时|连接重置|连接失败|频率限制|服务繁忙|系统繁忙",
    re.IGNORECASE,
)


def _quark_code(result: dict[str, Any] | None) -> int | None:
    if not result:
        return None
    try:
        return int(result.get("code"))
    except (TypeError, ValueError):
        return None


def _quark_diagnostic(result: dict[str, Any] | None, process: subprocess.CompletedProcess[str]) -> str:
    parts = []
    if result:
        for key in ("msg", "message", "error", "detail"):
            value = result.get(key)
            if isinstance(value, str):
                parts.append(value)
    if process.stderr:
        parts.append(process.stderr)
    if process.stdout:
        parts.append(process.stdout[-2000:])
    return " ".join(parts).lower()


def _quark_retryable(result: dict[str, Any] | None, process: subprocess.CompletedProcess[str]) -> bool:
    code = _quark_code(result)
    diagnostic = _quark_diagnostic(result, process)
    if QUARK_PERMANENT_ERROR.search(diagnostic):
        return False
    if code in QUARK_RETRYABLE_CODES:
        return True
    if code is not None and 400 <= code < 500:
        return False
    if code is not None and code >= 500:
        return True
    if QUARK_TRANSIENT_ERROR.search(diagnostic):
        return True
    # Quark sometimes returns an opaque non-zero code without a useful message.
    return process.returncode != 0 or code not in (None, 0)


def _quark_retry_after(result: dict[str, Any] | None) -> float:
    if not result:
        return 0.0
    candidates = [result, result.get("data") if isinstance(result.get("data"), dict) else {}]
    for candidate in candidates:
        for key in ("retry_after", "retryAfter", "retry_after_seconds"):
            try:
                value = float(candidate.get(key))
                if value > 0:
                    return min(value, 120.0)
            except (TypeError, ValueError):
                pass
    return 0.0


def _quark_retry_delay(attempt: int, result: dict[str, Any] | None = None) -> float:
    # Exponential backoff with jitter; honor a server-provided Retry-After hint when present.
    base = min(60.0, 2.0 ** max(0, attempt - 1))
    jittered = base + random.uniform(0.0, min(5.0, base * 0.25))
    return min(120.0, max(jittered, _quark_retry_after(result)))


def run_cli(cli: Path, args: list[str], env: dict[str, str], timeout: int = 1800) -> tuple[subprocess.CompletedProcess[str], list[dict[str, Any]]]:
    command = ["node", str(cli), *args]
    try:
        process = subprocess.run(
            command,
            cwd=str(cli.parent.parent),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        process = subprocess.CompletedProcess(
            command, 124, stdout, (stderr + "\nQuark CLI subprocess timed out").strip()
        )
    rows: list[dict[str, Any]] = []
    for line in (process.stdout or "").splitlines():
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            rows.append(value)
    return process, rows


class QuarkBrowser:
    def __init__(self, cli: Path, work_dir: Path, env: dict[str, str]):
        self.cli = cli.resolve()
        self.work_dir = work_dir.resolve()
        self.env = env
        self.counter = 0

    def browse(self, fid: str) -> list[dict[str, Any]]:
        self.counter += 1
        base_dir = self.work_dir / "browse" / f"dir-{self.counter:06d}"
        base_dir.mkdir(parents=True, exist_ok=True)
        result = None
        process = subprocess.CompletedProcess([], 1, "", "browse did not complete")
        for attempt in range(1, QUARK_MAX_ATTEMPTS + 1):
            task_dir = base_dir / f"attempt-{attempt}"
            task_dir.mkdir(parents=True, exist_ok=True)
            process, rows = run_cli(
                self.cli,
                ["browse", "--parent-fid", str(fid), "--all", "--task-dir", str(task_dir)],
                self.env,
                timeout=900,
            )
            result = _cli_result(rows, "browse")
            if process.returncode == 0 and _quark_code(result) == 0:
                break
            code = _quark_code(result)
            diagnostic = _quark_diagnostic(result, process)
            kind = "quark_" + str(code) if code is not None else (
                "network_or_timeout" if QUARK_TRANSIENT_ERROR.search(diagnostic) else "unknown"
            )
            print(
                f"Quark browse failure: directory_step={self.counter}, attempt={attempt}, "
                f"exit={process.returncode}, code={code}, diagnostic={kind}",
                flush=True,
            )
            if attempt >= QUARK_MAX_ATTEMPTS or not _quark_retryable(result, process):
                raise ExportError(
                    f"Quark browse failed after {attempt} attempt(s) "
                    f"(exit={process.returncode}, code={code})."
                )
            shutil.rmtree(task_dir, ignore_errors=True)
            delay = _quark_retry_delay(attempt, result)
            print(f"Retrying Quark browse after {delay:.1f}s.", flush=True)
            time.sleep(delay)

        file_path = ((result or {}).get("data") or {}).get("file_path")
        if not file_path:
            raise ExportError("Quark browse did not return its inventory file.")
        inventory_path = Path(str(file_path)).resolve()
        if not inventory_path.is_file() or not inventory_path.is_relative_to(self.work_dir):
            raise ExportError("Quark browse inventory is missing or outside its temporary directory.")

        items: list[dict[str, Any]] = []
        with inventory_path.open("r", encoding="utf-8") as stream:
            for line in stream:
                if line.strip():
                    item = json.loads(line)
                    if isinstance(item, dict):
                        items.append(item)
        return items

    @staticmethod
    def item_name(item: dict[str, Any]) -> str:
        return str(item.get("filename") or item.get("file_name") or "")

    @staticmethod
    def is_folder(item: dict[str, Any]) -> bool:
        return str(item.get("file_type", "")) == "0" or item.get("category") == 0

    def resolve_directory(self, relative_path: str) -> str:
        current_fid = "0"
        for component in relative_path.split("/"):
            children = self.browse(current_fid)
            matches = [item for item in children if self.item_name(item) == component]
            if len(matches) != 1:
                raise ExportError(
                    f"Quark path lookup for {component!r} expected one match, found {len(matches)}."
                )
            match = matches[0]
            if not self.is_folder(match):
                raise ExportError(f"Quark path component {component!r} is not a directory.")
            fid = str(match.get("fid") or "")
            if not fid:
                raise ExportError(f"Quark directory {component!r} has no FID.")
            current_fid = fid
        return current_fid


def download_volume(
    browser: QuarkBrowser,
    target_fid: str,
    volume: dict[str, Any],
    target_dir: Path,
    env: dict[str, str],
) -> Path:
    children: list[dict[str, Any]] = []
    matches: list[dict[str, Any]] = []
    for listing_attempt in range(1, QUARK_MAX_ATTEMPTS + 1):
        children = browser.browse(target_fid)
        matches = [item for item in children if browser.item_name(item) == volume["file"]]
        if len(matches) == 1:
            break
        if len(matches) > 1:
            raise ExportError(
                f"Quark volume {volume['file']!r} expected one exact match, found {len(matches)}."
            )
        if listing_attempt < QUARK_MAX_ATTEMPTS:
            delay = _quark_retry_delay(listing_attempt)
            print(f"Quark listing did not yet show the requested volume; retrying in {delay:.1f}s.", flush=True)
            time.sleep(delay)
    if len(matches) != 1:
        raise ExportError(
            f"Quark volume {volume['file']!r} was not found after 6 directory listings."
        )

    item = matches[0]
    if browser.is_folder(item):
        raise ExportError(f"Quark volume {volume['file']!r} resolved to a directory.")
    fid = str(item.get("fid") or "")
    if not fid:
        raise ExportError(f"Quark volume {volume['file']!r} has no FID.")

    listed_size = item.get("size")
    if listed_size not in (None, ""):
        try:
            if int(listed_size) != volume["size"]:
                raise ExportError(f"Quark listing size differs for {volume['file']!r}.")
        except (TypeError, ValueError):
            raise ExportError(f"Quark listing returned an invalid size for {volume['file']!r}.")

    target_dir.mkdir(parents=True, exist_ok=True)
    last_error = "download did not complete"
    for attempt in range(1, QUARK_MAX_ATTEMPTS + 1):
        attempt_dir = target_dir / f"attempt-{attempt}"
        if attempt_dir.exists():
            shutil.rmtree(attempt_dir)
        attempt_dir.mkdir(parents=True)
        process, rows = run_cli(
            browser.cli,
            ["download", "--fid", fid, "--output-dir", str(attempt_dir)],
            env,
            timeout=3600,
        )
        result = _cli_result(rows, "download")
        found = [path for path in attempt_dir.rglob("*") if path.is_file()]
        exact = [path for path in found if path.name == volume["file"]]
        retryable = True
        if process.returncode == 0 and _quark_code(result) == 0:
            if len(exact) == 1:
                source = exact[0]
            elif len(found) == 1:
                source = found[0]
            else:
                source = None
                last_error = "download output did not contain one unambiguous file"
            if source is not None:
                destination = target_dir / volume["file"]
                if destination.exists():
                    destination.unlink()
                shutil.move(str(source), str(destination))
                try:
                    verify_file(destination, volume["size"], volume["sha256"], volume["file"])
                    shutil.rmtree(attempt_dir, ignore_errors=True)
                    return destination
                except ExportError as exc:
                    last_error = "download size or SHA-256 verification failed"
                    destination.unlink(missing_ok=True)
        else:
            code = _quark_code(result)
            last_error = f"Quark download failed (exit={process.returncode}, code={code})"
            retryable = _quark_retryable(result, process)

        shutil.rmtree(attempt_dir, ignore_errors=True)
        if attempt >= QUARK_MAX_ATTEMPTS or not retryable:
            break
        delay = _quark_retry_delay(attempt, result)
        print(
            f"Quark download retry: file={volume['file']}, attempt={attempt + 1}/"
            f"{QUARK_MAX_ATTEMPTS}, delay={delay:.1f}s",
            flush=True,
        )
        time.sleep(delay)

    raise ExportError(
        f"Could not download verified volume {volume['file']!r} "
        f"after {attempt} attempt(s): {last_error}"
    )


def _safe_zip_parts(name: str) -> tuple[str, ...]:
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise ExportError(f"Unsafe absolute ZIP member path: {name!r}")
    trimmed = normalized[:-1] if normalized.endswith("/") else normalized
    parts = tuple(trimmed.split("/"))
    if not trimmed or any(part in {"", ".", ".."} for part in parts):
        raise ExportError(f"Unsafe ZIP member path: {name!r}")
    return parts


def _expected_page_paths(package: dict[str, Any]) -> list[str]:
    expected: list[str] = []
    for work in package.get("works") or []:
        for page in work.get("pages") or []:
            value = page.get("path") or page.get("filename")
            if not value:
                continue
            expected.append("/".join(_safe_zip_parts(str(value))))
    if len(expected) != len(set(expected)):
        raise ExportError(f"Package {package['package_id']} has duplicate expected page paths.")
    return expected


def verify_image_zip_archive(archive_path: Path, package: dict[str, Any]) -> dict[str, int]:
    if not zipfile.is_zipfile(archive_path):
        raise ExportError(f"Package archive {archive_path.name} is not a valid ZIP file.")
    with zipfile.ZipFile(archive_path, "r") as archive:
        bad_member = archive.testzip()
        if bad_member:
            raise ExportError(f"ZIP CRC test failed at member {bad_member!r}.")
        members: dict[str, zipfile.ZipInfo] = {}
        for info in archive.infolist():
            if info.is_dir():
                _safe_zip_parts(info.filename)
                continue
            name = "/".join(_safe_zip_parts(info.filename))
            if name in members:
                raise ExportError(f"ZIP contains duplicate member path {name!r}.")
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ExportError(f"ZIP contains a symbolic link: {name!r}.")
            members[name] = info
        expected = _expected_page_paths(package)
        if not expected:
            raise ExportError(f"Image package {package['package_id']} has no manifest page list.")
        for page_path in expected:
            if page_path in members:
                continue
            basename = PurePosixPath(page_path).name
            fallback = [name for name in members if PurePosixPath(name).name == basename]
            if len(fallback) != 1:
                raise ExportError(
                    f"Manifest page {page_path!r} was not found uniquely in the package ZIP."
                )
        return {
            "archive_member_count": len(members),
            "archive_image_member_count": sum(
                1 for name in members if PurePosixPath(name).suffix.lower() in IMAGE_EXTENSIONS
            ),
            "expected_page_count": len(expected),
        }


def verify_and_extract_image_zip(
    archive_path: Path,
    package: dict[str, Any],
    destination: Path,
) -> list[dict[str, Any]]:
    if not zipfile.is_zipfile(archive_path):
        raise ExportError(f"Package archive {archive_path.name} is not a valid ZIP file.")

    destination.mkdir(parents=True, exist_ok=True)
    extracted: list[dict[str, Any]] = []
    with zipfile.ZipFile(archive_path, "r") as archive:
        bad_member = archive.testzip()
        if bad_member:
            raise ExportError(f"ZIP CRC test failed at member {bad_member!r}.")

        members: dict[str, zipfile.ZipInfo] = {}
        for info in archive.infolist():
            if info.is_dir():
                _safe_zip_parts(info.filename)
                continue
            parts = _safe_zip_parts(info.filename)
            name = "/".join(parts)
            if name in members:
                raise ExportError(f"ZIP contains duplicate member path {name!r}.")
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ExportError(f"ZIP contains a symbolic link: {name!r}.")
            members[name] = info

        expected = _expected_page_paths(package)
        if not expected:
            raise ExportError(f"Image package {package['package_id']} has no manifest page list.")
        selected_names: list[str] = []
        for page_path in expected:
            if page_path in members:
                selected_names.append(page_path)
                continue
            basename = PurePosixPath(page_path).name
            fallback = [name for name in members if PurePosixPath(name).name == basename]
            if len(fallback) != 1:
                raise ExportError(
                    f"Manifest page {page_path!r} was not found uniquely in the package ZIP."
                )
            selected_names.append(fallback[0])

        root = destination.resolve()
        for name in selected_names:
            info = members[name]
            parts = _safe_zip_parts(name)
            target = destination.joinpath(*parts)
            if not target.resolve().is_relative_to(root):
                raise ExportError(f"ZIP member escapes extraction directory: {name!r}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise ExportError(f"ZIP extraction would overwrite an existing file: {name!r}.")
            digest = hashlib.sha256()
            with archive.open(info, "r") as source, target.open("wb") as output:
                for block in iter(lambda: source.read(8 * 1024 * 1024), b""):
                    output.write(block)
                    digest.update(block)
            extracted.append({
                "path": name,
                "size": target.stat().st_size,
                "sha256": digest.hexdigest(),
                "is_image": target.suffix.lower() in IMAGE_EXTENSIONS,
            })
    return extracted


def export_package(
    package: dict[str, Any],
    browser: QuarkBrowser,
    output_root: Path,
    work_dir: Path,
    env: dict[str, str],
) -> dict[str, Any]:
    package_id = package["package_id"]
    package_root = output_root / "packages" / package_id
    archive_dir = package_root / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)

    target_fid = browser.resolve_directory(package["quark_directory"])
    volume_dir = work_dir / "volumes" / package_id
    volume_paths: list[Path] = []
    for volume in package["volumes"]:
        volume_paths.append(download_volume(browser, target_fid, volume, volume_dir, env))

    archive_path = archive_dir / package["archive_name"]
    with archive_path.open("wb") as output:
        for volume_path in volume_paths:
            with volume_path.open("rb") as source:
                shutil.copyfileobj(source, output, length=8 * 1024 * 1024)

    verify_file(
        archive_path,
        package["archive_size"],
        package["archive_sha256"],
        f"reconstructed archive for {package_id}",
    )
    if not zipfile.is_zipfile(archive_path):
        raise ExportError(f"Reconstructed archive for {package_id} is not a valid ZIP.")

    archive_stats = {
        "archive_member_count": 0,
        "archive_image_member_count": 0,
        "expected_page_count": 0,
    }
    if package["asset_type"] == "image_zip":
        archive_stats = verify_image_zip_archive(archive_path, package)
    else:
        with zipfile.ZipFile(archive_path, "r") as archive:
            bad_member = archive.testzip()
            if bad_member:
                raise ExportError(f"Archive CRC test failed for {package_id} at {bad_member!r}.")

    package_report = {
        "package_id": package_id,
        "asset_type": package["asset_type"],
        "author_id": package.get("author_id"),
        "author_name": package.get("author_name"),
        "quark_directory": package["quark_directory"],
        "archive_name": package["archive_name"],
        "archive_size": package["archive_size"],
        "archive_sha256": package["archive_sha256"],
        "volume_count": len(package["volumes"]),
        "verified_volumes": [
            {
                "number": volume["number"],
                "file": volume["file"],
                "size": volume["size"],
                "sha256": volume["sha256"],
            }
            for volume in package["volumes"]
        ],
        "works": package.get("works", []),
        "work_id": package.get("work_id"),
        **archive_stats,
        "local_image_extraction": "pending" if package["asset_type"] == "image_zip" else "not_applicable",
        "status": "verified",
    }
    (package_root / "package.json").write_text(
        json.dumps(package_report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return package_report



def export_single_volume(
    package: dict[str, Any],
    volume_number: int,
    browser: QuarkBrowser,
    output_root: Path,
    work_dir: Path,
    env: dict[str, str],
) -> dict[str, Any]:
    """Download exactly one <=45 MB manifest volume for a standalone Artifact."""
    matches = [item for item in package["volumes"] if item["number"] == volume_number]
    if len(matches) != 1:
        raise ExportError(
            f"Package {package['package_id']} has no unique volume number {volume_number}."
        )
    volume = matches[0]
    if volume["size"] > 45_000_000:
        raise ExportError(
            f"Volume {volume['file']} exceeds the 45,000,000-byte transfer limit."
        )

    target_fid = browser.resolve_directory(package["quark_directory"])
    volume_dir = work_dir / "volumes" / package["package_id"]
    downloaded = download_volume(browser, target_fid, volume, volume_dir, env)

    package_root = output_root / "packages" / package["package_id"]
    volume_root = package_root / "volumes"
    volume_root.mkdir(parents=True, exist_ok=True)
    destination = volume_root / volume["file"]
    if destination.exists():
        destination.unlink()
    shutil.copy2(downloaded, destination)
    verify_file(destination, volume["size"], volume["sha256"], volume["file"])

    report = {
        "package_id": package["package_id"],
        "asset_type": package["asset_type"],
        "archive_name": package["archive_name"],
        "archive_size": package["archive_size"],
        "archive_sha256": package["archive_sha256"],
        "volume_count": len(package["volumes"]),
        "volume": {
            "number": volume["number"],
            "file": volume["file"],
            "size": volume["size"],
            "sha256": volume["sha256"],
        },
        "status": "volume_verified",
    }
    (package_root / "volume.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def command_export_volume(args: argparse.Namespace) -> None:
    manifest = load_manifest(Path(args.manifest))
    selected = select_packages(manifest, args.package_id)
    if len(selected) != 1:
        raise ExportError("Volume export requires exactly one package_id.")
    package = selected[0]
    cli = Path(args.cli).resolve()
    if not cli.is_file():
        raise ExportError(f"Vendored Quark CLI not found: {cli}")
    work_dir = Path(args.work_dir).resolve()
    output_root = Path(args.output_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    if output_root.exists():
        shutil.rmtree(output_root)
    output_root.mkdir(parents=True)

    env = os.environ.copy()
    env["DSH_HOME"] = str(Path(env.get("DSH_HOME", work_dir / ".dsh")).resolve())
    env["NO_PROXY"] = "*"
    env["no_proxy"] = "*"
    env["DSH_SESSION_ID"] = env.get("DSH_SESSION_ID", "quark-pixiv-package-export")
    env["QK_E2E_ACTIVE"] = "1"
    env["QK_E2E_WPK"] = "0"
    Path(env["DSH_HOME"]).mkdir(parents=True, exist_ok=True)

    browser = QuarkBrowser(cli, work_dir, env)
    report = export_single_volume(
        package, int(args.volume_number), browser, output_root, work_dir, env
    )
    payload_size = sum(
        path.stat().st_size for path in output_root.rglob("*") if path.is_file()
    )
    if payload_size > 45_100_000:
        raise ExportError(
            f"Single-volume Artifact payload exceeds safe 45.1 MB budget: {payload_size}"
        )
    print("QUARK_VOLUME_EXPORT " + json.dumps(report, ensure_ascii=False))


def command_plan(args: argparse.Namespace) -> None:
    manifest = load_manifest(Path(args.manifest))
    selected = select_packages(manifest, args.package_ids)
    plan = {
        "selected_package_count": len(selected),
        "packages": [
            {
                "package_id": package["package_id"],
                "asset_type": package["asset_type"],
                "author_id": package.get("author_id"),
                "author_name": package.get("author_name"),
                "archive_name": package["archive_name"],
                "archive_size": package["archive_size"],
                "volume_count": len(package["volumes"]),
                "work_count": len(package.get("works") or []),
                "work_id": package.get("work_id"),
            }
            for package in selected
        ],
    }
    rendered = json.dumps(plan, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


def command_export(args: argparse.Namespace) -> None:
    manifest = load_manifest(Path(args.manifest))
    selected = select_packages(manifest, args.package_ids)
    cli = Path(args.cli).resolve()
    if not cli.is_file():
        raise ExportError(f"Vendored Quark CLI not found: {cli}")
    work_dir = Path(args.work_dir).resolve()
    output_root = Path(args.output_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    if output_root.exists():
        shutil.rmtree(output_root)
    output_root.mkdir(parents=True)

    env = os.environ.copy()
    env["DSH_HOME"] = str(Path(env.get("DSH_HOME", work_dir / ".dsh")).resolve())
    env["NO_PROXY"] = "*"
    env["no_proxy"] = "*"
    env["DSH_SESSION_ID"] = env.get("DSH_SESSION_ID", "quark-pixiv-package-export")
    env["QK_E2E_ACTIVE"] = "1"
    env["QK_E2E_WPK"] = "0"
    Path(env["DSH_HOME"]).mkdir(parents=True, exist_ok=True)

    browser = QuarkBrowser(cli, work_dir, env)
    reports = []
    for index, package in enumerate(selected, start=1):
        print(f"Exporting package {index}/{len(selected)}: {package['package_id']}")
        reports.append(export_package(package, browser, output_root, work_dir, env))

    summary = {
        "status": "complete",
        "selected_package_count": len(reports),
        "selected_package_ids": [item["package_id"] for item in reports],
        "total_archive_bytes": sum(item["archive_size"] for item in reports),
        "total_volume_count": sum(item["volume_count"] for item in reports),
        "total_archive_image_members": sum(item["archive_image_member_count"] for item in reports),
        "total_expected_pages": sum(item["expected_page_count"] for item in reports),
        "packages": reports,
    }
    (output_root / "export-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print("QUARK_PACKAGE_EXPORT_SUMMARY " + json.dumps({
        key: value for key, value in summary.items() if key != "packages"
    }, ensure_ascii=False))


def _run_checked(command: list[str]) -> None:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[-1200:]
        raise ExportError(f"Command failed ({command[0]}): {detail}")


def command_encrypt(args: argparse.Namespace) -> None:
    payload_dir = Path(args.payload_dir).resolve()
    public_key = Path(args.public_key).resolve()
    artifact_dir = Path(args.artifact_dir).resolve()
    work_dir = Path(args.work_dir).resolve()
    if not payload_dir.is_dir() or not public_key.is_file():
        raise ExportError("Payload directory or public key is missing.")
    if artifact_dir.exists():
        shutil.rmtree(artifact_dir)
    artifact_dir.mkdir(parents=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    tar_path = work_dir / "package-export.tar"
    key_path = work_dir / "key.bin"
    iv_path = work_dir / "iv.bin"
    encrypted_path = work_dir / "bundle.tar.enc"
    wrapped_key_path = artifact_dir / "key.enc"

    try:
        with tarfile.open(tar_path, "w") as archive:
            archive.add(payload_dir, arcname="payload")

        _run_checked(["openssl", "rand", "-out", str(key_path), "64"])
        _run_checked(["openssl", "rand", "-out", str(iv_path), "16"])
        key = key_path.read_bytes()
        iv = iv_path.read_bytes()
        if len(key) != 64 or len(iv) != 16:
            raise ExportError("OpenSSL generated an invalid encryption key or IV.")

        _run_checked([
            "openssl", "pkeyutl", "-encrypt",
            "-pubin", "-inkey", str(public_key),
            "-in", str(key_path), "-out", str(wrapped_key_path),
            "-pkeyopt", "rsa_padding_mode:oaep",
            "-pkeyopt", "rsa_oaep_md:sha256",
        ])
        key_hex = key[:32].hex()
        iv_hex = iv.hex()
        _run_checked([
            "openssl", "enc", "-aes-256-cbc", "-K", key_hex, "-iv", iv_hex,
            "-in", str(tar_path), "-out", str(encrypted_path),
        ])

        ciphertext_sha = sha256_file(encrypted_path)
        mac = hmac.new(key[32:], iv, hashlib.sha256)
        with encrypted_path.open("rb") as source:
            for block in iter(lambda: source.read(8 * 1024 * 1024), b""):
                mac.update(block)
        digest = mac.hexdigest()
        (artifact_dir / "iv.bin").write_bytes(iv)
        (artifact_dir / "hmac.txt").write_text(digest + "\n", encoding="ascii")
        (artifact_dir / "export-summary.json").write_bytes(
            (payload_dir / "export-summary.json").read_bytes()
        )

        parts = []
        with encrypted_path.open("rb") as source:
            part_number = 0
            while True:
                name = f"bundle.part-{part_number:04d}"
                part_path = artifact_dir / name
                digest = hashlib.sha256()
                written = 0
                with part_path.open("wb") as part_output:
                    while written < ARTIFACT_PART_BYTES:
                        block = source.read(min(8 * 1024 * 1024, ARTIFACT_PART_BYTES - written))
                        if not block:
                            break
                        part_output.write(block)
                        digest.update(block)
                        written += len(block)
                if written == 0:
                    part_path.unlink(missing_ok=True)
                    break
                parts.append({"file": name, "size": written, "sha256": digest.hexdigest()})
                part_number += 1

        encryption_info = {
            "cipher": "AES-256-CBC",
            "key_wrap": "RSA-OAEP-SHA256",
            "integrity": "HMAC-SHA256",
            "ciphertext_sha256": ciphertext_sha,
            "part_size_bytes": ARTIFACT_PART_BYTES,
            "parts": parts,
        }
        (artifact_dir / "encryption.json").write_text(
            json.dumps(encryption_info, indent=2) + "\n",
            encoding="utf-8",
        )
        print(json.dumps({
            "status": "encrypted",
            "part_count": len(parts),
            "ciphertext_bytes": encrypted_path.stat().st_size,
        }))
    finally:
        for path in (tar_path, key_path, iv_path, encrypted_path):
            try:
                path.unlink()
            except FileNotFoundError:
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    plan = subparsers.add_parser("plan", help="Validate and list selected package IDs.")
    plan.add_argument("--manifest", required=True)
    plan.add_argument("--package-ids", required=True)
    plan.add_argument("--output")
    plan.set_defaults(func=command_plan)

    export = subparsers.add_parser("export", help="Download and verify selected packages.")
    export.add_argument("--manifest", required=True)
    export.add_argument("--package-ids", required=True)
    export.add_argument("--cli", required=True)
    export.add_argument("--work-dir", required=True)
    export.add_argument("--output-dir", required=True)
    export.set_defaults(func=command_export)

    export_volume = subparsers.add_parser(
        "export-volume", help="Download exactly one manifest volume as a small standalone Artifact."
    )
    export_volume.add_argument("--manifest", required=True)
    export_volume.add_argument("--package-id", required=True)
    export_volume.add_argument("--volume-number", required=True, type=int)
    export_volume.add_argument("--cli", required=True)
    export_volume.add_argument("--work-dir", required=True)
    export_volume.add_argument("--output-dir", required=True)
    export_volume.set_defaults(func=command_export_volume)

    encrypt = subparsers.add_parser("encrypt", help="Encrypt a verified package export payload.")
    encrypt.add_argument("--payload-dir", required=True)
    encrypt.add_argument("--public-key", required=True)
    encrypt.add_argument("--artifact-dir", required=True)
    encrypt.add_argument("--work-dir", required=True)
    encrypt.set_defaults(func=command_encrypt)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
        return 0
    except (ExportError, OSError, subprocess.SubprocessError, zipfile.BadZipFile, tarfile.TarError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
