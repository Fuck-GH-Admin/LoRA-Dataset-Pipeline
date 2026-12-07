#!/usr/bin/env python3
"""Production Worker entrypoint for single-task and sequential batch sessions."""
import argparse, datetime as dt, fcntl, hashlib, json, re, sqlite3, subprocess, sys
from pathlib import Path
from coordination_v2 import Core, DB, ROOT, VOCAB, SOURCE, ProtocolError, obj, scope_keys, key
from coordinator_v2_cli import gh, manifest, REPO, MANIFEST_SHA, need
sys.path.insert(0,str(SOURCE/"scripts/vocab"))
from query import open_vocab, resolve_one, version

def read_input():
    return json.load(sys.stdin)

def package_evidence(c,rid,pid):
    row=c.db.execute("SELECT evidence FROM verified_packages WHERE round_id=? AND package_id=?",(rid,pid)).fetchone()
    return json.loads(row[0]) if row else None

def artifact_live(e):
    try:
        return (e is not None and e["mode"] in ("package_artifact","volume_artifacts") and bool(e["artifacts"]) and
                all(not a.get("expired") and a.get("sha256") and dt.datetime.fromisoformat(a["expires_at"].replace("Z","+00:00"))>dt.datetime.now(dt.timezone.utc) for a in e["artifacts"]))
    except (KeyError,TypeError,ValueError):return False

def candidates(c,rid):
    c.active(rid)
    resources={p:json.loads(e) for p,e in c.db.execute("SELECT package_id,evidence FROM verified_packages WHERE round_id=?",(rid,))}
    out=[]
    for r in c.db.execute("""SELECT t.id,t.scope,t.stage FROM tasks t JOIN authors a ON a.round_id=t.round_id AND a.author_id=t.author_id
                            WHERE t.round_id=? AND a.status='ready' AND
                            (t.status='ready' OR (t.status IN ('claimed','running') AND t.lease<=?))""",(rid,c.clock())):
        if r["stage"]=="resource_unavailable":continue
        if all(artifact_live(resources.get(pid)) for pid in json.loads(r["scope"])["package_ids"]):out.append(r["id"])
    return out

def task(c,rid,tid,session,epoch,submitted=False):
    if submitted:
        c.active(rid)
        t=c.db.execute("SELECT * FROM tasks WHERE id=? AND round_id=?",(tid,rid)).fetchone()
        if t and t["status"]=="submitted" and t["owner"]==session and t["epoch"]==epoch:return t
    return c.owned_task(rid,tid,session,epoch)

def plan(c,rid,tid,session,epoch):
    t=task(c,rid,tid,session,epoch)
    scope=json.loads(t["scope"]);pids=set(scope["package_ids"])
    packages={p["package_id"]:p for p in manifest(c.source) if p["package_id"] in pids}
    out=[]
    for pid in sorted(pids):
        e=package_evidence(c,rid,pid)
        need(artifact_live(e),"resource unavailable/expired; release with --resource-unavailable")
        p=packages[pid]
        need(e["archive_sha256"]==p["archive_sha256"] and e["archive_bytes"]==p["archive_size"],"registered archive identity mismatch")
        pages=[{k:v[k] for k in ("work_id","page","filename","sha256","bytes","width","height")} for v in e["pages"]]
        out.append({"package":p,"expected_pages":pages,"mode":e["mode"],"run_id":e["run_id"],"artifact_set_complete":True,"artifacts":e["artifacts"]})
    need(set(scope_keys(scope))<={(v["work_id"],v["page"]) for e in out for v in e["expected_pages"]},"resource page coverage mismatch")
    return {"round_id":rid,"author_id":t["author_id"],"task_id":tid,"scope":scope,"manifest_sha256":MANIFEST_SHA,"packages":out}

def inputs(c,rid,tid,session,epoch,work=None):
    t=task(c,rid,tid,session,epoch)
    r=c.db.execute("SELECT payload FROM task_inputs WHERE task_id=?",(tid,)).fetchone()
    need(r is not None,"missing preflight inputs")
    x=json.loads(r[0])
    if work is not None:
        need(work in x["scope"]["work_ids"],"work outside scope")
        x["raw"]=[v for v in x["raw"] if v["work_id"]==work]
        x["metadata"]={str(work):x["metadata"][str(work)]}
    return x

