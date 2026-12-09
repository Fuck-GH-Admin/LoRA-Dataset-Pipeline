#!/usr/bin/env python3
"""V2 coordinator CLI: SQLite control plane; GitHub Actions image data plane.

Never downloads image bytes. Client-side actual recovery/decoding evidence must
be obtained with verify_v2_artifact.py, not inferred from an uploaded Artifact.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import fcntl
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlencode

from coordination_v2 import Core, DB, SOURCE, SOURCE_COMMIT, RAW_RUN, VOCAB, ROOT, LEASE, ProtocolError, obj, sha, identity, scope_keys, COORDINATOR_WINDOW_DEFAULT, COORDINATOR_WINDOW_MIN, COORDINATOR_WINDOW_MAX
from prepare_round_inputs import validate_visual_scope, rated

REPO = "Fuck-GH-Admin/LoRA-Dataset-Pipeline"
WORKFLOW = "quark-temp-export.yml"
MANIFEST_SHA = "1b0278c673440d25b2c760b9c4f89acf6f271f89706bd4b9a10fea934db5fef5"
ORDINARY_LIMIT = 90_000_000
EXTRA = """
CREATE TABLE IF NOT EXISTS coordinator_plans(
 round_id TEXT NOT NULL, session TEXT NOT NULL, op_id TEXT NOT NULL,
 result TEXT NOT NULL, PRIMARY KEY(round_id,session,op_id));
CREATE TABLE IF NOT EXISTS coordinator_requests(
 request_id TEXT PRIMARY KEY, round_id TEXT NOT NULL, session TEXT NOT NULL,
 op_id TEXT NOT NULL, body TEXT NOT NULL, commit_sha TEXT);
CREATE TABLE IF NOT EXISTS coordinator_package_requests(
 round_id TEXT NOT NULL, package_id TEXT NOT NULL, request_id TEXT NOT NULL REFERENCES coordinator_requests(request_id),
 PRIMARY KEY(round_id,package_id));
CREATE TABLE IF NOT EXISTS task_inputs(
 task_id TEXT PRIMARY KEY REFERENCES tasks(id), payload TEXT NOT NULL);
