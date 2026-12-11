#!/usr/bin/env python3
"""Page-level Worker facade. No new data plane, schema or privileged operation.

The existing lease, cache, validation and archive primitives remain authoritative.
A native view is delivered by the existing image_output tool, not this JSON CLI.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

import cache_transfer as spool
import worker_cache_chat as chat
import worker_ops as ops
import worker_v2_cli as worker
from coordination_v2 import Core, DB, HEX, ProtocolError, identity, key, obj, require

VERSION = "1.0"
TICKET_KEYS = {"round_id", "session", "task_id", "epoch", "work_id", "page", "image_sha256"}


def validate_ticket(t, session):
    require(isinstance(t, dict) and set(t) == TICKET_KEYS, "invalid page ticket")
    for field in ("round_id", "session", "task_id"):
        identity(t[field])
    require(t["session"] == session, "ticket belongs to another session")
    require(type(t["epoch"]) is int and t["epoch"] > 0, "invalid epoch")
    key(t)
    require(isinstance(t["image_sha256"], str) and HEX.fullmatch(t["image_sha256"]),
            "invalid original hash")
    return t


def page_ticket(c, rid, session, current):
    """Return one pending page with its original metadata and complete dual-model row."""
    tid, epoch = current["id"], current["epoch"]
    args = c, rid, tid, session, epoch
    with c.snapshot():
        task = c.owned_task(rid, tid, session, epoch)
        require(worker.has_verification(*args), "independent resource verification required")
        remaining = c.detail(task)["remaining"]
        require(remaining, "no remaining page")
        work_id, page = remaining[0]
        data = worker.inputs(*args, work=work_id)
        matches = [row for row in data["raw"] if key(row) == (work_id, page)]
        require(len(matches) == 1, "missing or ambiguous raw page")
        raw = matches[0]
        original = c.db.execute("""SELECT sha256 FROM verified_pages
                              WHERE round_id=? AND work_id=? AND page=?""",
                              (rid, work_id, page)).fetchone()
        require(original is not None, "missing registered original")
        raw_sha = raw.get("image_meta", {}).get("sha256", raw.get("sha256"))
        require(raw_sha == original[0], "raw/original SHA mismatch")
        require(all(raw.get("predictions", {}).get(m, {}).get("status") == "ok"
                    for m in ("pixai_v1", "camie_v2")), "missing independent raw model row")
        ticket = {"round_id": rid, "session": session, "task_id": tid, "epoch": epoch,
                  "work_id": work_id, "page": page, "image_sha256": original[0]}
        validate_ticket(ticket, session)
        fixed = c.active(rid)
        return {"status": "page", "ticket": ticket, "author_id": task["author_id"],
                "metadata": data["metadata"][str(work_id)], "raw": raw,
                "vocabulary_version": fixed["vocab"], "remaining_pages": len(remaining),
                "view_command": (f"{spool.VIEW_PREFIX} --round {rid} --task {tid}"
                                 f" --session {session} --epoch {epoch}"
                                 f" --work {work_id} --page {page} --temporary-output")}


def outcome(op, fn):
    result = op.run(fn)
    if result["status"] != "ok":
        # Preserve the durable cursor, but do not dump the full task/plan or label body.
        return {"status": "error", "error": result.get("error", "operation failed"),
                "operation_id": result["operation_id"], "cursor": ops.audit_state(result["after"]),
                "continuation": result["continuation"], "warnings": result["audit_warnings"]}
    return {**result["result"], "operation_id": result["operation_id"],
            "warnings": result["audit_warnings"]}


def fetch(c, session):
    identity(session)
    rid = c.active_id()
    if rid is None:
        return {"status": "interrupted", "reason": "no_active_round"}
    # Do not silently carry a retired/stale identity into a different round.
    if (c.db.execute("SELECT 1 FROM worker_batch_slots WHERE session=? AND round_id<>? LIMIT 1",
                     (session, rid)).fetchone()
        and not c.db.execute("SELECT 1 FROM worker_batch_slots WHERE session=? AND round_id=? LIMIT 1",
                             (session, rid)).fetchone()):
        return {"status": "interrupted", "reason": "round_changed"}
    op = ops.Operation(c, rid, session, "page-fetch", {}, compact=True)
    def run(o):
        # At most one pending archive or all-saved legacy slot, followed by a new claim.
        # Never preclaim from report. resume-session is the sole continuation policy.
        for _ in range(3):
            r = ops.resume_session(o, "server-cache", include_inputs=False)
            status = r["status"]
            if status == "prepared":
                current = r["resume"]
                if current["remaining"]:
                    return o.step("page_ticket", lambda: page_ticket(c, rid, session, current))
                ops.finish_current(o, current["id"], current["epoch"], {"pages": []})
                continue
            if status in ("archived", "submitted_waiting_for_full_author"):
                continue
            if status in ("empty", "batch_complete") and r.get("claim", {}).get("reason") == "no_claimable_task":
                return {"status": "empty", "reason": "no_claimable_task", "round_id": rid}
            if status == "needs_client_verification":
                return {"status": "interrupted", "reason": "existing_assignment_requires_legacy_artifact_path",
                        "cursor": ops.audit_state(o.state())}
            return {"status": "interrupted", "reason": r.get("reason", status),
                    "cursor": ops.audit_state(o.state())}
        raise ProtocolError("continuation requires explicit recovery")
    return outcome(op, run)


def validate_jobs(jobs, *, mandatory):
    require(isinstance(jobs, list) and len(jobs) <= 128 and (jobs or not mandatory),
            "native view job list required")
    require(all(isinstance(j, str) and re.fullmatch(r"[a-f0-9]{32}", j) for j in jobs)
            and len(jobs) == len(set(jobs)), "invalid or duplicate view job ID")


def verify_view_jobs(c, t, jobs, *, full_required):
    """Verify successful, exact page-scoped native-render jobs before a new save.

    The model must also have actually received and inspected the native image.
    This server-side receipt alone never establishes visual observation.
    """
    validate_jobs(jobs, mandatory=full_required)
    if not jobs:
        return
    expected = (t["round_id"], t["task_id"], t["session"], t["epoch"], t["work_id"], t["page"])
    full = False
    with spool.tunnel_reader() as db:
        for job in jobs:
            row = db.execute("SELECT " + spool.JOB_FIELDS + " FROM plans WHERE id=?", (job,)).fetchone()
            match = chat.VIEW_COMMAND.fullmatch(spool.verified_command(job, row))
            require(match is not None, "not a native page-view job")
            rid, tid, session, epoch, work, page, crop = match.groups()
            require((rid, tid, session, int(epoch), int(work), int(page)) == expected,
                    "view job does not belong to this exact page/lease")
            require(row["state"] == "finished" and row["exit_code"] == 0 and row["stdout_dropped"] == 0,
                    "successful complete native image job required")
            coords = list(map(int, crop.split())) if crop else None
            receipts = c.db.execute("""SELECT detail FROM events WHERE round_id=? AND entity=? AND actor=?
                       AND action='worker_cache_view' AND json_extract(detail,'$.epoch')=?
                       AND json_extract(detail,'$.work_id')=? AND json_extract(detail,'$.page')=?""", expected)
            require(any((d := json.loads(rec[0])).get("crop") == coords
                        and d.get("image_sha256") == t["image_sha256"]
                        and d.get("view_bytes") == row["stdout_bytes"] for rec in receipts),
                    "missing matching native view receipt")
            full = full or crop is None
    require(full or not full_required, "full native page view required before any detail crops")


def clean_views(o, t, jobs):
    """Cleanup is best-effort only after a committed save or release."""
    warnings = []
    for job in jobs:
        try:
            # Scope-check even on a late identical replay; do not discard another page.
            verify_view_jobs(o.c, t, [job], full_required=False)
            o.step("ack_view", lambda: chat.ack_view(o.c, t["round_id"], t["task_id"],
                                                      t["session"], t["epoch"], job), ops.summary)
        except Exception as exc:
            warnings.append({"view_job": job, "error_type": type(exc).__name__})
    if warnings:
        o.warnings.extend(warnings)


def report(c, session, payload):
    identity(session)
    require(isinstance(payload, dict), "report must be an object")
    keys = set(payload)
    annotation = keys == {"ticket", "annotation", "view_jobs"}
    disposition = keys == {"ticket", "disposition", "reason", "view_jobs"}
    require(annotation or disposition, "use ticket + annotation + view_jobs, or ticket + disposition + reason + view_jobs")
    t = validate_ticket(payload["ticket"], session)
    jobs = payload["view_jobs"]
    validate_jobs(jobs, mandatory=annotation)
    rid, tid, epoch = t["round_id"], t["task_id"], t["epoch"]
    args = c, rid, tid, session, epoch
    page = [t["work_id"], t["page"]]
    op = ops.Operation(c, rid, session, "page-report", {"task": tid, "epoch": epoch}, compact=True)

    def run(o):
        if disposition:
            value = payload["disposition"]
            require(value in ("review_required", "resource_unavailable", "unavailable"), "unknown disposition")
            # Explicit holds never create training outputs. Use existing release rules.
            prior = c._recorded_release(rid, tid, session, epoch)
            if prior is None:
                current = worker.resume(*args, keys_only=True)
                require(page in current["remaining"], "disposition requires an outstanding page")
                original = c.db.execute("SELECT sha256 FROM verified_pages WHERE round_id=? AND work_id=? AND page=?", (rid, *page)).fetchone()
                require(original is not None and original[0] == t["image_sha256"], "disposition original hash mismatch")
                verify_view_jobs(c, t, jobs, full_required=False)
            receipt = o.step("release", lambda: c.release(rid, tid, session, epoch, payload["reason"],
                             value == "resource_unavailable", [page] if value == "review_required" else [],
                             continue_session=True), ops.summary)
            clean_views(o, t, jobs)
            return {**receipt, "next_action": "fetch"}

        a = payload["annotation"]
        require(isinstance(a, dict) and set(a) == {"refined", "normalized_tags", "search_tags_zh"},
                "annotation requires refined, normalized_tags, search_tags_zh")
        bundle = {"pages": [{**a, "work_id": page[0], "page": page[1], "image_sha256": t["image_sha256"]}]}
        current = worker.resume(*args, keys_only=True)
        replay = page in current["completed"]
        if replay:
            # Exact validation, including saved-body conflicts. Pruned view jobs do not
            # invalidate a committed page. Old epoch writes remain fenced by worker.resume.
            o.step("verify_saved_replay", lambda: worker.checkpoint(*args, bundle, False, validate_only=True))
        else:
            require(current["remaining"] and page == current["remaining"][0], "page is not the current pending page")
            ops.validate_current_slot(o, tid, epoch)
            verify_view_jobs(c, t, jobs, full_required=True)
        if current["status"] == "submitted":
            state = o.state()
            if state.get("task_id") == tid and not state.get("archive_handled"):
                result = ops.finish_current(o, tid, epoch, submitted=True)
                status = result["status"]
            else:
                status = "already_submitted"
            clean_views(o, t, jobs)
            return {"status": status, "saved": True, "replayed": True, "remaining_pages": 0, "next_action": "fetch"}
        if (not replay and len(current["remaining"]) == 1) or not current["remaining"]:
            result = ops.finish_current(o, tid, epoch, {"pages": []} if replay else bundle)
            clean_views(o, t, jobs)
            return {"status": result["status"], "saved": True, "remaining_pages": 0, "next_action": "fetch"}
        if not replay:
            ops.save(o, tid, epoch, bundle)
        clean_views(o, t, jobs)
        # Only the same already-owned task may be returned here; never acquire another lease.
        next_page = o.step("next_page", lambda: page_ticket(c, rid, session, worker.resume(*args, keys_only=True)))
        return {"status": "saved", "saved": True, "replayed": replay,
                "remaining_pages": next_page["remaining_pages"], "next_page": next_page}

    return outcome(op, run)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("fetch", "report"):
        q = sub.add_parser(name)
        q.add_argument("--session", required=True)
    a = p.parse_args()
    c = Core(DB)
    try:
        result = fetch(c, a.session) if a.cmd == "fetch" else report(c, a.session, json.load(sys.stdin))
        print(obj(result))
        if result["status"] == "error":
            sys.exit(1)
    finally:
        c.close()


if __name__ == "__main__":
    try:
        main()
    except (ProtocolError, ValueError, TypeError, KeyError, OSError) as exc:
        print(obj({"status": "error", "error": str(exc)[:1000]}))
        sys.exit(1)
