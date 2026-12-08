#!/usr/bin/env python3
"""Read-only timing audit for a specific Worker session. No task/lease mutation."""
from __future__ import annotations

import argparse
import collections
import contextlib
import json
import re
import sqlite3
from pathlib import Path

from coordination_v2 import DB, identity, require
from cache_transfer import TUNNEL_STATE

WORKER_ACTIONS = {"claim", "worker_resource_verified", "worker_cache_view", "heartbeat",
                  "checkpoint", "submit", "archive", "release", "continuous_session_started",
                  "worker_operation_started", "worker_operation_finished"}
CLI = re.compile(r"(?:^|/|\s)(worker_v2_cli|worker_cache_chat)\.py\s+([a-z][a-z-]*)\b")


def ro(path):
    db = sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    return db


def ms(x):
    return round(x, 3)


def event_audit(db, rid, session):
    rows = list(db.execute("""SELECT seq,at,action,entity,detail FROM events
        WHERE round_id=? AND actor=? ORDER BY seq""",(rid,session)))
    rows = [r for r in rows if r["action"] in WORKER_ACTIONS]
    ops = {}
    counts = collections.Counter()
    timing = collections.defaultdict(lambda: {"attempts":0,"errors":0,"elapsed_ms":0.0})
    step_timing = collections.defaultdict(lambda: {"calls":0,"errors":0,"elapsed_ms":0.0})
    for row in rows:
        name=row["action"]
        counts[name]+=1
        if name not in ("worker_operation_started","worker_operation_finished"):
            continue
        d=json.loads(row["detail"])
        op=d.get("operation_id")
        if not isinstance(op,str):
            continue
        x=ops.setdefault(op,{"operation_id":op,"operation":d.get("operation")})
        if name=="worker_operation_started":
            x.update(start_seq=row["seq"],started_at=row["at"],before=d.get("before"))
        else:
            x.update(finish_seq=row["seq"],finished_at=row["at"],status=d.get("status"),
                     elapsed_ms=d.get("elapsed_ms"),after=d.get("after"),
                     steps=d.get("steps",[]),error_type=d.get("error_type"))
            y=timing[d.get("operation","unknown")]
            y["attempts"]+=1
            y["errors"]+=d.get("status")!="ok"
            y["elapsed_ms"]+=d.get("elapsed_ms",0)
            for step in d.get("steps",[]):
                y=step_timing[step["step"]]
                y["calls"]+=1
                y["errors"]+=step.get("status")!="ok"
                y["elapsed_ms"]+=step.get("ms",0)
    for x in ops.values():
        if "finish_seq" not in x:
            x["status"]="started_no_finish_receipt"
    slots=[dict(r) for r in db.execute("""SELECT s.slot,s.task_id,s.epoch,s.archive_handled,s.stop_reason,
        t.status AS task_status,t.stage,t.owner,t.epoch AS current_epoch,t.lease,
        (SELECT count(*) FROM outputs o WHERE o.task_id=s.task_id) AS current_saved_pages
        FROM worker_batch_slots s LEFT JOIN tasks t ON t.id=s.task_id
        WHERE s.round_id=? AND s.session=? ORDER BY s.slot""",(rid,session))]
    for x in slots:
        x["current_owner_matches_slot"]=(x["task_id"] is not None and
            x["owner"]==session and x["epoch"]==x["current_epoch"])
    def tidy(items):
        return {k:{**v,"elapsed_ms":ms(v["elapsed_ms"])} for k,v in sorted(items.items())}
    return {"round_id":rid,"session":session,"events":dict(counts),
            "first_event_at":rows[0]["at"] if rows else None,
            "last_event_at":rows[-1]["at"] if rows else None,
            "event_span_seconds":ms(rows[-1]["at"]-rows[0]["at"]) if rows else None,
            "slots":slots,"operations":list(ops.values()),
            "operations_started_without_finish":sum(x["status"]=="started_no_finish_receipt" for x in ops.values()),
            "operation_totals":tidy(timing),"step_totals":tidy(step_timing)}