"""

def need(v, msg):
    if not v:
        raise ProtocolError(msg)

def jsonl(p):
    with p.open(encoding="utf-8") as f:
        return [json.loads(s) for s in f if s.strip()]

def now():
    return dt.datetime.now(dt.timezone.utc)

RETRYABLE_HTTP = (b"HTTP 429", b"HTTP 500", b"HTTP 502", b"HTTP 503", b"HTTP 504")


def gh(path, method="GET", body=None, missing=False, *, attempts=4, sleep=time.sleep):
    """Call GitHub. Retry only idempotent reads; never blindly replay writes."""
    args = ["gh", "api", "--method", method]
    if body is not None:
        args += ["--input", "-"]
    for attempt in range(attempts):
        try:
            p = subprocess.run(args + [f"repos/{REPO}/{path}"], input=obj(body).encode() if body is not None else None,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
        except subprocess.TimeoutExpired as exc:
            if method == "GET" and attempt + 1 < attempts:
                sleep(min(2 ** attempt, 8))
                continue
            raise ProtocolError("GitHub API " + method + " " + path.split("?")[0] + ": request timed out") from exc
        if p.returncode:
            if missing and b"HTTP 404" in p.stderr:
                return None
            transient = any(code in p.stderr for code in RETRYABLE_HTTP)
            if method == "GET" and transient and attempt + 1 < attempts:
                sleep(min(2 ** attempt, 8))
                continue
            raise ProtocolError("GitHub API " + method + " " + path.split("?")[0] + ": " + p.stderr.decode(errors="replace")[:300])
        return json.loads(p.stdout) if p.stdout.strip() else None
    raise ProtocolError("GitHub API retry budget exhausted")

def paged(path, field=None):
    result=[]
    for page in range(1,100):
        j=gh(path+("&" if "?" in path else "?")+urlencode({"per_page":100,"page":page}))
        rows=j[field] if field else j
        result.extend(rows)
        if len(rows)<100:
            return result
    raise ProtocolError("GitHub pagination limit exceeded")

def manifest(source):
    p=source/"metadata/package-manifest.jsonl"
    need(sha(p)==MANIFEST_SHA,"fixed Manifest digest mismatch")
    return jsonl(p)

def retained(source):
    data=json.loads((source/"tasks/registry/retained-submissions.json").read_text())
    need(data["submission_count"]==len(data["submissions"])==17 and data["page_count"]==97,
         "retained baseline changed; explicit migration required")
    return data["submissions"]

def setup(c):
    c.bootstrap()
    c.db.executescript(EXTRA)

def init(c,rid):
    manifest(c.source)
    entries=retained(c.source)
    r=c.active_id()
    if r:
        need(r==rid,"another active round exists")
        return {"round_id":r,"already_active":True}
    c.open_round(rid,MANIFEST_SHA,SOURCE_COMMIT,entries)
    return {"round_id":rid,"retained_authors":len(entries),"status":"active"}

def batch_plan(c,rid,session,op,window,*,recover_preparing=False):
    identity(session);identity(op)
    c.active(rid)
    def existing_plan():
        row = c.db.execute("SELECT result FROM coordinator_plans WHERE round_id=? AND session=? AND op_id=?",
                           (rid,session,op)).fetchone()
        return json.loads(row[0]) if row else None
    prior = existing_plan()
    if prior is not None:
        return prior
    try:
        return prepare_plan(c,rid,session,op,window,existing_plan,recover_preparing)
    except ProtocolError:
        # Another copy can publish the plan while this copy still checks author ownership.
        prior = existing_plan()
        if prior is None:
            raise
        return prior


def preflight_author(c, rid, session, e, rows, pkgs, found, shards):
    aid = e["author_id"]
    ts=c.task_rows(rid,aid); items=[]; reason=None; exclude=False
    for t in ts:
        s=json.loads(t["scope"]); keys=scope_keys(s)
        declared, required=validate_visual_scope(rows,s,t["id"])
        need(declared==keys and required==set(s["package_ids"]),"scope mismatch")
        if not keys<=found.keys():
            reason="missing raw pages"; break
        rr=[found[k] for k in sorted(keys)]
        if any(rated(r.get("source_age_rating")) for r in rr):
            reason="R18/R18G raw rating; entire author excluded";exclude=True;break
        if any(r["author_id"]!=aid or r["image_meta"].get("decode_status")!="ok"
               or not re.fullmatch(r"[0-9a-f]{64}",r["image_meta"].get("sha256",""))
               or any(r["predictions"].get(m,{}).get("status")!="ok" for m in ("pixai_v1","camie_v2")) for r in rr):
            reason="missing or failed image/dual-model input";break
        metadata={}
        for pid in s["package_ids"]:
            p=pkgs[pid]
            if p["asset_type"]!="image_zip" or p["archive_size"]>450_000_000 or any(v["size"]>45_000_000 for v in p["volumes"]):
                reason="unsupported package or volume size";break
            directory=c.source/"metadata/pixiv_downloads"/p["author_dir"]
            for w in p["works"]:
                wid=w["work_id"]
                fs=[f for f in directory.glob(str(wid)+"*.json") if re.fullmatch(str(wid)+r"(?:_p)?\.json",f.name)]
                if len(fs)!=1:
                    reason="missing or ambiguous original metadata "+str(wid);break
                m=json.loads(fs[0].read_text())
                if any(rated(v) for v in m.get("Tags",[])):
                    reason="R18/R18G metadata; entire author excluded";exclude=True;break
                if wid in s["work_ids"]:metadata[str(wid)]=m
            if reason:break
        if reason:break
        if set(metadata)!=set(map(str,s["work_ids"])):
            reason="metadata coverage mismatch";break
        pre={"status":"pass","task_id":t["id"],"static_pages":len(keys),"metadata_works":len(metadata),
             "raw_rows":len(rr),"raw_shards_verified":shards,"manifest_sha256":MANIFEST_SHA,
             "raw_run":RAW_RUN,"vocabulary_version":VOCAB}
        items.append((t["id"],pre,{"scope":s,"raw":rr,"metadata":metadata}))
    if reason:
        c.block_author(rid,aid,session,e["epoch"],reason,exclude)
        return {"author_id":aid,"status":"excluded" if exclude else "blocked","reason":reason}
    with c.tx():
        c.owned_author(rid,aid,session,e["epoch"])
        for tid,pre,payload in items:
            c.db.execute("INSERT OR REPLACE INTO preflight VALUES(?,?)",(tid,obj(pre)))
            c.db.execute("INSERT OR REPLACE INTO task_inputs VALUES(?,?)",(tid,obj(payload)))
        c.event(rid,session,"preflight",aid,{"tasks":len(items),"pages":e["pages"]})
    return None


def prepare_plan(c,rid,session,op,window,existing_plan,recover_preparing=False):
    rows=manifest(c.source); pkgs={p["package_id"]:p for p in rows}
    catalog=jsonl(c.source/"metadata/author-index.jsonl")
    reservations=c.reserve(rid,session,op,catalog,window,recover_preparing=recover_preparing)
    good=[]; pending=[]; skipped=[]
    for e in reservations:
        aid=e["author_id"]
        a=c.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?",(rid,aid)).fetchone()
        if a["status"] != "preparing" or a["owner"] != session or a["epoch"] != e["epoch"] or a["lease"] <= c.clock():
            skipped.append({"author_id":aid,"status":a["status"],"reason":a["reason"] or "reservation no longer active"})
            continue
        # A takeover retains the immutable tasks and their previously committed input evidence.
        missing=c.db.execute("""SELECT 1 FROM tasks t LEFT JOIN task_inputs i ON i.task_id=t.id
            LEFT JOIN preflight p ON p.task_id=t.id WHERE t.round_id=? AND t.author_id=?
            AND (i.task_id IS NULL OR p.task_id IS NULL) LIMIT 1""",(rid,aid)).fetchone()
        (pending if missing else good).append(e)
    wanted={k for e in pending for t in c.task_rows(rid,e["author_id"]) for k in scope_keys(json.loads(t["scope"]))}
    found={}
    rawroot=c.source/"tags/raw"/RAW_RUN
    if wanted:
        run=json.loads((rawroot/"run-manifest.json").read_text())
        for sh in run["shards"]:
            f=rawroot/sh["path"]
            need(sha(f)==sh["sha256"],"raw shard digest mismatch")
            with f.open(encoding="utf-8") as raw_file:
                for line in raw_file:
                    r=json.loads(line)
                    k=(r["work_id"],r["page"])
                    if k in wanted:
                        need(k not in found,"duplicate raw page")
                        found[k]=r
    for e in pending:
        rejection = preflight_author(c, rid, session, e, rows, pkgs, found, len(run["shards"]))
        if rejection is not None:
            skipped.append(rejection)
        else:
            good.append(e)
    # Group by transfer size, not by fixed execution slots. The volume matrix limit is 256.
    all_ids=sorted({p for e in good for p in e["package_ids"]})
    registered=list(c.db.execute("""SELECT p.package_id,q.request_id,q.body FROM coordinator_package_requests p
        JOIN coordinator_requests q USING(request_id) WHERE p.round_id=? AND p.package_id IN
        (SELECT value FROM json_each(?))""",(rid,obj(all_ids))))
    existing_ids={r["package_id"] for r in registered}
    reused={r["request_id"]:json.loads(r["body"])["delivery_mode"] for r in registered}
    batches=[]
    for mode in ("package_artifact","volume_artifacts"):
        ids=[p for p in all_ids if p not in existing_ids and
             ("package_artifact" if pkgs[p]["archive_size"]<=ORDINARY_LIMIT else "volume_artifacts")==mode]
        chunk=[];weight=0
        for p in ids:
            n=1 if mode=="package_artifact" else len(pkgs[p]["volumes"])
            need(n<=256,"single package exceeds volume matrix limit")
            if chunk and weight+n>256:
                batches.append((mode,chunk));chunk=[];weight=0
            chunk.append(p);weight+=n
        if chunk:batches.append((mode,chunk))
    requests=[]
    for i,(mode,ids) in enumerate(batches,1):
        qid="v2-"+hashlib.sha256(obj([rid,session,op,i]).encode()).hexdigest()[:24]
        aa=sorted(e["author_id"] for e in good if set(e["package_ids"])&set(ids))
        b={"mode":"coordinator_prefetch","request_id":qid,"coordinator_session_id":session,
           "round_id":rid,"batch_id":qid,"manifest_sha256":MANIFEST_SHA,"author_ids":aa,"package_ids":ids,
           "delivery_mode":mode}
        requests.append(b)
    result={"round_id":rid,"session":session,"op_id":op,"authors":good,"excluded_or_blocked":skipped,
            "requests":[{"request_id":b["request_id"],"mode":b["delivery_mode"],"packages":len(b["package_ids"])} for b in requests]}
    for qid,mode in sorted(reused.items()):
        result["requests"].append({"request_id":qid,"mode":mode,"reused":True,
                                   "packages":sum(1 for r in registered if r["request_id"]==qid)})
    with c.tx():
        c.active(rid)
        prior = existing_plan()
        if prior is not None:
            return prior
        for e in good:c.owned_author(rid,e["author_id"],session,e["epoch"])
        for b in requests:
            c.db.execute("INSERT INTO coordinator_requests VALUES(?,?,?,?,?,NULL)",(b["request_id"],rid,session,op,obj(b)))
            for p in b["package_ids"]:
                c.db.execute("INSERT INTO coordinator_package_requests VALUES(?,?,?)",(rid,p,b["request_id"]))
        c.db.execute("INSERT INTO coordinator_plans VALUES(?,?,?,?)",(rid,session,op,obj(result)))
    return result

def dispatch(c,rid,session,op):
    c.active(rid);identity(session);identity(op)
    plan=c.db.execute("SELECT result FROM coordinator_plans WHERE round_id=? AND session=? AND op_id=?",
                      (rid,session,op)).fetchone()
    need(plan,"prepare this op first")
    requests=[q["request_id"] for q in json.loads(plan[0])["requests"]]
    rows=list(c.db.execute("""SELECT * FROM coordinator_requests WHERE round_id=? AND request_id IN
              (SELECT value FROM json_each(?)) ORDER BY request_id""",(rid,obj(requests))))
    need(len(rows)==len(requests),"recorded request missing")
    return dispatch_rows(c,rid,session,rows)


def dispatch_rows(c,rid,session,rows,*,guard=None):
    result=[]
    for row in rows:
        qid=row["request_id"];b=json.loads(row["body"]); data=(obj(b)+"\n").encode()
        receipt={"request_id":qid,"packages":len(b["package_ids"]),"delivery_mode":b["delivery_mode"]}
        path="tasks/retrieval-requests/"+qid+".json"
        # Serialize only short Git writes. The Actions themselves run independently.
        with (ROOT/"state/github-dispatch.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            c.assert_session_open(rid, session)
            if guard: guard()
            current=c.db.execute("SELECT commit_sha FROM coordinator_requests WHERE round_id=? AND request_id=?",(rid,qid)).fetchone()
            need(current is not None,"request disappeared")
            r=gh("contents/"+path+"?ref=main",missing=True)
            if r is None:
                need(current["commit_sha"] is None,"previously dispatched request disappeared; no redispatch")
                pointer=gh("contents/tasks/registry/current-round.json?ref=main")
                old=json.loads(base64.b64decode(pointer["content"]))
                need(old["status"]=="closed","old Git coordination unexpectedly active")
                # Unique immutable path; do not overwrite or retry ambiguously in this call.
                ans=gh("contents/"+path,"PUT",{"message":"V2 resource request "+qid,
                        "branch":"main","content":base64.b64encode(data).decode()})
                commit=ans["commit"]["sha"]
            else:
                need(base64.b64decode(r["content"])==data,"immutable request collision")
                history=gh("commits?"+urlencode({"sha":"main","path":path,"per_page":1}))
                need(len(history)==1,"immutable request commit missing")
                commit=history[0]["sha"]
            need(current["commit_sha"] in (None,commit),"request commit changed")
        with c.tx():
            c.active(rid)
            previous=c.db.execute("SELECT commit_sha FROM coordinator_requests WHERE request_id=?",(qid,)).fetchone()
            need(previous and previous[0] in (None,commit),"request commit changed")
            c.db.execute("UPDATE coordinator_requests SET commit_sha=? WHERE request_id=?",(commit,qid))
            if not c.db.execute("""SELECT 1 FROM events WHERE round_id=? AND entity=?
                AND action='dispatch' AND json_extract(detail,'$.commit')=? LIMIT 1""",(rid,qid,commit)).fetchone():
                c.event(rid,session,"dispatch",qid,{"commit":commit})
        result.append({**receipt,"commit":commit})
    return result

def dispatch_recovery(c,rid,session,aid,epoch,qid,task=None):
    def guard():
        if task:
            a=resource_hold(c,rid,task,session,epoch)
            need(a["author_id"]==aid,"recovery author mismatch")
        else:
            a=c.owned_author(rid,aid,session,epoch)
        pids=set(json.loads(a["scope"])["package_ids"])
        row=c.db.execute("SELECT * FROM coordinator_requests WHERE round_id=? AND request_id=?",(rid,qid)).fetchone()
        need(row is not None,"unknown recovery request")
        body=json.loads(row["body"])
        need(body.get("recovery_of") and set(body["package_ids"]) <= pids,"request outside recovery scope")
        for p in body["package_ids"]:
            mapping=c.db.execute("SELECT request_id FROM coordinator_package_requests WHERE round_id=? AND package_id=?",(rid,p)).fetchone()
            need(mapping and mapping[0]==qid,"request superseded")
        return row
    return dispatch_rows(c,rid,session,[guard()],guard=guard)[0]


RECOVERY_GRACE = 1800
MAX_SUCCESSOR_REQUESTS = 3

def recovery_reason(c,rid,pkg,row,run):
    """Return a reason only for an objectively unusable, settled original export."""
    body=json.loads(row["body"])
    if package_artifacts(pkg,body["delivery_mode"],run)[1]:
        return None
    if int(body.get("recovery_generation",0))>=MAX_SUCCESSOR_REQUESTS:
        return None
    recent=c.db.execute("""SELECT max(at) FROM events WHERE round_id=? AND (
        (entity=? AND action='recovery_request') OR
        (substr(entity,1,length(?)+1)=?||'/' AND action IN ('retry_intent','retry_accepted')))""",
        (rid,row["request_id"],row["request_id"],row["request_id"])).fetchone()[0]
    if recent is not None and c.clock()-recent<RECOVERY_GRACE:
        return None
    if run["status"]=="completed":
        return "incomplete_terminal_export"
    if run["status"]=="not_observed" and row["commit_sha"]:
        # A commit may not yet have a run. Require a persisted dispatch receipt
        # old enough to distinguish propagation delay from a missing run.
        at=c.db.execute("""SELECT min(at) FROM events WHERE round_id=? AND entity=?
            AND action='dispatch' AND json_extract(detail,'$.commit')=?""",
            (rid,row["request_id"],row["commit_sha"])).fetchone()[0]
        if at is not None and c.clock()-at >= RECOVERY_GRACE:
            return "missing_workflow_run"
    return None


def recovery_candidates(c,rid,aid):
    """Inspect one expired author's mapped requests; no lease or network write."""
    a=c.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?",(rid,aid)).fetchone()
    need(a is not None,"unknown author")
    pids=set(json.loads(a["scope"])["package_ids"])
    packages={p["package_id"]:p for p in manifest(c.source) if p["package_id"] in pids}
    result=[]
    runs={}
    for pid in sorted(pids):
        row=c.db.execute("""SELECT q.* FROM coordinator_requests q JOIN coordinator_package_requests p USING(request_id)
            WHERE p.round_id=? AND p.package_id=?""",(rid,pid)).fetchone()
        if row is None:
            result.append({"package_id":pid,"status":"unregistered"}); continue
        qid=row["request_id"]; body=json.loads(row["body"])
        try:
            if qid not in runs: runs[qid]=runs_for(row)
            run=runs[qid]
            complete=package_artifacts(packages[pid],body["delivery_mode"],run)[1]
            reason=recovery_reason(c,rid,packages[pid],row,run)
            generation=int(body.get("recovery_generation",0))
            status=("verify_now" if complete else "dispatch_recovery" if body.get("recovery_of") and not row["commit_sha"]
                    else "reexport" if reason and generation<MAX_SUCCESSOR_REQUESTS else "waiting")
            result.append({"package_id":pid,"request_id":qid,"status":status,"run_status":run["status"],
                "generation":generation,"reason":reason})
        except (ProtocolError,subprocess.SubprocessError,OSError,KeyError,ValueError):
            result.append({"package_id":pid,"request_id":qid,"status":"lookup_error"})
    return result


