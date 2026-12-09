#!/usr/bin/env python3
"""Read-only audit of persisted Coordinator and Worker session progress."""
from __future__ import annotations
import argparse
import json
import sqlite3
import time
from pathlib import Path
from coordination_v2 import DB


def _latest_event(db, round_id, session):
    row = db.execute("SELECT action,entity,at,detail FROM events WHERE round_id=? AND actor=? ORDER BY seq DESC LIMIT 1", (round_id, session)).fetchone()
    return dict(row) if row else None


STALE_AFTER_SECONDS = 30 * 60


def audit_worker(db, round_id, session, now=None, stale_after_seconds=STALE_AFTER_SECONDS):
    now = time.time() if now is None else now
    row = db.execute("""SELECT s.*,t.author_id,t.status task_status,t.stage task_stage,t.owner,t.epoch task_epoch,t.lease,
        json_array_length(t.scope,'$.pages') total_pages,
        (SELECT count(*) FROM outputs o WHERE o.task_id=t.id) saved_pages
        FROM worker_batch_slots s LEFT JOIN tasks t ON t.id=s.task_id
        WHERE s.round_id=? AND s.session=? ORDER BY s.slot DESC LIMIT 1""", (round_id, session)).fetchone()
    last = _latest_event(db, round_id, session)
    inactive_seconds = None if last is None else max(0, int(now - last["at"]))
    stale = inactive_seconds is not None and inactive_seconds >= stale_after_seconds
    if row is None:
        return {"role":"worker","session":session,"classification":"not_started",
                "inactive_seconds":inactive_seconds,"last_event":last}
    r = dict(row)
    if r["stop_reason"]:
        classification = "normal_terminal" if r["stop_reason"] == "no_claimable_task" else "explicit_batch_stop"
    elif r["task_id"] is None:
        classification = "incomplete_slot"
    elif r["task_status"] == "submitted" and r["archive_handled"]:
        classification = "archived_no_next_slot"
    elif db.execute("""SELECT 1 FROM events WHERE round_id=? AND actor=? AND entity=?
        AND action='release' AND json_extract(detail,'$.epoch')=? AND json_extract(detail,'$.continue_session')=1 LIMIT 1""",
        (round_id,session,r["task_id"],r["epoch"])).fetchone():
        classification = "released_no_next_slot"
    elif r["owner"] != session or r["task_epoch"] != r["epoch"]:
        classification = "fenced" if r["owner"] is not None else "released_no_next_slot"
    elif r["task_status"] == "submitted":
        classification = "submitted_no_archive"
    elif r["task_status"] == "claimed":
        if (r["lease"] or 0) <= now:
            classification = "claimed_no_resume"
        else:
            classification = "stale_claimed_no_resume" if stale else "active_task"
    elif r["task_status"] == "running" and r["task_stage"] == "visual_refinement" and not r["saved_pages"]:
        verified = db.execute("SELECT 1 FROM events WHERE round_id=? AND actor=? AND entity=? AND action='worker_resource_verified' AND (json_extract(detail,'$.epoch')=? OR json_extract(detail,'$.epoch') IS NULL) LIMIT 1", (round_id,session,r["task_id"],r["epoch"])).fetchone()
        viewed = db.execute("SELECT 1 FROM events WHERE round_id=? AND actor=? AND entity=? AND action='worker_cache_view' AND (json_extract(detail,'$.epoch')=? OR json_extract(detail,'$.epoch') IS NULL) LIMIT 1", (round_id,session,r["task_id"],r["epoch"])).fetchone()
        if verified and not viewed:
            classification = "stale_resource_verified_no_view" if stale else "resource_verified_no_view"
        elif (r["lease"] or 0) <= now:
            classification = "expired_mid_task"
        else:
            classification = "stale_mid_task" if stale else "active_task"
    elif r["task_status"] in ("claimed", "running") and (r["lease"] or 0) <= now:
        classification = "expired_mid_task"
    elif r["task_status"] in ("claimed", "running"):
        classification = "stale_mid_task" if stale else "active_task"
    else:
        classification = "needs_review"
    active_lease=(r["task_status"] in ("claimed","running") and r["owner"]==session
                  and r["task_epoch"]==r["epoch"] and (r["lease"] or 0)>now)
    return {"role":"worker","session":session,"slot":r["slot"],"task_id":r["task_id"],"author_id":r["author_id"],
            "task_status":r["task_status"],"stage":r["task_stage"],"saved_pages":r["saved_pages"],"total_pages":r["total_pages"],
            "archive_handled":bool(r["archive_handled"]),"stop_reason":r["stop_reason"],
            "classification":classification,"inactive_seconds":inactive_seconds,"has_active_lease":active_lease,
            "stale_after_seconds":stale_after_seconds,"last_event":last}