def verified(c,rid,tid,session,epoch,e):
    p=plan(c,rid,tid,session,epoch)
    need(e.get("round_id")==rid and e.get("author_id")==p["author_id"] and e.get("manifest_sha256")==MANIFEST_SHA,"invalid evidence identity")
    need(len(e.get("packages",[]))==len(p["packages"]),"evidence package count")
    for x in p["packages"]:
        pkg=x["package"];pid=pkg["package_id"]
        ms=[v for v in e["packages"] if v["package_id"]==pid];need(len(ms)==1,"missing/duplicate package evidence");v=ms[0]
        need(v["mode"]==x["mode"] and v["run_id"]==x["run_id"] and v["archive_sha256"]==pkg["archive_sha256"] and v["archive_bytes"]==pkg["archive_size"] and v["outer_crc"] is True and v["archive_crc"] is True and v["verified_volumes"]==pkg["volumes"],"archive evidence mismatch")
        need(sorted(v["artifacts"],key=lambda a:a["id"])==sorted(x["artifacts"],key=lambda a:a["id"]),"artifact identity mismatch")
        want={key(a):a for a in x["expected_pages"]}
        seen={}
        for a in v["pages"]:
            k=key(a);need(k not in seen and a.get("decode_ok") is True,"page evidence duplicate/decode failure")
            seen[k]={f:a[f] for f in ("work_id","page","filename","sha256","bytes","width","height")}
        need(seen==want,"page evidence mismatch")
    with c.tx():
        c.owned_task(rid,tid,session,epoch)
        c.event(rid,session,"worker_resource_verified",tid,{"epoch":epoch,"evidence_sha256":hashlib.sha256(obj(e).encode()).hexdigest()})
        c.db.execute("UPDATE tasks SET status='running',stage='resource_verified',lease=? WHERE id=?",(c.clock()+10800,tid))
    return {"status":"resource_verified","task_id":tid,"epoch":epoch}

def has_verification(c,rid,tid,session,epoch):
    return bool(c.db.execute("SELECT 1 FROM events WHERE round_id=? AND actor=? AND action='worker_resource_verified' AND entity=? AND json_extract(detail,'$.epoch')=? LIMIT 1",(rid,session,tid,epoch)).fetchone())

def checkpoint(c,rid,tid,session,epoch,payload,complete):
    t=task(c,rid,tid,session,epoch,submitted=complete)
    need(has_verification(c,rid,tid,session,epoch),"independent resource verification required")
    records=payload.get("records");need(isinstance(records,list),"records list required")
    aid=t["author_id"]
    vocab=open_vocab(ROOT/"vocab/danbooru-vocab.sqlite")
    try:
        need(version(vocab)["version"]==VOCAB,"vocab version mismatch")
        memo={}
        def lookup(name):
            if name not in memo:memo[name]=resolve_one(vocab,name,True)
            return memo[name]
        for b in records:
            r,n,z=(b[f] for f in ("refined","normalized","search_zh"))
            for x in (r,n,z):
                need(x.get("author_id")==aid and x.get("image_sha256")==r.get("image_sha256"),"output identity mismatch")
                need(not x.get("test_only") and "simulat" not in str(x.get("annotation_status","")).lower(),"test-only output forbidden")
            need(r.get("source_run_id")=="pixiv-dual-20261203","raw run identity mismatch")
            need(type(r.get("watermark",{}).get("present")) is bool,"watermark.present must be boolean")
            tags=n.get("normalized_tags");need(isinstance(tags,list) and all(isinstance(x,str) and x for x in tags) and len(tags)==len(set(tags)),"invalid normalized tags")
            for name in tags:
                m=lookup(name);need(m.get("match")=="exact" and m.get("canonical")==name and m["tag"]["category"]!=4,"noncanonical or character training tag: "+name)
            for ch in r.get("characters",{}).values():
                tag=ch.get("canonical_tag")
                if tag:
                    m=lookup(tag);need(m.get("match")=="exact" and m.get("canonical")==tag and m["tag"]["category"]==4,"invalid character tag")
                for tag in ch.get("copyright_tags",[]):
                    m=lookup(tag);need(m.get("match")=="exact" and m.get("canonical")==tag and m["tag"]["category"]==3,"invalid copyright tag")
                    need(tag not in tags,"role-bound copyright must stay in characters")
            for caption in (r.get("caption",""),r.get("caption_zh","")):
                for ref in re.findall(r"\[([a-zA-Z0-9_]+)\|[^\]]+\]",caption):
                    need(r["characters"].get(ref,{}).get("status")=="confirmed","unconfirmed caption role reference")
            need(isinstance(z.get("search_tags_zh"),list) and all(isinstance(x,str) for x in z["search_tags_zh"]),"invalid Chinese tags")
    finally:vocab.close()
    return c.save(rid,tid,session,epoch,records,complete,payload.get("report"))

def release(c,rid,tid,session,epoch,reason,unavailable):
    # Same transaction as release, and stop another worker immediately reclaiming known-bad resources.
    with c.tx():
        c.owned_task(rid,tid,session,epoch)
        need(bool(reason.strip()),"reason required")
        c.db.execute("UPDATE tasks SET status='ready',owner=NULL,lease=0,stage=?,reason=? WHERE id=?",("resource_unavailable" if unavailable else "released",reason,tid))
        c.event(rid,session,"release",tid,{"reason":reason,"resource_unavailable":unavailable})
    return {"status":"released","task_id":tid,"resource_unavailable":unavailable}

def raw_remote(path,ref):
    return subprocess.check_output(["gh","api","-H","Accept: application/vnd.github.raw+json",f"repos/{REPO}/contents/{path}?ref={ref}"],timeout=45)