def recover_checked(c,rid,aid,session):
    with c.snapshot():
        a=c.db.execute("SELECT epoch FROM authors WHERE round_id=? AND author_id=?",(rid,aid)).fetchone()
        need(a is not None,"unknown author")
        held=c.resource_wait(rid,aid)
    if held:
        candidates=recovery_candidates(c,rid,aid)
        need(candidates and all(x["status"] in ("verify_now","dispatch_recovery","reexport") for x in candidates),
             "shared resource wait: no complete actionable package set; continue other work")
    return c.recover_author(rid,aid,session,expected_epoch=a[0])


def requeue_package(c,rid,session,aid,epoch,pid,previous,task=None):
    """Create an immutable successor for one failed package. Never overwrite the original request."""
    def authority():
        if task:
            t=resource_hold(c,rid,task,session,epoch)
            need(t["author_id"]==aid,"recovery author mismatch")
            return t
        return c.owned_author(rid,aid,session,epoch)
    a=authority()
    need(pid in json.loads(a["scope"])["package_ids"],"package outside recovery scope")
    def mapped():
        return c.db.execute("""SELECT q.* FROM coordinator_requests q JOIN coordinator_package_requests p USING(request_id)
            WHERE p.round_id=? AND p.package_id=?""",(rid,pid)).fetchone()
    old=mapped()
    need(old is not None,"no original request")
    if old["request_id"]!=previous:
        body=json.loads(old["body"])
        need(body.get("recovery_of")==previous,"original request changed; inspect current mapping")
        return dispatch_recovery(c,rid,session,aid,epoch,old["request_id"],task)
    need(old["commit_sha"],"dispatch existing request instead of replacing it")
    packages={p["package_id"]:p for p in manifest(c.source) if p["package_id"]==pid}
    pkg=packages[pid]; body=json.loads(old["body"]); run=runs_for(old)
    reason=recovery_reason(c,rid,pkg,old,run)
    need(reason,"original export is still active, usable, or not confirmed missing")
    generation=int(body.get("recovery_generation",0))+1
    need(generation<=MAX_SUCCESSOR_REQUESTS,"recovery generation limit; inspect external failure")
    if body.get("recovery_of"):
        last=c.db.execute("SELECT max(at) FROM events WHERE round_id=? AND entity=? AND action='recovery_request'",
                          (rid,previous)).fetchone()[0]
        need(last is None or c.clock()-last>=RECOVERY_GRACE,"recovery cooldown; continue other work")
    qid="v2-recovery-"+hashlib.sha256(obj([rid,pid,previous]).encode()).hexdigest()[:24]
    new={"mode":"coordinator_prefetch","request_id":qid,"coordinator_session_id":session,
         "round_id":rid,"batch_id":qid,"manifest_sha256":MANIFEST_SHA,"author_ids":[aid],
         "package_ids":[pid],"delivery_mode":body["delivery_mode"],"recovery_of":previous,
         "recovery_generation":generation}
    with c.tx():
        c.assert_session_open(rid,session)
        authority()
        cur=mapped()
        if cur["request_id"]!=previous:
            need(cur["request_id"]==qid,"request concurrently replaced")
        else:
            c.db.execute("INSERT INTO coordinator_requests VALUES(?,?,?,?,?,NULL)",(qid,rid,session,qid,obj(new)))
            c.db.execute("""UPDATE coordinator_package_requests SET request_id=? WHERE round_id=? AND package_id=?
                AND request_id=?""",(qid,rid,pid,previous))
            c.event(rid,session,"recovery_request",qid,{"package_id":pid,"previous":previous,
                "generation":generation,"reason":reason,"author_id":aid})
    return dispatch_recovery(c,rid,session,aid,epoch,qid,task)


def runs_for(row):
    if not row["commit_sha"]:
        return {"status":"not_dispatched","run_id":None,"artifacts":[]}
    q=urlencode({"head_sha":row["commit_sha"],"event":"push"})
    runs=paged("actions/workflows/"+WORKFLOW+"/runs?"+q,"workflow_runs")
    runs=[r for r in runs if r["head_sha"]==row["commit_sha"] and r["event"]=="push"]
    need(len(runs)<=1,"ambiguous immutable request workflow runs")
    if not runs:
        return {"status":"not_observed","run_id":None,"artifacts":[]}
    r=runs[0]
    arts=paged("actions/runs/"+str(r["id"])+"/artifacts","artifacts")
    return {"status":r["status"],"conclusion":r["conclusion"],"run_id":r["id"],"attempt":r["run_attempt"],
            "artifacts":[{"id":a["id"],"name":a["name"],"size_bytes":a["size_in_bytes"],"sha256":(a.get("digest") or "").removeprefix("sha256:"),
                          "expired":a["expired"],"expires_at":a["expires_at"]} for a in arts]}

