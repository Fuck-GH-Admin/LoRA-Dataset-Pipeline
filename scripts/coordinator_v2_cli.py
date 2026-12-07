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
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlencode

from coordination_v2 import Core, DB, SOURCE, SOURCE_COMMIT, RAW_RUN, VOCAB, ROOT, ProtocolError, obj, sha, identity, scope_keys, COORDINATOR_WINDOW_DEFAULT, COORDINATOR_WINDOW_MIN, COORDINATOR_WINDOW_MAX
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

def gh(path, method="GET", body=None, missing=False):
    args = ["gh", "api", "--method", method]
    if body is not None:
        args += ["--input", "-"]
    p = subprocess.run(args + [f"repos/{REPO}/{path}"], input=obj(body).encode() if body is not None else None,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
    if p.returncode:
        if missing and b"HTTP 404" in p.stderr:
            return None
        raise ProtocolError("GitHub API " + method + " " + path.split("?")[0] + ": " + p.stderr.decode(errors="replace")[:300])
    return json.loads(p.stdout) if p.stdout.strip() else None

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

def batch_plan(c,rid,session,op,window):
    identity(session);identity(op)
    c.active(rid)
    prior=c.db.execute("SELECT result FROM coordinator_plans WHERE round_id=? AND session=? AND op_id=?",
                       (rid,session,op)).fetchone()
    if prior:
        return json.loads(prior[0])
    rows=manifest(c.source); pkgs={p["package_id"]:p for p in rows}
    catalog=jsonl(c.source/"metadata/author-index.jsonl")
    reservations=c.reserve(rid,session,op,catalog,window)
    pending=[]
    for e in reservations:
        a=c.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?",(rid,e["author_id"])).fetchone()
        if a["status"] in ("excluded","blocked"):
            continue
        c.owned_author(rid,e["author_id"],session,e["epoch"])
        pending.append(e)
    wanted={k for e in pending for t in c.task_rows(rid,e["author_id"]) for k in scope_keys(json.loads(t["scope"]))}
    found={}
    rawroot=c.source/"tags/raw"/RAW_RUN
    run=json.loads((rawroot/"run-manifest.json").read_text())
    if wanted:
        for sh in run["shards"]:
            f=rawroot/sh["path"]
            need(sha(f)==sh["sha256"],"raw shard digest mismatch")
            for line in f.open(encoding="utf-8"):
                r=json.loads(line)
                k=(r["work_id"],r["page"])
                if k in wanted:
                    need(k not in found,"duplicate raw page")
                    found[k]=r
    good=[]; skipped=[]
    for e in reservations:
        aid=e["author_id"]
        a=c.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?",(rid,aid)).fetchone()
        if a["status"] in ("blocked","excluded"):
            skipped.append({"author_id":aid,"status":a["status"],"reason":a["reason"]})
            continue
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
                 "raw_rows":len(rr),"raw_shards_verified":len(run["shards"]),"manifest_sha256":MANIFEST_SHA,
                 "raw_run":RAW_RUN,"vocabulary_version":VOCAB}
            items.append((t["id"],pre,{"scope":s,"raw":rr,"metadata":metadata}))
        if reason:
            c.block_author(rid,aid,session,e["epoch"],reason,exclude)
            skipped.append({"author_id":aid,"status":"excluded" if exclude else "blocked","reason":reason})
            continue
        with c.tx():
            c.owned_author(rid,aid,session,e["epoch"])
            for tid,pre,payload in items:
                c.db.execute("INSERT OR REPLACE INTO preflight VALUES(?,?)",(tid,obj(pre)))
                c.db.execute("INSERT OR REPLACE INTO task_inputs VALUES(?,?)",(tid,obj(payload)))
            c.event(rid,session,"preflight",aid,{"tasks":len(items),"pages":e["pages"]})
        good.append(e)
    # Group by transfer size, not by fixed execution slots. The volume matrix limit is 256.
    batches=[]
    for mode in ("package_artifact","volume_artifacts"):
        ids=sorted({p for e in good for p in e["package_ids"]
                    if ("package_artifact" if pkgs[p]["archive_size"]<=ORDINARY_LIMIT else "volume_artifacts")==mode})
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
    with c.tx():
        c.active(rid)
        for e in good:c.owned_author(rid,e["author_id"],session,e["epoch"])
        for b in requests:
            c.db.execute("INSERT INTO coordinator_requests VALUES(?,?,?,?,?,NULL)",(b["request_id"],rid,session,op,obj(b)))
            for p in b["package_ids"]:
                c.db.execute("INSERT INTO coordinator_package_requests VALUES(?,?,?)",(rid,p,b["request_id"]))
        c.db.execute("INSERT INTO coordinator_plans VALUES(?,?,?,?)",(rid,session,op,obj(result)))
    return result