def archive(c,rid,tid,session,epoch):
    need(c.path.resolve()==DB.resolve(),"production archive disabled for test database")
    t=task(c,rid,tid,session,epoch,submitted=True)
    need(t["status"]=="submitted","task not submitted")
    aid=t["author_id"]
    a=c.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?",(rid,aid)).fetchone()
    if a["status"] not in ("complete","archived"):
        with c.tx():
            c.active(rid)
            c.mark_batch_archived(rid,session,tid,epoch)
        return {"status":"submitted_waiting_for_full_author","author_id":aid}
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
        parent=gh("git/ref/heads/main")["object"]["sha"]
        ledger=json.loads(raw_remote(regpath,parent));old=[v for v in ledger["submissions"] if v["author_id"]==aid]
        if old:
            need(len(old)==1 and old[0]["output_path"]==path and old[0].get("output_sha256")==hashes,"retained-author archive conflict")
        else:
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
        for k,v in hashes.items():
            need(hashlib.sha256(raw_remote(path+k,parent)).hexdigest()==v,"archive readback mismatch")
        hist=gh("commits?sha="+parent+"&path="+path+"task.json&per_page=1")
        need(bool(hist),"archive history missing")
        receipt=hist[0]["sha"]
    with c.tx():
        c.active(rid)
        c.db.execute("UPDATE authors SET status='archived' WHERE round_id=? AND author_id=? AND status IN ('complete','archived')",(rid,aid))
        c.db.execute("INSERT OR IGNORE INTO retained VALUES(?,?,?)",(aid,len(pages),obj({**entry,"result_commit":receipt})))
        c.event(rid,session,"archive",aid,{"commit":receipt,"path":path,"pages":len(pages)})
        c.mark_batch_archived(rid,session,tid,epoch)
    return {"status":"archived","author_id":aid,"pages":len(pages),"commit":receipt,"path":path}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--db",type=Path,default=DB)
    sub=p.add_subparsers(dest="command",required=True);sub.add_parser("state")
    q=sub.add_parser("claim");q.add_argument("--round",required=True);q.add_argument("--session",required=True)
    q=sub.add_parser("claim-batch",help="claim or replay one numbered task in a bounded session")
    q.add_argument("--round",required=True)
    q.add_argument("--session",required=True)
    q.add_argument("--slot",type=int,required=True)
    for cmd in ("plan","inputs","resume","resource-verified","heartbeat","checkpoint","submit","release","archive"):
        q=sub.add_parser(cmd);q.add_argument("--round",required=True);q.add_argument("--task",required=True);q.add_argument("--session",required=True);q.add_argument("--epoch",type=int,required=True)
        if cmd=="inputs":q.add_argument("--work",type=int)
        if cmd=="heartbeat":q.add_argument("--stage",choices=["resource_download","visual_refinement","normalization"],required=True)
        if cmd=="release":q.add_argument("--reason",required=True);q.add_argument("--resource-unavailable",action="store_true")
    a=p.parse_args();c=Core(a.db)
    try:
        if a.command=="state":
            r=c.status();rid=c.active_id()
            if rid:r["claimable_artifact_tasks"]=len(candidates(c,rid))
        elif a.command=="claim":
            r=c.claim(a.round,a.session,candidates(c,a.round)) or {"status":"empty"}
        elif a.command=="claim-batch":
            r=c.claim_batch(a.round,a.session,a.slot,candidates(c,a.round))
        else:
            rid,tid,session,epoch=a.round,a.task,a.session,a.epoch
            if a.command=="plan":r=plan(c,rid,tid,session,epoch)
            elif a.command=="inputs":r=inputs(c,rid,tid,session,epoch,a.work)
            elif a.command=="resume":
                t=task(c,rid,tid,session,epoch,submitted=True);r=c.detail(t)
                r["records"]=[{k:json.loads(x[k]) for k in ("refined","normalized","search_zh")} for x in c.db.execute("SELECT * FROM outputs WHERE task_id=? ORDER BY work_id,page",(tid,))]
            elif a.command=="resource-verified":r=verified(c,rid,tid,session,epoch,read_input())
            elif a.command=="heartbeat":
                if a.stage!="resource_download":need(has_verification(c,rid,tid,session,epoch),"verification required")
                c.heartbeat(rid,tid,session,epoch,a.stage);r={"status":"running","stage":a.stage}
            elif a.command in ("checkpoint","submit"):r=checkpoint(c,rid,tid,session,epoch,read_input(),a.command=="submit")
            elif a.command=="release":r=release(c,rid,tid,session,epoch,a.reason,a.resource_unavailable)
            elif a.command=="archive":r=archive(c,rid,tid,session,epoch)
        print(obj(r))
    finally:c.close()
if __name__=="__main__":
    try:main()
    except (ProtocolError,ValueError,KeyError,TypeError,AssertionError,sqlite3.Error,subprocess.SubprocessError) as e:
        print(obj({"status":"error","error":str(e)}),file=sys.stderr);sys.exit(1)