def status(c,rid,session=None):
    c.active(rid)
    where="round_id=?";args=[rid]
    if session:where+=" AND owner=?";args.append(session)
    arows=list(c.db.execute("SELECT author_id,status,owner,epoch,lease,reason FROM authors WHERE "+where+" ORDER BY author_id",args))
    query="SELECT * FROM coordinator_requests WHERE round_id=?"
    params=[rid]
    if session:
        query+=""" AND (session=? OR request_id IN (
            SELECT p.request_id FROM authors a JOIN json_each(a.scope,'$.package_ids') j
            JOIN coordinator_package_requests p ON p.round_id=a.round_id AND p.package_id=j.value
            WHERE a.round_id=? AND a.owner=? AND a.status='preparing'))"""
        params.extend([session,rid,session])
    qrows=list(c.db.execute(query,params))
    return {"state":c.status(),"authors":[dict(a) for a in arows],"requests":[
        {"request_id":q["request_id"],"commit":q["commit_sha"],"delivery_mode":json.loads(q["body"])["delivery_mode"],**runs_for(q)} for q in qrows]}

def package_artifacts(package, mode, run):
    pid=package["package_id"]
    run_id=run["run_id"]
    names=([f"quark-package-{pid}-{run_id}"] if mode=="package_artifact" else
           [f"quark-volume-{pid}-{v['number']}-{run_id}" for v in package["volumes"]])
    artifacts=[]
    for name in names:
        hits=[a for a in run["artifacts"] if a["name"]==name and not a["expired"] and a["sha256"]
              and dt.datetime.fromisoformat(a["expires_at"].replace("Z","+00:00"))>now()]
        if len(hits)==1:
            artifacts.append(hits[0])
    return artifacts, bool(names) and len(artifacts)==len(names)


def window_id(rid, session, slot):
    need(type(slot) is int and slot >= 1, "slot must be a positive integer")
    return "coord-" + hashlib.sha256(obj([rid,session,slot]).encode()).hexdigest()[:32]


def next_window(c, rid, session, slot, window):
    """Reserve new work without reclaiming shared resource holds blindly."""
    op=window_id(rid,session,slot)
    terminal=c.db.execute("SELECT entity FROM events WHERE round_id=? AND actor=? AND action='session_terminal' ORDER BY seq DESC LIMIT 1",(rid,session)).fetchone()
    need(terminal is None or terminal["entity"] == op, "Coordinator session already has a terminal receipt")
    if slot>1:
        previous=window_id(rid,session,slot-1)
        need(c.db.execute("SELECT 1 FROM coordinator_plans WHERE round_id=? AND session=? AND op_id=?",
                          (rid,session,previous)).fetchone(),"finish preparing the previous slot first")
    with c.snapshot():
        c.active(rid)
        c.assert_session_open(rid,session)
        replay=c.db.execute("SELECT 1 FROM reservations WHERE round_id=? AND op_id=?",(rid,op)).fetchone()
        held=c.db.execute("""SELECT count(*) FROM authors WHERE round_id=? AND owner=?
            AND status='preparing' AND lease>?""",(rid,session,c.clock())).fetchone()[0]
    if not replay and held:
        return {"status":"pending","round_id":rid,"session":session,"slot":slot,"active_authors":held}
    plan=batch_plan(c,rid,session,op,window,recover_preparing=True)
    empty=not (plan["authors"] or plan["excluded_or_blocked"])
    if not empty:
        return {**plan,"slot":slot,"status":"prepared"}
    with c.tx():
        c.active(rid);c.assert_session_open(rid,session)
        previous=c.db.execute("""SELECT action,detail FROM events WHERE round_id=? AND actor=? AND entity=?
             AND action IN ('session_terminal','session_window_waiting') ORDER BY seq DESC LIMIT 1""",
             (rid,session,op)).fetchone()
        if previous:
            receipt=json.loads(previous["detail"])
            status="waiting_resources" if previous["action"]=="session_window_waiting" else "no_claimable_author"
        else:
            shared_wait=sum(c.resource_wait(rid,r[0]) for r in c.db.execute(
                "SELECT author_id FROM authors WHERE round_id=? AND status='preparing' AND lease<=?",
                (rid,c.clock())))
            status="waiting_resources" if shared_wait else "no_claimable_author"
            receipt={"role":"coordinator","reason":status,"slot":slot}
            if shared_wait:
                receipt["shared_resource_wait"]=shared_wait
            c.event(rid,session,"session_window_waiting" if shared_wait else "session_terminal",op,receipt)
    return {**plan,"slot":slot,"status":status,
            **({"shared_resource_wait":receipt["shared_resource_wait"],"next_action":"progress_recoverable",
                "next_slot":slot+1} if status=="waiting_resources" else {})}


