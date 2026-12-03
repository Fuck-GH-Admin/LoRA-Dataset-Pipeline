#!/usr/bin/env python3
"""Resolve a manifest-driven manual export or an immutable, active FIFO request."""
import json
import os
import re
import subprocess
from pathlib import Path
from quark_package_export import load_manifest, select_packages, ExportError

REQUEST = re.compile(r"tasks/retrieval-requests/[a-z0-9][a-z0-9-]{2,150}\.json")
def plan(event_name, ref, event, root):
    if ref != "refs/heads/main":
        return []
    if event_name not in ("workflow_dispatch", "push"):
        return []
    if event_name == "push":
        paths = [p for p in (event.get("head_commit") or {}).get("added", []) if REQUEST.fullmatch(p)]
        if not paths:
            return []
        if len(paths) != 1:
            raise ExportError("Add exactly one immutable retrieval request per commit")
    queue = json.loads((root / "tasks/registry/retrieval-queue.json").read_text())
    if event_name == "workflow_dispatch":
        if queue["active"] or queue["waiting"]:
            raise ExportError("Manual diagnostic cannot bypass occupied FIFO")
        raw = (event.get("inputs") or {}).get("package_ids", "")
    else:
        req = json.loads((root / paths[0]).read_text())
        if req.get("mode") == "coordinator_smoke":
            if queue["active"] or queue["waiting"]:
                raise ExportError("Coordinator smoke requires empty FIFO")
            raw = req["package_id"]
        else:
            matches = [r for r in queue["active"] if all(req.get(k) == r[k] for k in
                ("request_id", "task_id", "worker_session_id", "package_id", "ticket"))]
            if len(matches) != 1:
                raise ExportError("Request does not match active FIFO permit")
            r = matches[0]
            claim = json.loads((root / "tasks/claims" / (r["task_id"] + ".json")).read_text())
            if claim["worker_session_id"] != r["worker_session_id"] or claim["status"] not in ("retrieving", "waiting_retrieval"):
                raise ExportError("Claim does not own active retrieval")
            if r["package_id"] not in claim["scope"]["package_ids"]:
                raise ExportError("Package outside claim scope")
            if Path(paths[0]).stem != r["request_id"]:
                raise ExportError("Request path must match request_id")
            raw = r["package_id"]
    records = select_packages(load_manifest(root / "metadata/package-manifest.jsonl"), raw)
    if len(records) > 256:
        raise ExportError("GitHub matrix limit: split selection into successive runs (no image-count cap)")
    for record in records:
        if record["archive_size"] > 450_000_000:
            raise ExportError("Oversized future asset requires separate volume-part transfer implementation")
    return [r["package_id"] for r in records]

if __name__ == "__main__":
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    if os.environ["GITHUB_EVENT_NAME"] == "push" and os.environ["GITHUB_REF"] == "refs/heads/main":
        # Push webhook payloads may omit file lists; inspect the exact checked-out commit.
        files = subprocess.check_output(["git", "diff", "--name-only", "--diff-filter=A", "HEAD^", "HEAD", "--", "tasks/retrieval-requests/"], text=True).splitlines()
        event["head_commit"] = {"added": files}
    ids = plan(os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_REF"], event, Path.cwd())
    print(f"Selected {len(ids)} package(s): {ids}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        out.write("packages=" + json.dumps(ids, separators=(",", ":")) + "\n")