def tunnel_audit(db, rid, session, first, last):
    # Only classify actual Worker CLI commands containing the exact round/session.
    # Do not return command bodies, annotation input, or credentials.
    # Historical sessions without a matching command in retained plans are not guessed.
    if first is None:
        return {"status":"no_events","matched_jobs":0}
    # Include pre-claim preview and post-event result collection within a bounded window.
    start=first-600
    end=last+600
    records=[]
    groups=collections.defaultdict(lambda:{"jobs":0,"nonzero_exit":0,"runtime_seconds":0.0,"preview_to_start_seconds":0.0})
    for row in db.execute("""SELECT id,payload,created,started,finished,state,exit_code
        FROM plans WHERE created BETWEEN ? AND ? AND instr(payload,?)>0 ORDER BY created""",(start,end,session)):
        p=json.loads(row["payload"]); cmd=p.get("command","")
        # Match literal, explicit identity flags. Avoid classifying a diagnostic that merely mentions the session.
        if not isinstance(cmd,str):
            continue
        command_lines=cmd.splitlines()
        verbs=[]
        for line in command_lines:
            if not re.match(r"^\s*(?:(?:/[\w./-]+/)?python3(?:\.\d+)?\s+)",line):
                continue
            if not re.search(r"--round(?:=|\s+)[\"']?"+re.escape(rid)+r"[\"']?(?:\s|$)",line):
                continue
            if not re.search(r"--session(?:=|\s+)[\"']?"+re.escape(session)+r"[\"']?(?:\s|$)",line):
                continue
            verbs.extend(f"{kind}:{verb}" for kind,verb in CLI.findall(line))
        if not verbs:
            continue
        wait=None if row["started"] is None else max(0,row["started"]-row["created"])
        runtime=None if row["started"] is None or row["finished"] is None else max(0,row["finished"]-row["started"])
        kind="+".join(verbs)
        x=groups[kind];x["jobs"]+=1;x["nonzero_exit"]+=row["exit_code"] not in (None,0)
        x["runtime_seconds"]+=runtime or 0;x["preview_to_start_seconds"]+=wait or 0
        records.append({"job_id":row["id"],"kind":kind,"state":row["state"],"exit_code":row["exit_code"],
                        "created_at":row["created"],"started_at":row["started"],"finished_at":row["finished"],
                        "preview_to_start_seconds":None if wait is None else ms(wait),
                        "runtime_seconds":None if runtime is None else ms(runtime)})
    intervals=sorted((x["started_at"],x["finished_at"]) for x in records if
                     x["started_at"] is not None and x["finished_at"] is not None)
    merged=[]
    for s,f in intervals:
        if merged and s<=merged[-1][1]:merged[-1][1]=max(f,merged[-1][1])
        else:merged.append([s,f])
    return {"status":"available","matched_jobs":len(records),
            "runtime_union_seconds":ms(sum(f-s for s,f in merged)),
            "preview_to_start_sum_seconds":ms(sum(x["preview_to_start_seconds"] or 0 for x in records)),
            "groups":{k:{**v,"runtime_seconds":ms(v["runtime_seconds"]),
                          "preview_to_start_seconds":ms(v["preview_to_start_seconds"])} for k,v in groups.items()},
            "jobs":records,
            "limitations":"Explicitly attributable retained CLI plans only; no model-side timing, image-delivery timing, or hidden tool telemetry."}


def collect(db_path,rid,session,tunnel_path=None):
    identity(rid);identity(session)
    with contextlib.closing(ro(db_path)) as db:
        with db:
            db.execute("BEGIN")
            result=event_audit(db,rid,session)
    if tunnel_path is not None:
        try:
            with contextlib.closing(ro(tunnel_path)) as db:
                with db:
                    db.execute("BEGIN")
                    result["tunnel"]=tunnel_audit(db,rid,session,result["first_event_at"],result["last_event_at"])
        except (OSError,sqlite3.Error,ValueError) as exc:
            result["tunnel"]={"status":"unavailable","error_type":type(exc).__name__}
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,default=DB)
    p.add_argument("--round",required=True);p.add_argument("--session",required=True)
    p.add_argument("--tunnel-db",type=Path,default=TUNNEL_STATE/"state.sqlite3")
    p.add_argument("--no-tunnel",action="store_true")
    p.add_argument("--summary",action="store_true",help="omit per-operation and per-job rows")
    a=p.parse_args()
    x=collect(a.db,a.round,a.session,None if a.no_tunnel else a.tunnel_db)
    if a.summary:
        x.pop("operations")
        if "tunnel" in x:x["tunnel"].pop("jobs",None)
    print(json.dumps(x,ensure_ascii=False,sort_keys=True))

if __name__=="__main__":
    main()