def progress(c, rid, session, local_only=False, recoverable=False):
    """One live check per distinct original request. A failed sibling never hides a completed package."""
    c.active(rid)
    identity(session)
    with c.snapshot():
        ops=list(c.db.execute("""SELECT r.op_id,p.result FROM reservations r LEFT JOIN coordinator_plans p
            USING(round_id,session,op_id) WHERE r.round_id=? AND r.session=? ORDER BY r.rowid""",(rid,session)))
        rows=list(c.db.execute("""SELECT author_id,epoch,lease,scope,reason FROM authors
            WHERE round_id=? AND owner=? AND status='preparing' ORDER BY author_id""",(rid,session)))
        current=[a for a in rows if a["lease"]>c.clock()]
        backlog=[]
        if recoverable:
            backlog=list(c.db.execute("""SELECT a.author_id,a.epoch,a.lease,a.scope,a.reason FROM authors a
                WHERE a.round_id=? AND a.status='preparing' AND a.lease<=?
                AND NOT EXISTS(SELECT 1 FROM json_each(a.scope,'$.package_ids') p WHERE NOT EXISTS
                    (SELECT 1 FROM coordinator_package_requests q WHERE q.round_id=a.round_id AND q.package_id=p.value))
                ORDER BY a.author_id""",(rid,c.clock())))
        own_pids={pid for a in current for pid in json.loads(a["scope"])["package_ids"]}
        pids=own_pids | {pid for a in backlog for pid in json.loads(a["scope"])["package_ids"]}
        refs=list(c.db.execute("""SELECT p.package_id,q.* FROM coordinator_package_requests p
            JOIN coordinator_requests q USING(request_id) WHERE p.round_id=? AND p.package_id IN
            (SELECT value FROM json_each(?))""",(rid,obj(sorted(pids)))))
        unsent={q["request_id"] for q in refs if q["package_id"] in own_pids and not q["commit_sha"]}
        send_ops=[op["op_id"] for op in ops if op["result"] and
                  any(q["request_id"] in unsent for q in json.loads(op["result"])["requests"])]
    owned_ops={op["op_id"] for op in ops}
    next_slot=1
    while window_id(rid,session,next_slot) in owned_ops:
        next_slot+=1
    request_for={q["package_id"]:q["request_id"] for q in refs}
    requests={q["request_id"]:q for q in refs}
    runs={}
    summaries=[]
    for qid,q in sorted(requests.items()):
        mode=json.loads(q["body"])["delivery_mode"]
        run={"status":"not_checked","run_id":None,"artifacts":[]}
        if not local_only:
            try:
                run=runs_for(q)
            except (ProtocolError, subprocess.SubprocessError, OSError) as exc:
                run={"status":"lookup_error","error":str(exc)[:300],"run_id":None,"artifacts":[]}
        runs[qid]=(mode,run)
        summaries.append({"request_id":qid,"commit":q["commit_sha"],"mode":mode,
                          **{k:v for k,v in run.items() if k!="artifacts"}})
    pkgs={p["package_id"]:p for p in manifest(c.source) if p["package_id"] in request_for} if refs and not local_only else {}
    authors=[]
    adopt=[]
    repair=[]
    own_ids={a["author_id"] for a in current}
    for a in [*current,*backlog]:
        scope=json.loads(a["scope"])
        ids=scope["package_ids"]
        missing=[]
        if not local_only:
            for pid in ids:
                qid=request_for.get(pid)
                if not qid or not package_artifacts(pkgs[pid],*runs[qid])[1]:
                    missing.append(pid)
        state="not_checked" if local_only else ("waiting" if missing else "verify_now")
        if a["author_id"] not in own_ids:
            if state=="verify_now":
                adopt.append({"author_id":a["author_id"],"pages":scope["static_page_count"]})
            elif not local_only:
                actions=[]
                for pid in missing:
                    qid=request_for.get(pid)
                    if not qid: break
                    mode,run=runs[qid]; q=requests[qid]; body=json.loads(q["body"])
                    if body.get("recovery_of") and not q["commit_sha"]:
                        actions.append({"package_id":pid,"request_id":qid,"action":"dispatch_recovery"})
                    elif int(body.get("recovery_generation",0))<MAX_SUCCESSOR_REQUESTS and recovery_reason(c,rid,pkgs[pid],q,run):
                        actions.append({"package_id":pid,"request_id":qid,"action":"reexport"})
                    else: break
                if actions and len(actions)==len(missing):
                    repair.append({"author_id":a["author_id"],"pages":scope["static_page_count"],"packages":actions})
            continue
        authors.append({"author_id":a["author_id"],"epoch":a["epoch"],"lease":a["lease"],"pages":scope["static_page_count"],
                        "status":state,"request_ids":sorted({request_for[p] for p in ids if p in request_for}),
                        **({"missing_packages":missing} if missing else {})})
    pending_recovery=[{"package_id":q["package_id"],"request_id":q["request_id"],
                       "author_id":a["author_id"],"epoch":a["epoch"]}
        for q in refs for a in current if q["package_id"] in json.loads(a["scope"])["package_ids"]
        and not q["commit_sha"] and json.loads(q["body"]).get("recovery_of")]
    needs_prepare=[op["op_id"] for op in ops if op["result"] is None]
    current_repair=[]
    if not local_only:
        for a in authors:
            for pid in a.get("missing_packages",[]):
                qid=request_for.get(pid)
                if qid:
                    mode,run=runs[qid];q=requests[qid]
                    if recovery_reason(c,rid,pkgs[pid],q,run):
                        current_repair.append({"author_id":a["author_id"],"epoch":a["epoch"],
                            "package_id":pid,"previous_request":qid})
    terminal=c.db.execute("SELECT detail FROM events WHERE round_id=? AND actor=? AND action='session_terminal' ORDER BY seq DESC LIMIT 1",(rid,session)).fetchone()
    verified_now=[a for a in authors if a["status"]=="verify_now"]
    if needs_prepare: cursor={"action":"prepare","op":needs_prepare[0]}
    elif send_ops: cursor={"action":"dispatch","op":send_ops[0]}
    elif pending_recovery: cursor={"action":"dispatch_recovery",**pending_recovery[0]}
    elif verified_now: cursor={"action":"verify_author","author_id":verified_now[0]["author_id"],"epoch":verified_now[0]["epoch"]}
    elif current_repair: cursor={"action":"inspect_retry_or_requeue",**current_repair[0]}
    elif current: cursor={"action":"poll_progress"}
    elif terminal: cursor={"action":"stop","reason":json.loads(terminal[0])["reason"]}
    elif adopt: cursor={"action":"recover_verify","author_id":adopt[0]["author_id"]}
    elif repair: cursor={"action":"recover_repair","author_id":repair[0]["author_id"]}
    else:
        last_wait=c.db.execute("SELECT 1 FROM events WHERE round_id=? AND actor=? AND action='session_window_waiting' AND entity=?",(rid,session,window_id(rid,session,max(1,next_slot-1)))).fetchone()
        cursor={"action":"poll_recoverable"} if last_wait and recoverable else {"action":"next_window","slot":next_slot}
    return {"round_id":rid,"session":session,"next_slot":next_slot,
            "needs_prepare":needs_prepare,"needs_dispatch":send_ops,"authors":authors,"requests":summaries,
            "inactive_preparing":len(rows)-len(current),"recoverable_verify_now":adopt,
            "recoverable_repair":repair,"pending_recovery_dispatch":pending_recovery,
            "current_repair":current_repair,"continuation":cursor}


def renew_session(c, rid, session):
    with c.tx():
        c.active(rid)
        c.assert_session_open(rid,session)
        at=c.clock()
        count=c.db.execute("""UPDATE authors SET lease=? WHERE round_id=? AND owner=? AND status='preparing'
                              AND lease>?""",(at+LEASE,rid,session,at)).rowcount
        return {"round_id":rid,"session":session,"renewed":count,"lease_until":at+LEASE if count else None}


def defer_author(c, rid, session, aid, epoch, reason, *, kind="handoff"):
    need(isinstance(reason,str) and reason.strip(),"concrete handoff reason required")
    need(kind in ("handoff","resource_wait"),"invalid defer disposition")
    with c.tx():
        c.active(rid)
        c.assert_session_open(rid,session)
        old=c.db.execute("""SELECT detail FROM events WHERE round_id=? AND actor=? AND entity=?
            AND action='coordinator_deferred' AND json_extract(detail,'$.epoch')=? LIMIT 1""",
            (rid,session,str(aid),epoch)).fetchone()
        if old:
            receipt=json.loads(old[0])
            need(receipt["reason"]==reason and receipt.get("kind","resource_wait")==kind,
                 "conflicting handoff replay")
            return receipt
        c.owned_author(rid,aid,session,epoch)
        receipt={"status":"deferred","author_id":aid,"epoch":epoch,"reason":reason,"kind":kind}
        c.db.execute("UPDATE authors SET lease=0,reason=? WHERE round_id=? AND author_id=?",
                     (reason,rid,aid))
        c.event(rid,session,"coordinator_deferred",aid,receipt)
        return receipt


def defer_window(c, rid, session, op, reason, *, kind="handoff"):
    row=c.db.execute("SELECT result FROM reservations WHERE round_id=? AND session=? AND op_id=?",
                     (rid,session,op)).fetchone()
    need(row,"unknown window")
    receipts=[]
    for e in json.loads(row[0]):
        aid=e["author_id"]
        try:
            receipts.append(defer_author(c,rid,session,aid,e["epoch"],reason,kind=kind))
        except ProtocolError:
            # Completed, expired and transferred authors already need no release from this epoch.
            a=c.db.execute("SELECT status,owner,epoch,lease FROM authors WHERE round_id=? AND author_id=?",
                           (rid,aid)).fetchone()
            if a["status"]=="preparing" and a["owner"]==session and a["epoch"]==e["epoch"] and a["lease"]>c.clock():
                raise
            receipts.append({"author_id":aid,"status":"no_active_reservation"})
    return {"round_id":rid,"session":session,"op_id":op,"authors":receipts}


def retry_job(c, rid, session, aid, epoch, pid, job_id):
    """Record intent before POST so a timeout, takeover or ambiguous response cannot duplicate a retry."""
    author=c.owned_author(rid,aid,session,epoch)
    need(pid in json.loads(author["scope"])["package_ids"],"package outside author scope")
    q=c.db.execute("""SELECT q.* FROM coordinator_package_requests p JOIN coordinator_requests q USING(request_id)
        WHERE p.round_id=? AND p.package_id=?""",(rid,pid)).fetchone()
    need(q and q["commit_sha"],"original request is not dispatched")
    job=gh("actions/jobs/"+str(job_id))
    mode=json.loads(q["body"])["delivery_mode"]
    if mode=="package_artifact":
        need(job["name"]==f"export ({pid})","wrong export job")
        artifact_name=f"quark-package-{pid}-{job['run_id']}"
    else:
        match=re.match(r"^export-volume-parts \("+re.escape(pid)+r", (\d+),",job["name"])
        need(match,"wrong volume job")
        artifact_name=f"quark-volume-{pid}-{int(match[1])}-{job['run_id']}"
    name=f"{q['request_id']}/{artifact_name}"
    def prior():
        row=c.db.execute("""SELECT action,detail FROM events WHERE round_id=? AND entity=?
            AND action IN ('retry_intent','retry_accepted') ORDER BY seq DESC LIMIT 1""",(rid,name)).fetchone()
        return {"status":row["action"],**json.loads(row["detail"])} if row else None
    previous=prior()
    if previous:
        return previous
    run=runs_for(q)
    need(job["run_id"]==run["run_id"] and run["status"]=="completed","wait for the exact original run to finish")
    need(job["status"]=="completed" and job["conclusion"] in ("failure","timed_out")
         and job["run_attempt"]==1,"first-attempt failed export job required")
    need(not any(a["name"]==artifact_name and not a["expired"] and a["sha256"] and
                 dt.datetime.fromisoformat(a["expires_at"].replace("Z","+00:00"))>now()
                 for a in run["artifacts"]),"a usable artifact already exists")
    current=paged("actions/runs/"+str(run["run_id"])+"/jobs?filter=latest","jobs")
    need(any(j["id"]==job_id for j in current),"job no longer current")
    receipt={"run_id":run["run_id"],"job_id":job_id,"request_id":q["request_id"],"package_id":pid}
    with c.tx():
        c.assert_session_open(rid,session)
        c.owned_author(rid,aid,session,epoch)
        previous=prior()
        if previous:
            return previous
        c.event(rid,session,"retry_intent",name,receipt)
    gh(f"actions/jobs/{job_id}/rerun","POST")
    with c.tx():
        c.event(rid,session,"retry_accepted",name,receipt)
    return {"status":"retry_accepted",**receipt}