def audit_coordinator(db, round_id, session, now=None):
    now = time.time() if now is None else now
    ops = list(db.execute("SELECT op_id,result,rowid FROM coordinator_plans WHERE round_id=? AND session=? ORDER BY rowid", (round_id,session)))
    reservations = list(db.execute("SELECT op_id,result,rowid FROM reservations WHERE round_id=? AND session=? ORDER BY rowid", (round_id,session)))
    authors = list(db.execute("SELECT author_id,status,lease,reason FROM authors WHERE round_id=? AND owner=? AND status='preparing'", (round_id,session)))
    reqs = list(db.execute("SELECT request_id,commit_sha FROM coordinator_requests WHERE round_id=? AND session=?", (round_id,session)))
    latest = _latest_event(db,round_id,session)
    pending = [dict(a) for a in authors if a["lease"] > now]
    expired = [dict(a) for a in authors if a["lease"] <= now]
    unpublished = []
    for op in ops:
        result = json.loads(op["result"])
        for author in result.get("authors", []):
            current = db.execute("SELECT status FROM authors WHERE round_id=? AND author_id=?",(round_id,author["author_id"])).fetchone()
            if current is None or current["status"] not in ("ready", "complete", "archived"):
                unpublished.append(op["op_id"])
                break
    terminal = db.execute("SELECT detail,at FROM events WHERE round_id=? AND actor=? AND action='session_terminal' ORDER BY seq DESC LIMIT 1",(round_id,session)).fetchone()
    if terminal:
        classification = "normal_terminal" if json.loads(terminal["detail"]).get("reason") == "no_claimable_author" else "explicit_batch_stop"
    elif pending:
        classification = "active_preparing"
    elif expired:
        classification = "expired_preparing"
    elif latest and latest["action"] == "session_window_waiting":
        classification = "waiting_resources"
    elif latest and latest["action"] == "coordinator_deferred":
        classification = "deferred_no_next_window"
    elif unpublished:
        classification = "prepared_no_dispatch"
    elif ops and latest and latest["action"] in ("publish","dispatch","coordinator_deferred") and now - latest["at"] < 6 * 3600:
        classification = "published_no_next_window"
    elif not ops:
        classification = "not_started"
    else:
        classification = "historical_or_needs_review"
    return {"role":"coordinator","session":session,"classification":classification,"windows":len(reservations),
            "plans":len(ops),"active_preparing":len(pending),"expired_preparing":len(expired),
            "uncommitted_requests":sum(not r["commit_sha"] for r in reqs),"unpublished_ops":sorted(set(unpublished)),
            "terminal_receipt":dict(terminal) if terminal else None,"latest_event":latest,
            "inactive_seconds":None if latest is None else max(0,int(now-latest["at"]))}


def audit_all(db, round_id, now=None, stale_after_seconds=STALE_AFTER_SECONDS):
    sessions = set(r[0] for r in db.execute("SELECT DISTINCT session FROM worker_batch_slots WHERE round_id=?",(round_id,)))
    sessions.update(r[0] for r in db.execute("SELECT DISTINCT session FROM reservations WHERE round_id=?",(round_id,)))
    sessions.update(r[0] for r in db.execute("SELECT DISTINCT session FROM coordinator_plans WHERE round_id=?",(round_id,)))
    results=[]
    for session in sorted(sessions):
        worker = db.execute("SELECT 1 FROM worker_batch_slots WHERE round_id=? AND session=? LIMIT 1",(round_id,session)).fetchone()
        results.append(audit_worker(db,round_id,session,now,stale_after_seconds) if worker else audit_coordinator(db,round_id,session,now))
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,default=DB)
    p.add_argument('--round',required=True)
    p.add_argument('--session')
    p.add_argument('--stale-after-seconds',type=int,default=STALE_AFTER_SECONDS,
                   help='classify active Worker leases with no audit activity beyond this age as stale (default: 1800)')
    a=p.parse_args()
    if a.stale_after_seconds < 0:
        p.error('--stale-after-seconds must be non-negative')
    uri='file:'+str(a.db.resolve())+'?mode=ro'
    with sqlite3.connect(uri,uri=True) as db:
        db.row_factory=sqlite3.Row
        if a.session:
            worker=db.execute("SELECT 1 FROM worker_batch_slots WHERE round_id=? AND session=? LIMIT 1",(a.round,a.session)).fetchone()
            result=audit_worker(db,a.round,a.session,stale_after_seconds=a.stale_after_seconds) if worker else audit_coordinator(db,a.round,a.session)
            print(json.dumps(result,ensure_ascii=False,sort_keys=True))
        else:
            for result in audit_all(db,a.round,stale_after_seconds=a.stale_after_seconds): print(json.dumps(result,ensure_ascii=False,sort_keys=True))

if __name__ == '__main__':
    main()
