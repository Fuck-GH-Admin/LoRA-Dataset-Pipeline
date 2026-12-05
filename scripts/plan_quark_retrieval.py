#!/usr/bin/env python3
"""Resolve GitHub-native Coordinator Package export requests without a FIFO."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from quark_package_export import load_manifest, select_packages, ExportError

REQUEST = re.compile(r"tasks/retrieval-requests/[a-z0-9][a-z0-9-]{2,150}\.json")


def plan_request(event_name, ref, event, root):
    empty = {"packages": [], "volume_parts": []}
    if ref != "refs/heads/main":
        return empty
    if event_name not in ("workflow_dispatch", "push"):
        return empty

    request = None
    delivery_mode = "package_artifact"
    if event_name == "workflow_dispatch":
        raw = (event.get("inputs") or {}).get("package_ids", "")
    else:
        paths = [
            path for path in (event.get("head_commit") or {}).get("added", [])
            if REQUEST.fullmatch(path)
        ]
        if not paths:
            return empty
        if len(paths) != 1:
            raise ExportError("Add exactly one immutable retrieval request per commit")
        request_path = paths[0]
        request = json.loads((root / request_path).read_text(encoding="utf-8"))
        if request.get("mode") != "coordinator_prefetch":
            raise ExportError("Unsupported legacy retrieval mode; use coordinator_prefetch")
        if Path(request_path).stem != request.get("request_id"):
            raise ExportError("Prefetch request path must match request_id")
        if not isinstance(request.get("coordinator_session_id"), str) or not request["coordinator_session_id"].strip():
            raise ExportError("Coordinator prefetch requires coordinator_session_id")
        if not isinstance(request.get("round_id"), str) or not request["round_id"].strip():
            raise ExportError("Coordinator prefetch requires round_id")
        manifest_path = root / "metadata/package-manifest.jsonl"
        actual_manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        if request.get("manifest_sha256") != actual_manifest_sha:
            raise ExportError("Coordinator prefetch Manifest SHA-256 mismatch")
        package_ids = request.get("package_ids")
        if not isinstance(package_ids, list) or not package_ids or any(not isinstance(x, str) or not x for x in package_ids):
            raise ExportError("Coordinator prefetch requires a non-empty package_ids array")
        if len(package_ids) != len(set(package_ids)):
            raise ExportError("Coordinator prefetch package_ids must be unique")
        delivery_mode = request.get("delivery_mode", "package_artifact")
        if delivery_mode not in ("package_artifact", "volume_artifacts"):
            raise ExportError("Unsupported Coordinator prefetch delivery_mode")
        raw = " ".join(package_ids)

    records = select_packages(
        load_manifest(root / "metadata/package-manifest.jsonl"), raw
    )
    if len(records) > 256:
        raise ExportError("GitHub matrix limit: split selection into successive runs (no image-count cap)")
    for record in records:
        if record["archive_size"] > 450_000_000:
            raise ExportError("Oversized future asset requires a separate transfer implementation")

    if delivery_mode == "volume_artifacts":
        volume_parts = []
        for record in records:
            for volume in record["volumes"]:
                if volume["size"] > 45_000_000:
                    raise ExportError(
                        f"Manifest volume {volume['file']} exceeds 45,000,000-byte transfer limit"
                    )
                volume_parts.append({
                    "package_id": record["package_id"],
                    "volume_number": volume["number"],
                    "volume_file": volume["file"],
                    "volume_size": volume["size"],
                    "volume_sha256": volume["sha256"],
                })
        requested_volume_numbers = request.get("volume_numbers") if request else None
        if requested_volume_numbers is not None:
            if (
                not isinstance(requested_volume_numbers, list)
                or not requested_volume_numbers
                or any(type(number) is not int or number < 1 for number in requested_volume_numbers)
                or len(requested_volume_numbers) != len(set(requested_volume_numbers))
            ):
                raise ExportError("volume_numbers must be a non-empty unique array of positive integers")
            available_numbers = {item["volume_number"] for item in volume_parts}
            unknown_numbers = sorted(set(requested_volume_numbers) - available_numbers)
            if unknown_numbers:
                raise ExportError(f"Requested volume_numbers are not in selected packages: {unknown_numbers}")
            requested_set = set(requested_volume_numbers)
            volume_parts = [item for item in volume_parts if item["volume_number"] in requested_set]
        if not volume_parts:
            raise ExportError("Volume Artifact mode selected no manifest volumes")
        if len(volume_parts) > 256:
            raise ExportError("GitHub matrix limit: split volume selection into successive runs")
        return {"packages": [], "volume_parts": volume_parts}

    return {
        "packages": [record["package_id"] for record in records],
        "volume_parts": [],
    }


def plan(event_name, ref, event, root):
    return plan_request(event_name, ref, event, root)["packages"]


if __name__ == "__main__":
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    if os.environ["GITHUB_EVENT_NAME"] == "push" and os.environ["GITHUB_REF"] == "refs/heads/main":
        files = subprocess.check_output(
            ["git", "diff", "--name-only", "--diff-filter=A", "HEAD^", "HEAD", "--",
             "tasks/retrieval-requests/"],
            text=True,
        ).splitlines()
        event["head_commit"] = {"added": files}
    result = plan_request(
        os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_REF"], event, Path.cwd()
    )
    print(
        f"Selected {len(result['packages'])} full package(s) and "
        f"{len(result['volume_parts'])} individual volume(s)"
    )
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write("packages=" + json.dumps(result["packages"], separators=(",", ":")) + "\n")
        output.write("volume_parts=" + json.dumps(result["volume_parts"], separators=(",", ":")) + "\n")