def verification_plan(c,rid,aid,session,epoch):
    c.owned_author(rid,aid,session,epoch)
    return build_verification_plan(c, rid, aid, session, epoch)


def build_verification_plan(c, rid, aid, session, epoch, only_packages=None):
    ts=c.task_rows(rid,aid)
    package_ids=set(); expected={}
    for t in ts:
        row=c.db.execute("SELECT payload FROM task_inputs WHERE task_id=?",(t["id"],)).fetchone()
        need(row is not None,"preflight payload missing")
        x=json.loads(row[0]); package_ids.update(x["scope"]["package_ids"])
        for r in x["raw"]:
            k=(r["work_id"],r["page"]); m=r["image_meta"]
            need(k not in expected,"duplicate expected page")
            expected[k]={"work_id":k[0],"page":k[1],"filename":r["filename"],"sha256":m["sha256"],
                         "bytes":m["size_bytes"],"width":m["width"],"height":m["height"]}
    if only_packages is not None:
        need(only_packages and only_packages <= package_ids, "recovery packages outside author scope")
        package_ids = only_packages
    pkgs={p["package_id"]:p for p in manifest(c.source) if p["package_id"] in package_ids}
    out=[];cache={}
    for pid in sorted(package_ids):
        q=c.db.execute("""SELECT q.* FROM coordinator_requests q JOIN coordinator_package_requests p ON p.request_id=q.request_id
                          WHERE p.round_id=? AND p.package_id=?""",(rid,pid)).fetchone()
        need(q is not None,"missing resource request")
        if q["request_id"] not in cache:cache[q["request_id"]]=runs_for(q)
        r=cache[q["request_id"]];mode=json.loads(q["body"])["delivery_mode"];p=pkgs[pid]
        artifacts,complete=package_artifacts(p,mode,r)
        keys={(w["work_id"],pg["page"]) for w in p["works"] for pg in w["pages"]}
        need(keys<=expected.keys(),"package contains undeclared author pages")
        out.append({"package":p,"expected_pages":[expected[k] for k in sorted(keys)],"mode":mode,
                    "request_id":q["request_id"],"run_id":r["run_id"],"run_status":r["status"],"run_conclusion":r.get("conclusion"),
                    "artifact_set_complete":complete,"artifacts":artifacts})
    return {"round_id":rid,"author_id":aid,"session":session,"epoch":epoch,"manifest_sha256":MANIFEST_SHA,"packages":out}

def validate_evidence(plan, evidence):
    rid, aid = plan["round_id"], plan["author_id"]
    need(isinstance(evidence,dict) and evidence.get("manifest_sha256")==MANIFEST_SHA
         and evidence.get("author_id")==aid and evidence.get("round_id")==rid,"wrong verification envelope")
    evs=evidence.get("packages")
    need(isinstance(evs,list) and len(evs)==len(plan["packages"]),"package evidence count mismatch")
    by={e["package_id"]:e for e in evs}
    prepared=[]
    for entry in plan["packages"]:
        p=entry["package"];pid=p["package_id"]; e=by.get(pid)
        need(e is not None and entry["artifact_set_complete"],"incomplete artifact set")
        need(e.get("archive_sha256")==p["archive_sha256"] and e.get("archive_bytes")==p["archive_size"]
             and e.get("outer_crc") is True and e.get("archive_crc") is True and e.get("verified_volumes")==p["volumes"]
             and e.get("mode")==entry["mode"] and e.get("run_id")==entry["run_id"],"archive evidence mismatch")
        real={a["id"]:a for a in entry["artifacts"]}
        observed=e.get("artifacts")
        need(isinstance(observed,list) and len(observed)==len(real),"artifact evidence count mismatch")
        for v in observed:
            x=real.get(v["id"])
            need(x is not None and v["name"]==x["name"] and v["sha256"]==x["sha256"] and v["size_bytes"]==x["size_bytes"],"live artifact identity mismatch")
        need(len({v["id"] for v in observed})==len(real),"duplicate artifact evidence")
        expected={(v["work_id"],v["page"]):v for v in entry["expected_pages"]}
        pages=e.get("pages")
        need(isinstance(pages,list) and len(pages)==len(expected),"image decode count mismatch")
        seen=set()
        for v in pages:
            k=(v["work_id"],v["page"]);x=expected.get(k)
            need(x is not None and k not in seen and v.get("decode_ok") is True and
                 all(v.get(f)==x[f] for f in ("filename","sha256","bytes","width","height")),"image identity/decode mismatch")
            seen.add(k)
        ev={**e,"artifacts":entry["artifacts"],"verification":"client_byte_validation_and_server_live_metadata_check"}
        prepared.append((pid,ev,pages))
    return prepared


def publish(c,rid,aid,session,epoch,evidence):
    a=c.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?",(rid,aid)).fetchone()
    c.active(rid)
    if a and a["status"] in ("ready","complete","archived"):
        need(a["owner"]==session and a["epoch"]==epoch,"owner mismatch")
        return {"author_id":aid,"status":a["status"],"idempotent":True}
    need(a and a["status"]=="preparing" and a["owner"]==session and a["epoch"]==epoch and a["lease"]>c.clock(),
         "coordinator fenced or author not preparing")
    plan=build_verification_plan(c,rid,aid,session,epoch)
    prepared = validate_evidence(plan, evidence)
    state=c.publish(rid,aid,session,epoch,prepared)
    return {"author_id":aid,"status":state,"task_ids":[t["id"] for t in c.task_rows(rid,aid)],"pages":sum(len(x[2]) for x in prepared)}

def raw_remote(path,ref):
    return subprocess.check_output(["gh","api","-H","Accept: application/vnd.github.raw+json",f"repos/{REPO}/contents/{path}?ref={ref}"],timeout=45)

def pending_archives(c, rid):
    c.active(rid)
    rows = c.db.execute("""SELECT author_id FROM authors WHERE round_id=? AND status='complete'
                           ORDER BY author_id""", (rid,))
    return {"round_id": rid, "authors": [r["author_id"] for r in rows]}

def handoff_queue(c, rid):
    c.active(rid)
    rows = c.db.execute("""SELECT a.author_id, a.owner AS previous_session, a.epoch
        FROM authors a JOIN events e ON e.round_id=a.round_id AND e.entity=a.owner
          AND e.action='session_retired' AND e.actor='operator'
        WHERE a.round_id=? AND a.status='preparing' AND a.lease=0
        ORDER BY a.author_id""", (rid,))
    return {"round_id": rid, "authors": [dict(row) for row in rows]}