def dispatch(c,rid,session,op):
    c.active(rid);identity(session);identity(op)
    need(c.db.execute("SELECT 1 FROM coordinator_plans WHERE round_id=? AND session=? AND op_id=?",(rid,session,op)).fetchone(),"prepare this op first")
    rows=list(c.db.execute("SELECT * FROM coordinator_requests WHERE round_id=? AND session=? AND op_id=? ORDER BY request_id",(rid,session,op)))
    result=[]
    for row in rows:
        qid=row["request_id"];b=json.loads(row["body"]); data=(obj(b)+"\n").encode()
        path="tasks/retrieval-requests/"+qid+".json"
        # Serialize only short Git writes. The Actions themselves run independently.
        with (ROOT/"state/github-dispatch.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            r=gh("contents/"+path+"?ref=main",missing=True)
            if r is None:
                need(row["commit_sha"] is None,"previously dispatched request disappeared; no redispatch")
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
            need(row["commit_sha"] in (None,commit),"request commit changed")
        with c.tx():
            c.active(rid)
            c.db.execute("UPDATE coordinator_requests SET commit_sha=? WHERE request_id=?",(commit,qid))
            c.event(rid,session,"dispatch",qid,{"commit":commit})
        result.append({"request_id":qid,"commit":commit,"packages":len(b["package_ids"]),"delivery_mode":b["delivery_mode"]})
    return result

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
    qrows=list(c.db.execute("SELECT * FROM coordinator_requests WHERE round_id=?"+(" AND session=?" if session else ""),args))
    return {"state":c.status(),"authors":[dict(a) for a in arows],"requests":[
        {"request_id":q["request_id"],"commit":q["commit_sha"],"delivery_mode":json.loads(q["body"])["delivery_mode"],**runs_for(q)} for q in qrows]}

def verification_plan(c,rid,aid,session,epoch):
    c.owned_author(rid,aid,session,epoch)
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
    pkgs={p["package_id"]:p for p in manifest(c.source) if p["package_id"] in package_ids}
    out=[];cache={}
    for pid in sorted(package_ids):
        q=c.db.execute("""SELECT q.* FROM coordinator_requests q JOIN coordinator_package_requests p ON p.request_id=q.request_id
                          WHERE p.round_id=? AND p.package_id=?""",(rid,pid)).fetchone()
        need(q is not None,"missing resource request")
        if q["request_id"] not in cache:cache[q["request_id"]]=runs_for(q)
        r=cache[q["request_id"]];mode=json.loads(q["body"])["delivery_mode"];p=pkgs[pid]
        names=([f"quark-package-{pid}-{r['run_id']}"] if mode=="package_artifact" else
               [f"quark-volume-{pid}-{v['number']}-{r['run_id']}" for v in p["volumes"]])
        artifacts=[]
        for n in names:
            hit=[a for a in r["artifacts"] if a["name"]==n and not a["expired"] and a["sha256"]
                 and dt.datetime.fromisoformat(a["expires_at"].replace("Z","+00:00"))>now()]
            if len(hit)==1:artifacts.append(hit[0])
        keys={(w["work_id"],pg["page"]) for w in p["works"] for pg in w["pages"]}
        need(keys<=expected.keys(),"package contains undeclared author pages")
        out.append({"package":p,"expected_pages":[expected[k] for k in sorted(keys)],"mode":mode,
                    "request_id":q["request_id"],"run_id":r["run_id"],"run_status":r["status"],"run_conclusion":r.get("conclusion"),
                    "artifact_set_complete":len(artifacts)==len(names),"artifacts":artifacts})
    return {"round_id":rid,"author_id":aid,"session":session,"epoch":epoch,"manifest_sha256":MANIFEST_SHA,"packages":out}

def publish(c,rid,aid,session,epoch,evidence):
    a=c.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?",(rid,aid)).fetchone()
    if a and a["status"]=="ready":
        need(a["owner"]==session and a["epoch"]==epoch,"owner mismatch")
        return {"author_id":aid,"status":"ready","idempotent":True}
    plan=verification_plan(c,rid,aid,session,epoch)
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
    with c.tx():
        c.owned_author(rid,aid,session,epoch)
        for pid,e,pages in prepared:
            c.db.execute("INSERT OR REPLACE INTO verified_packages VALUES(?,?,?)",(rid,pid,obj(e)))
            for v in pages:
                c.db.execute("INSERT OR REPLACE INTO verified_pages VALUES(?,?,?,?,?,?)",
                             (rid,v["work_id"],v["page"],v["sha256"],pid,"github-artifact:"+str(e["artifacts"][0]["id"])+"#"+v["filename"]))
        c.event(rid,session,"resource_verified",aid,{"packages":len(prepared)})
    c.publish(rid,aid,session,epoch)
    return {"author_id":aid,"status":"ready","task_ids":[t["id"] for t in c.task_rows(rid,aid)],"pages":sum(len(x[2]) for x in prepared)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=DB)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("init");p.add_argument("--round",required=True)
    sub.add_parser("state")
    for name in ("prepare","dispatch","status","plan","publish","recover","renew","block"):
        p=sub.add_parser(name);p.add_argument("--round",required=True);p.add_argument("--session",required=name!="status")
        if name in ("prepare","dispatch"):p.add_argument("--op",required=True)
        if name=="prepare":p.add_argument("--window",type=int,choices=range(COORDINATOR_WINDOW_MIN,COORDINATOR_WINDOW_MAX+1),default=COORDINATOR_WINDOW_DEFAULT,metavar="16..96",help="author scan window (default: 96)")
        if name in ("plan","publish","recover","renew","block"):p.add_argument("--author",type=int,required=True)
        if name in ("plan","publish","renew","block"):p.add_argument("--epoch",type=int,required=True)
        if name=="block":p.add_argument("--reason",required=True);p.add_argument("--excluded",action="store_true")
    a=parser.parse_args();c=Core(a.db)
    try:
        setup(c)
        if a.command=="init":r=init(c,a.round)
        elif a.command=="state":r=c.status()
        elif a.command=="prepare":r=batch_plan(c,a.round,a.session,a.op,a.window)
        elif a.command=="dispatch":r=dispatch(c,a.round,a.session,a.op)
        elif a.command=="status":r=status(c,a.round,a.session)
        elif a.command=="plan":r=verification_plan(c,a.round,a.author,a.session,a.epoch)
        elif a.command=="publish":r=publish(c,a.round,a.author,a.session,a.epoch,json.load(sys.stdin))
        elif a.command=="recover":r={"epoch":c.recover_author(a.round,a.author,a.session)}
        elif a.command=="renew":c.renew_author(a.round,a.author,a.session,a.epoch);r={"renewed":True}
        elif a.command=="block":c.block_author(a.round,a.author,a.session,a.epoch,a.reason,a.excluded);r={"blocked":True}
        print(obj(r))
    finally:c.close()

if __name__=="__main__":
    try:main()
    except (ProtocolError,ValueError,KeyError,AssertionError,subprocess.TimeoutExpired) as e:
        print(obj({"status":"error","error":str(e)}),file=sys.stderr);sys.exit(1)