def archive_complete_author(c, rid, aid, actor, worker_slot=None):
    """Archive immutable complete-author output; a Worker acknowledges only its own slot."""
    need(c.path.resolve() == DB.resolve(), "production archive disabled for test database")
    c.active(rid)
    identity(actor)
    a = c.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?", (rid, aid)).fetchone()
    need(a is not None and a["status"] in ("complete", "archived"), "author not complete")
    if worker_slot is None:
        registered = c.db.execute(
            """SELECT 1 FROM reservations WHERE round_id=? AND session=?
               UNION ALL SELECT 1 FROM authors WHERE round_id=? AND owner=? LIMIT 1""",
            (rid, actor, rid, actor)).fetchone()
        need(registered is not None, "registered round coordinator required")
    else:
        tid, epoch = worker_slot
        submitted = c.db.execute(
            """SELECT 1 FROM tasks WHERE id=? AND round_id=? AND author_id=? AND status='submitted'
               AND owner=? AND epoch=?""", (tid, rid, aid, actor, epoch)).fetchone()
        need(submitted is not None, "submitted worker task required")
    files=c.export_author(rid,aid); author=json.loads(a["scope"])
    path=f"tasks/results/{rid}-author-{aid}/"
    pages=[{"work_id":w["work_id"],"page":p} for w in author["works"] for p in w["page_numbers"]]
    scope={"author_ids":[aid],"work_ids":[w["work_id"] for w in author["works"]],"package_ids":author["package_ids"],"pages":pages,"complete_author":True,"asset_types":["image_zip"]}
    files["task.json"]=obj({"schema_version":"1.3","round_id":rid,"author_id":aid,"status":"submitted","scope":scope,"source_run_id":"pixiv-dual-20261203","vocabulary_version":VOCAB,"manifest_sha256":MANIFEST_SHA})+"\n"
    hashes={k:hashlib.sha256(v.encode()).hexdigest() for k,v in files.items()}
    entry={"task_id":rid+"-author-"+str(aid),"author_id":aid,"original_round_id":rid,"status":"submitted","scope":scope,"inputs":{"manifest_sha256":MANIFEST_SHA,"source_run_id":"pixiv-dual-20261203","vocabulary_version":VOCAB,"schema_version":"1.2"},"output_path":path,"output_sha256":hashes,"result_commit":None,"result_commit_lookup":"Git history at output_path/task.json"}
    regpath="tasks/registry/retained-submissions.json"
    with (ROOT/"state/github-dispatch.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        c.assert_session_open(rid, actor)
        parent=gh("git/ref/heads/main")["object"]["sha"]
        ledger=json.loads(raw_remote(regpath,parent));old=[v for v in ledger["submissions"] if v["author_id"]==aid]
        if old:
            identity_fields = ("task_id", "author_id", "original_round_id", "status", "scope", "inputs", "output_path", "output_sha256")
            need(len(old) == 1 and all(old[0].get(k) == entry[k] for k in identity_fields),
                 "retained-author archive conflict")
        else:
            need(a["status"] != "archived", "archived author missing from remote registry")
            need(gh("contents/" + path.rstrip("/") + "?ref=" + parent, missing=True) is None,
                 "unregistered archive output already exists")
            ledger["submissions"].append(entry)
            ledger["submission_count"]=len(ledger["submissions"])
            ledger["page_count"]=sum(len(scope_keys(v["scope"])) for v in ledger["submissions"])
            ledger["source_commit"]=parent
            tree=gh("git/commits/"+parent)["tree"]["sha"]
            changes=[{"path":path+k,"mode":"100644","type":"blob","content":v} for k,v in files.items()]
            changes.append({"path":regpath,"mode":"100644","type":"blob","content":json.dumps(ledger,ensure_ascii=False,indent=2)+"\n"})
            tree=gh("git/trees","POST",{"base_tree":tree,"tree":changes})["sha"]
            commit=gh("git/commits","POST",{"message":f"V2 archive complete author {aid} ({len(pages)} pages)","tree":tree,"parents":[parent]})["sha"]
            gh("git/refs/heads/main","PATCH",{"sha":commit,"force":False})
            parent=commit
            readback = json.loads(raw_remote(regpath, parent))
            need([x for x in readback["submissions"] if x["author_id"] == aid] == [entry],
                 "archive registry readback mismatch")
        for k,v in hashes.items():
            need(hashlib.sha256(raw_remote(path+k,parent)).hexdigest()==v,"archive readback mismatch")
        hist=gh("commits?sha="+parent+"&path="+path+"task.json&per_page=1")
        need(bool(hist),"archive history missing")
        receipt=hist[0]["sha"]
    result = {"status": "archived", "author_id": aid, "pages": len(pages), "commit": receipt, "path": path}
    with c.tx():
        c.active(rid)
        retained = c.db.execute("SELECT pages,source FROM retained WHERE author_id=?", (aid,)).fetchone()
        source = {**entry, "result_commit": receipt}
        if retained is not None:
            need(retained["pages"] == len(pages) and json.loads(retained["source"]) == source,
                 "local retained-author receipt conflict")
        else:
            c.db.execute("INSERT INTO retained VALUES(?,?,?)", (aid, len(pages), obj(source)))
        changed = c.db.execute("""UPDATE authors SET status='archived'
                                  WHERE round_id=? AND author_id=? AND status='complete'""", (rid, aid))
        if changed.rowcount:
            c.event(rid, actor, "archive", aid, {"commit": receipt, "path": path, "pages": len(pages)})
        if worker_slot is not None:
            c.mark_batch_archived(rid, actor, tid, epoch)
    return result

def expired_resources(c, rid, pids=None):
    rows = c.db.execute("""
        SELECT DISTINCT p.package_id
        FROM verified_packages p, json_each(p.evidence,'$.artifacts') art
        WHERE p.round_id=:rid AND (:pids IS NULL OR p.package_id IN (SELECT value FROM json_each(:pids)))
          AND (json_extract(art.value,'$.expired')=1
               OR julianday(json_extract(art.value,'$.expires_at')) <= julianday(:now))
        """, {"rid": rid, "pids": None if pids is None else obj(sorted(pids)), "now": now().isoformat()})
    return {row[0] for row in rows}


def resource_queue(c, rid):
    c.active(rid)
    expired = expired_resources(c, rid)
    rows = c.db.execute("""
        SELECT t.id AS task_id, t.author_id, t.epoch, t.reason, t.scope, t.stage, t.status, a.owner AS coordinator
        FROM tasks t JOIN authors a ON a.round_id=t.round_id AND a.author_id=t.author_id
        WHERE t.round_id=? AND a.status='ready' AND
          ((t.status='ready' AND t.owner IS NULL AND t.lease=0) OR
           (t.status IN ('claimed','running') AND t.lease<=?))
        ORDER BY t.author_id,t.id""", (rid, c.clock()))
    tasks = []
    for row in rows:
        entry = dict(row)
        entry["package_ids"] = json.loads(entry.pop("scope"))["package_ids"]
        entry["expired_package_ids"] = sorted(expired.intersection(entry["package_ids"]))
        if entry["stage"] == "resource_unavailable" or entry["expired_package_ids"]:
            entry["cause"] = "resource_unavailable" if entry["stage"] == "resource_unavailable" else "artifact_expired"
            tasks.append(entry)
    return {"round_id": rid, "tasks": tasks}


def resource_hold(c, rid, tid, session, epoch):
    identity(session)
    c.active(rid)
    row = c.db.execute("""
        SELECT t.* FROM tasks t JOIN authors a ON a.round_id=t.round_id AND a.author_id=t.author_id
        WHERE t.round_id=? AND t.id=? AND t.epoch=? AND a.status='ready' AND a.owner=? AND
          ((t.status='ready' AND t.owner IS NULL AND t.lease=0) OR
           (t.status IN ('claimed','running') AND t.lease<=?))
        """, (rid, tid, epoch, session, c.clock())).fetchone()
    need(row is not None, "resource hold, original coordinator and task epoch required")
    if row["stage"] != "resource_unavailable":
        pids = json.loads(row["scope"])["package_ids"]
        need(expired_resources(c, rid, pids), "task has neither a reported resource problem nor an expired artifact")
    return row


def resource_registry_digest(c, rid, pids):
    # Tasks may share a package. Fence any registry change during client verification.
    versions = []
    for pid in sorted(pids):
        row = c.db.execute("SELECT evidence FROM verified_packages WHERE round_id=? AND package_id=?",
                           (rid, pid)).fetchone()
        need(row is not None, "published package evidence missing")
        versions.append([pid, hashlib.sha256(row[0].encode()).hexdigest()])
    return hashlib.sha256(obj(versions).encode()).hexdigest()


def resource_plan(c, rid, tid, session, epoch):
    task = resource_hold(c, rid, tid, session, epoch)
    pids = set(json.loads(task["scope"])["package_ids"])
    registry = resource_registry_digest(c, rid, pids)
    plan = build_verification_plan(c, rid, task["author_id"], session, epoch, pids)
    plan["resource_recovery"] = {"task_id": tid, "epoch": epoch, "registry_digest": registry}
    return plan


def restore_resource(c, rid, tid, session, epoch, evidence):
    identity(session)
    c.active(rid)
    digest = hashlib.sha256(obj(evidence).encode()).hexdigest()

    def replay():
        row = c.db.execute("""
            SELECT detail FROM events WHERE round_id=? AND actor=? AND entity=? AND action='resource_restored'
              AND json_extract(detail,'$.epoch')=? AND json_extract(detail,'$.evidence_sha256')=?
            ORDER BY seq DESC LIMIT 1""", (rid, session, tid, epoch, digest)).fetchone()
        if row:
            return json.loads(row[0])

    receipt = replay()
    if receipt:
        return receipt
    try:
        plan = resource_plan(c, rid, tid, session, epoch)
        need(isinstance(evidence, dict) and evidence.get("resource_recovery") == plan["resource_recovery"],
             "wrong resource recovery plan or changed registry; obtain a fresh plan")
        prepared = validate_evidence(plan, evidence)
    except ProtocolError:
        # The same request may finish while this process reads the plan.
        receipt = replay()
        if receipt:
            return receipt
        raise
    pids = sorted(pid for pid, _, _ in prepared)
    with c.tx():
        c.active(rid)
        c.assert_session_open(rid, session)
        receipt = replay()
        if receipt:
            return receipt
        resource_hold(c, rid, tid, session, epoch)
        need(resource_registry_digest(c, rid, pids) == plan["resource_recovery"]["registry_digest"],
             "package registry changed during validation; obtain a fresh plan")
        need(all(dt.datetime.fromisoformat(art["expires_at"].replace("Z", "+00:00")) > now()
                 for _, package, _ in prepared for art in package["artifacts"]),
             "artifact expired during validation")
        c.write_verified_packages(rid, prepared)
        c.db.execute("""UPDATE tasks SET status='ready',owner=NULL,lease=0,stage='resource_restored',reason=NULL
                        WHERE round_id=? AND id=?""", (rid, tid))
        receipt = {"status": "resource_restored", "task_id": tid, "epoch": epoch,
                   "package_ids": pids, "evidence_sha256": digest}
        c.event(rid, session, "resource_restored", tid, receipt)
        return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=DB)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("init");p.add_argument("--round",required=True)
    sub.add_parser("state")
    p=sub.add_parser("handoff-queue",help="list prepared or preparing authors released by an operator retirement")
    p.add_argument("--round",required=True)
    p=sub.add_parser("archive-pending",help="list complete authors awaiting GitHub archival")
    p.add_argument("--round",required=True)
    p=sub.add_parser("archive-author",help="retry a complete author's verified archive as a registered coordinator")
    p.add_argument("--round",required=True)
    p.add_argument("--author",type=int,required=True)
    p.add_argument("--session",required=True)
    p=sub.add_parser("resource-queue",help="list idle tasks with a reported resource fault or expired registered Artifact")
    p.add_argument("--round",required=True)
    for cmd in ("resource-plan", "resource-restore"):
        p=sub.add_parser(cmd,help="verify or restore resources for one held task")
        p.add_argument("--round",required=True)
        p.add_argument("--task",required=True)
        p.add_argument("--session",required=True)
        p.add_argument("--epoch",type=int,required=True)
    p=sub.add_parser("review-queue",help="show held tasks, reviewed exclusions and exact pending pages")
    p.add_argument("--round",required=True)
    p=sub.add_parser("review-resolve",help="record the author coordinator's explicit human review decision")
    p.add_argument("--round",required=True)
    p.add_argument("--task",required=True)
    p.add_argument("--session",required=True)
    p.add_argument("--epoch",type=int,required=True)
    p.add_argument("--decision",choices=("clear","exclude"),required=True)
    p.add_argument("--reason",required=True)
    for name in ("requeue-package","dispatch-recovery"):
        p=sub.add_parser(name)
        p.add_argument("--round",required=True);p.add_argument("--session",required=True)
        p.add_argument("--author",type=int,required=True);p.add_argument("--epoch",type=int,required=True)
        p.add_argument("--task",help="held published task, if recovering an already published author")
        if name=="requeue-package":
            p.add_argument("--package",required=True);p.add_argument("--previous-request",required=True)
        else:
            p.add_argument("--request",required=True)
    for name in ("prepare","next-window","progress","dispatch","status","plan","publish","recover","renew","renew-session","defer","defer-window","retry-job","block"):
        p=sub.add_parser(name);p.add_argument("--round",required=True);p.add_argument("--session",required=name!="status")
        if name in ("prepare","dispatch","defer-window"):p.add_argument("--op",required=True)
        if name=="progress":
            scope=p.add_mutually_exclusive_group()
            scope.add_argument("--local-only",action="store_true",help="show leases and unfinished operations without polling GitHub")
            scope.add_argument("--recoverable",action="store_true",help="also find expired authors with complete existing Actions artifacts")
        if name=="next-window":p.add_argument("--slot",required=True,type=int)
        if name in ("prepare","next-window"):p.add_argument("--window",type=int,choices=range(COORDINATOR_WINDOW_MIN,COORDINATOR_WINDOW_MAX+1),default=COORDINATOR_WINDOW_DEFAULT,metavar="16..96",help="author scan window (default: 96)")
        if name=="retry-job":
            p.add_argument("--package",required=True)
            p.add_argument("--job",required=True,type=int)
        if name in ("plan","publish","recover","renew","defer","retry-job","block"):p.add_argument("--author",type=int,required=True)
        if name in ("plan","publish","renew","defer","retry-job","block"):p.add_argument("--epoch",type=int,required=True)
        if name in ("defer","defer-window","block"):p.add_argument("--reason",required=True)
        if name in ("defer","defer-window"):
            p.add_argument("--handoff",action="store_true",help="ordinary handoff, not shared resource wait")
        if name=="block":p.add_argument("--excluded",action="store_true")
    a=parser.parse_args();c=Core(a.db)
    try:
        setup(c)
        if getattr(a, "session", None) and a.command != "status":
            c.assert_session_open(a.round, a.session)
        if a.command=="init":r=init(c,a.round)
        elif a.command=="state":r=c.status()
        elif a.command=="handoff-queue":r=handoff_queue(c,a.round)
        elif a.command=="archive-pending":r=pending_archives(c,a.round)
        elif a.command=="archive-author":r=archive_complete_author(c,a.round,a.author,a.session)
        elif a.command=="resource-queue":r=resource_queue(c,a.round)
        elif a.command=="resource-plan":r=resource_plan(c,a.round,a.task,a.session,a.epoch)
        elif a.command=="resource-restore":r=restore_resource(c,a.round,a.task,a.session,a.epoch,json.load(sys.stdin))
        elif a.command=="review-queue":r=c.review_queue(a.round)
        elif a.command=="review-resolve":r=c.resolve_review(a.round,a.task,a.session,a.epoch,a.decision,a.reason)
        elif a.command=="next-window":r=next_window(c,a.round,a.session,a.slot,a.window)
        elif a.command=="progress":r=progress(c,a.round,a.session,a.local_only,a.recoverable)
        elif a.command=="renew-session":r=renew_session(c,a.round,a.session)
        elif a.command=="retry-job":r=retry_job(c,a.round,a.session,a.author,a.epoch,a.package,a.job)
        elif a.command=="requeue-package":r=requeue_package(c,a.round,a.session,a.author,a.epoch,a.package,a.previous_request,a.task)
        elif a.command=="dispatch-recovery":r=dispatch_recovery(c,a.round,a.session,a.author,a.epoch,a.request,a.task)
        elif a.command=="defer-window":r=defer_window(c,a.round,a.session,a.op,a.reason,kind="handoff" if a.handoff else "resource_wait")
        elif a.command=="defer":r=defer_author(c,a.round,a.session,a.author,a.epoch,a.reason,kind="handoff" if a.handoff else "resource_wait")
        elif a.command=="prepare":r=batch_plan(c,a.round,a.session,a.op,a.window)
        elif a.command=="dispatch":r=dispatch(c,a.round,a.session,a.op)
        elif a.command=="status":r=status(c,a.round,a.session)
        elif a.command=="plan":r=verification_plan(c,a.round,a.author,a.session,a.epoch)
        elif a.command=="publish":r=publish(c,a.round,a.author,a.session,a.epoch,json.load(sys.stdin))
        elif a.command=="recover":r={"epoch":recover_checked(c,a.round,a.author,a.session)}
        elif a.command=="renew":c.renew_author(a.round,a.author,a.session,a.epoch);r={"renewed":True}
        elif a.command=="block":c.block_author(a.round,a.author,a.session,a.epoch,a.reason,a.excluded);r={"blocked":True}
        print(obj(r))
    finally:c.close()

if __name__=="__main__":
    try:main()
    except (ProtocolError,ValueError,KeyError,AssertionError,sqlite3.Error,subprocess.SubprocessError) as e:
        print(obj({"status":"error","error":str(e)}),file=sys.stderr);sys.exit(1)
