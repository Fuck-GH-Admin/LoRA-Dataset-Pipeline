#!/usr/bin/env python3
"""Production Worker entrypoint for single-task, bounded and continuous sessions."""
import argparse, datetime as dt, hashlib, json, re, sqlite3, subprocess, sys
from functools import cache
from pathlib import Path
from coordination_v2 import Core, DB, ROOT, VOCAB, LEASE, ProtocolError, obj, scope_keys, key
from coordinator_v2_cli import archive_complete_author, manifest, MANIFEST_SHA, need
from server_cache import SMALL_LIMIT as CACHE_LIMIT, cache_archive
import cache_transfer
sys.path.insert(0,str(Path(__file__).resolve().parent/"vocab"))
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

def resource_live(pid, evidence, include_server_cache, *, include_artifacts=True):
    if not evidence or evidence.get("mode") != "server_cache":
        return include_artifacts and artifact_live(evidence)
    if not include_server_cache:
        return False
    try:
        size = evidence["archive_bytes"]
        return (evidence["package_id"] == pid and evidence["artifacts"] == [] and evidence["run_id"] is None
                and type(size) is int and 0 < size < CACHE_LIMIT
                and re.fullmatch("[0-9a-f]{64}", evidence["archive_sha256"]) is not None
                and cache_archive(evidence).stat().st_size == size)
    except (KeyError, TypeError, ValueError, OSError):
        return False


# Eligibility uses only package identity and delivery records, without loading page evidence.
PACKAGE_SUMMARY = """json_object('mode',json_extract(evidence,'$.mode'),
                                 'package_id',json_extract(evidence,'$.package_id'),
                                 'archive_name',json_extract(evidence,'$.archive_name'),
                                 'archive_sha256',json_extract(evidence,'$.archive_sha256'),
                                 'archive_bytes',json_extract(evidence,'$.archive_bytes'),
                                 'run_id',json_extract(evidence,'$.run_id'),
                                 'artifacts',json_extract(evidence,'$.artifacts'))"""


def available_tasks(c, rid, include_server_cache):
    """Yield a task and its required delivery sources when every package is available."""
    c.active(rid)
    resources = {}
    for pid, summary in c.db.execute(
            f"SELECT package_id,{PACKAGE_SUMMARY} FROM verified_packages WHERE round_id=?", (rid,)):
        evidence = json.loads(summary)
        if resource_live(pid, evidence, include_server_cache):
            resources[pid] = "server-cache" if evidence["mode"] == "server_cache" else "artifact"
    tasks = c.db.execute("""SELECT t.id,json_extract(t.scope,'$.package_ids') FROM tasks t
                            JOIN authors a ON a.round_id=t.round_id AND a.author_id=t.author_id
                            WHERE t.round_id=? AND a.status='ready' AND t.stage IS NOT 'resource_unavailable'
                            AND (t.status='ready' OR (t.status IN ('claimed','running') AND t.lease<=?))""",
                         (rid, c.clock()))
    for tid, packages in tasks:
        modes = {resources.get(pid) for pid in json.loads(packages)}
        if modes and None not in modes:
            yield tid, modes


def candidates(c, rid, include_server_cache=False):
    return [tid for tid, _ in available_tasks(c, rid, include_server_cache)]


def claim_next(c, rid, session, slot, include_server_cache=False, *, include_artifacts=True):
    @cache
    def package_live(pid):
        row = c.db.execute(f"""SELECT {PACKAGE_SUMMARY} FROM verified_packages
                              WHERE round_id=? AND package_id=?""", (rid, pid)).fetchone()
        return resource_live(pid, json.loads(row[0]) if row else None, include_server_cache,
                             include_artifacts=include_artifacts)

    return c.claim_next(rid, session, slot, package_live=package_live)


def source_option(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--source", choices=("any", "server-cache", "artifact"), default="artifact",
                       help="accept tasks whose complete package set is accessible with this source")
    group.add_argument("--include-server-cache", dest="source", action="store_const", const="any",
                       help="accept both sources (alias for --source any)")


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
        need(resource_live(pid,e,True),"resource unavailable/expired; release with --resource-unavailable")
        p=packages[pid]
        need(e["archive_sha256"]==p["archive_sha256"] and e["archive_bytes"]==p["archive_size"],"registered archive identity mismatch")
        pages=[{k:v[k] for k in ("work_id","page","filename","sha256","bytes","width","height")} for v in e["pages"]]
        entry = {"package":p,"expected_pages":pages,"mode":e["mode"],"run_id":e["run_id"],"artifacts":e["artifacts"]}
        if e["mode"] == "server_cache":
            need(p["archive_name"] == e["archive_name"], "registered archive name mismatch")
            entry["cache_challenge"] = cache_transfer.challenge(rid, tid, session, epoch, pid, p["archive_sha256"])
        else:
            entry["artifact_set_complete"] = True
        out.append(entry)
    need(set(scope_keys(scope))<={(v["work_id"],v["page"]) for e in out for v in e["expected_pages"]},"resource page coverage mismatch")
    return {"round_id":rid,"author_id":t["author_id"],"task_id":tid,"scope":scope,"manifest_sha256":MANIFEST_SHA,"packages":out}


def _cache_bytes(package, size):
    need(type(size) is int and 0 < size < CACHE_LIMIT, "invalid cache archive size")
    with cache_archive(package).open("rb") as archive:
        data = archive.read(size + 1)
    need(len(data) == size and hashlib.sha256(data).hexdigest() == package["archive_sha256"],
         "cache archive size or SHA-256 changed")
    return data


def cache_read(c, rid, tid, session, epoch, pid):
    """Read only a registered small original assigned to a live production lease."""
    need(c.path.resolve() == DB.resolve(), "production cache transfer requires the production registry")
    c.assert_session_open(rid, session)
    t = task(c, rid, tid, session, epoch)
    need(pid in json.loads(t["scope"])["package_ids"], "package outside task scope")
    evidence = package_evidence(c, rid, pid)
    need(evidence and evidence.get("mode") == "server_cache" and resource_live(pid, evidence, True),
         "cache resource unavailable")
    size = evidence["archive_bytes"]
    data = _cache_bytes(evidence, size)
    # A takeover or registry replacement during I/O must invalidate this read.
    with c.snapshot():
        c.assert_session_open(rid, session)
        task(c, rid, tid, session, epoch)
        need(package_evidence(c, rid, pid) == evidence, "cache registration changed")
    return data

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
    need(isinstance(e,dict),"resource evidence must be an object")
    digest = hashlib.sha256(obj(e).encode()).hexdigest()
    def replay():
        row = c.db.execute("""SELECT json_extract(detail,'$.evidence_sha256') FROM events
            WHERE round_id=? AND actor=? AND action='worker_resource_verified' AND entity=?
              AND json_extract(detail,'$.epoch')=? LIMIT 1""", (rid,session,tid,epoch)).fetchone()
        if row:
            need(row[0] == digest, "conflicting resource verification for this lease")
        return bool(row)
    result = {"status":"resource_verified","task_id":tid,"epoch":epoch}
    # A lost success response must not reset a later stage or renew a lease.
    with c.tx():
        c.owned_task(rid,tid,session,epoch)
        if replay():
            return result
    p=plan(c,rid,tid,session,epoch)
    need(e.get("round_id")==rid and e.get("author_id")==p["author_id"] and e.get("manifest_sha256")==MANIFEST_SHA,"invalid evidence identity")
    need(len(e.get("packages",[]))==len(p["packages"]),"evidence package count")
    for x in p["packages"]:
        pkg=x["package"];pid=pkg["package_id"]
        ms=[v for v in e["packages"] if v["package_id"]==pid];need(len(ms)==1,"missing/duplicate package evidence");v=ms[0]
        outer_crc = None if x["mode"] == "server_cache" else True
        need(v["mode"]==x["mode"] and v["run_id"]==x["run_id"] and v["archive_sha256"]==pkg["archive_sha256"] and v["archive_bytes"]==pkg["archive_size"] and v["outer_crc"] is outer_crc and v["archive_crc"] is True and v["verified_volumes"]==pkg["volumes"],"archive evidence mismatch")
        if x["mode"] == "server_cache":
            data = _cache_bytes(pkg, pkg["archive_size"])
            proof = hashlib.sha256(bytes.fromhex(x["cache_challenge"]) + data).hexdigest()
            need(v.get("cache_proof") == proof, "missing or incorrect cache byte proof for this lease")
        need(sorted(v["artifacts"],key=lambda a:a["id"])==sorted(x["artifacts"],key=lambda a:a["id"]),"artifact identity mismatch")
        want={key(a):a for a in x["expected_pages"]}
        seen={}
        for a in v["pages"]:
            k=key(a);need(k not in seen and a.get("decode_ok") is True,"page evidence duplicate/decode failure")
            seen[k]={f:a[f] for f in ("work_id","page","filename","sha256","bytes","width","height")}
        need(seen==want,"page evidence mismatch")
    with c.tx():
        c.owned_task(rid,tid,session,epoch)
        if replay():
            return result
        for entry in p["packages"]:
            pkg = entry["package"]
            current = package_evidence(c,rid,pkg["package_id"])
            need(resource_live(pkg["package_id"], current, True) and current["mode"] == entry["mode"]
                 and current["archive_sha256"] == pkg["archive_sha256"] and current["archive_bytes"] == pkg["archive_size"]
                 and current["run_id"] == entry["run_id"] and current["artifacts"] == entry["artifacts"],
                 "resource registration changed; retrieve the current task plan")
        receipt = {"epoch":epoch,"evidence_sha256":digest}
        cache_packages = {entry["package"]["package_id"]: {"sha256": entry["package"]["archive_sha256"],
                          "bytes": entry["package"]["archive_size"]} for entry in p["packages"]
                          if entry["mode"] == "server_cache"}
        if cache_packages:
            receipt["cache_packages"] = cache_packages
        c.event(rid,session,"worker_resource_verified",tid,receipt)
        c.db.execute("UPDATE tasks SET status='running',stage='resource_verified',lease=? WHERE id=?",(c.clock()+LEASE,tid))
    return result

def has_verification(c,rid,tid,session,epoch):
    return bool(c.db.execute("SELECT 1 FROM events WHERE round_id=? AND actor=? AND action='worker_resource_verified' AND entity=? AND json_extract(detail,'$.epoch')=? LIMIT 1",(rid,session,tid,epoch)).fetchone())

def annotation_payload(c,rid,tid,session,epoch,payload,complete):
    """Expand optional concise pages using immutable identity fields only.
    All visual semantics, including the observed original image SHA, remain caller-supplied.
    """
    need(isinstance(payload,dict),"annotation payload must be an object")
    if "pages" not in payload:
        return payload
    need("records" not in payload and set(payload)<= {"pages","report"},"use pages or records, not both")
    t=task(c,rid,tid,session,epoch,submitted=True)
    fixed=c.active(rid)
    pages=payload["pages"]
    need(isinstance(pages,list),"pages list required")
    scope=scope_keys(json.loads(t["scope"]))
    records=[]
    for page in pages:
        need(isinstance(page,dict) and set(page)=={"work_id","page","image_sha256","refined","normalized_tags","search_tags_zh"},
             "concise page requires work_id,page,image_sha256,refined,normalized_tags,search_tags_zh")
        k=key(page);need(k in scope,"outside task scope")
        proof=c.db.execute("SELECT sha256 FROM verified_pages WHERE round_id=? AND work_id=? AND page=?",(rid,*k)).fetchone()
        need(proof and page["image_sha256"]==proof[0],"observed image SHA must match verified original")
        ident={"work_id":k[0],"page":k[1],"author_id":t["author_id"],"image_sha256":proof[0]}
        deterministic={**ident,"schema_version":"1.2","vocabulary_version":fixed["vocab"],"source_run_id":fixed["raw_run"]}
        refined=page["refined"];need(isinstance(refined,dict),"refined object required")
        need(all(k not in refined or refined[k]==v for k,v in deterministic.items()),"conflicting deterministic annotation field")
        records.append({"refined":{**refined,**deterministic},
                        "normalized":{**ident,"normalized_tags":page["normalized_tags"]},
                        "search_zh":{**ident,"search_tags_zh":page["search_tags_zh"]}})
    report=payload.get("report")
    if complete and report is None:
        # Deterministic coverage receipt, not a synthetic visual observation or quality claim.
        report="Task "+tid+"; submitted scope: "+str(len(scope))+" pages. Visual annotations are recorded in the three page outputs."
    return {"records":records,"report":report}


def checkpoint(c,rid,tid,session,epoch,payload,complete,*,validate_only=False):
    payload=annotation_payload(c,rid,tid,session,epoch,payload,complete)
    t=task(c,rid,tid,session,epoch,submitted=True)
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
            characters=r.get("characters")
            need(isinstance(characters,dict) and all(isinstance(ch,dict) for ch in characters.values()),
                 "characters must be an object of role objects")
            for ch in characters.values():
                tag=ch.get("canonical_tag")
                if tag:
                    m=lookup(tag);need(m.get("match")=="exact" and m.get("canonical")==tag and m["tag"]["category"]==4,"invalid character tag")
                for tag in ch.get("copyright_tags",[]):
                    m=lookup(tag);need(m.get("match")=="exact" and m.get("canonical")==tag and m["tag"]["category"]==3,"invalid copyright tag")
                    need(tag not in tags,"role-bound copyright must stay in characters")
            for caption in (r.get("caption",""),r.get("caption_zh","")):
                for ref in re.findall(r"\[([a-zA-Z0-9_]+)\|[^\]]+\]",caption):
                    ch=characters.get(ref,{})
                    need(ch.get("status")=="confirmed","unconfirmed caption role reference: "+ref)
                    need(ch.get("canonical_tag"),"dangling character reference: "+ref)
            need(isinstance(z.get("search_tags_zh"),list) and all(isinstance(x,str) for x in z["search_tags_zh"]),"invalid Chinese tags")
    finally:vocab.close()
    return c.save(rid,tid,session,epoch,records,complete,payload.get("report"),validate_only=validate_only)

def resume(c, rid, tid, session, epoch, *, keys_only=False):
    # Keep ownership, page keys and records in the same read snapshot during concurrent saves/takeovers.
    with c.snapshot():
        receipt = c.detail(task(c, rid, tid, session, epoch, submitted=True))
        if keys_only:
            return receipt
        rows = c.db.execute("SELECT refined,normalized,search_zh FROM outputs WHERE task_id=? ORDER BY work_id,page", (tid,))
        receipt["records"] = [{name: json.loads(row[name]) for name in row.keys()} for row in rows]
    return receipt


def archive(c, rid, tid, session, epoch):
    need(c.path.resolve() == DB.resolve(), "production archive disabled for test database")
    with c.tx():
        t = task(c, rid, tid, session, epoch, submitted=True)
        need(t["status"] == "submitted", "task not submitted")
        aid = t["author_id"]
        a = c.db.execute("SELECT status FROM authors WHERE round_id=? AND author_id=?", (rid, aid)).fetchone()
        if a["status"] not in ("complete", "archived"):
            c.mark_batch_archived(rid, session, tid, epoch)
            return {"status": "submitted_waiting_for_full_author", "author_id": aid}
    return archive_complete_author(c, rid, aid, session, (tid, epoch))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--db",type=Path,default=DB)
    sub=p.add_subparsers(dest="command",required=True)
    state = sub.add_parser("state")
    source_option(state)
    q=sub.add_parser("claim");q.add_argument("--round",required=True);q.add_argument("--session",required=True)
    q=sub.add_parser("claim-batch",help="claim or replay one numbered task in a bounded session")
    q.add_argument("--round",required=True)
    q.add_argument("--session",required=True)
    q.add_argument("--slot",type=int,required=True)
    q.add_argument("--max-new-pages", type=int, help="remaining page budget for a follow-up slot (0 closes after archive)")
    q=sub.add_parser("claim-next",help="claim or replay one numbered task in a continuous session")
    source_option(q)
    q.add_argument("--round",required=True)
    q.add_argument("--session",required=True)
    q.add_argument("--slot",type=int,required=True)
    q=sub.add_parser("session-state",help="read only this session's latest assignment and lease")
    q.add_argument("--round",required=True)
    q.add_argument("--session",required=True)
    for cmd in ("plan","inputs","resume","cache-read","cache-ack","resource-verified","heartbeat","checkpoint","submit","release","archive"):
        q=sub.add_parser(cmd);q.add_argument("--round",required=True);q.add_argument("--task",required=True);q.add_argument("--session",required=True);q.add_argument("--epoch",type=int,required=True)
        if cmd=="inputs":q.add_argument("--work",type=int)
        if cmd in ("cache-read", "cache-ack"):
            q.add_argument("--package", required=True)
        if cmd == "cache-read":
            q.add_argument("--temporary-output", required=True, action="store_true",
                           help="allow cache-ack to discard this full original's temporary tunnel stdout after verification")
        if cmd == "cache-ack":
            q.add_argument("--job", required=True, help="exact completed cache-read job ID")
            q.add_argument("--byte-proof", help="proof from receive_v2_cache.py for early acknowledgement")
        if cmd=="resume":
            q.add_argument("--keys-only", action="store_true", help="return task progress without the saved annotation bodies")
        if cmd=="heartbeat":q.add_argument("--stage",choices=["resource_download","visual_refinement","normalization"],required=True)
        if cmd=="release":
            q.add_argument("--reason",required=True)
            q.add_argument("--continue-session", action="store_true",
                           help="release a blocked task and allow the next slot in this claim-next session")
            disposition=q.add_mutually_exclusive_group()
            disposition.add_argument("--resource-unavailable",action="store_true")
            disposition.add_argument("--review-page",nargs=2,type=int,action="append",default=[],metavar=("WORK_ID","PAGE"))
    import worker_ops
    worker_ops.add_parsers(sub)
    a=p.parse_args();c=Core(a.db)
    try:
        if a.command in worker_ops.COMMANDS:
            result=worker_ops.dispatch(c,a)
            print(obj(result))
            if result["status"] != "ok":
                sys.exit(1)
            return
        if a.command not in ("state", "session-state", "cache-ack"):
            c.assert_session_open(a.round, a.session)
        if a.command=="state":
            with c.snapshot():
                r=c.status();rid=c.active_id()
                if rid:
                    chosen = {a.source} if a.source != "any" else {"artifact", "server-cache"}
                    sources = [modes for _, modes in available_tasks(c, rid, a.source != "artifact")]
                    r["source"] = a.source
                    r["claimable_tasks"] = sum(modes <= chosen for modes in sources)
                    r["claimable_artifact_tasks"] = sum(modes == {"artifact"} for modes in sources)
                    if a.source != "artifact":
                        r["claimable_server_cache_tasks"] = sum(modes == {"server-cache"} for modes in sources)
        elif a.command=="claim":
            r=c.claim(a.round,a.session,candidates(c,a.round)) or {"status":"empty"}
        elif a.command=="claim-batch":
            eligible=[] if a.max_new_pages == 0 else candidates(c,a.round)
            r=c.claim_batch(a.round,a.session,a.slot,eligible,a.max_new_pages)
        elif a.command=="claim-next":
            r=claim_next(c,a.round,a.session,a.slot,a.source != "artifact", include_artifacts=a.source != "server-cache")
        elif a.command=="session-state":
            with c.snapshot():
                r=c.session_state(a.round,a.session)
        else:
            rid,tid,session,epoch=a.round,a.task,a.session,a.epoch
            if a.command=="plan":r=plan(c,rid,tid,session,epoch)
            elif a.command=="cache-read":
                cache_transfer.send_temporary(lambda: cache_read(c,rid,tid,session,epoch,a.package),
                                              sys.stdout.buffer, c)
                return
            elif a.command=="cache-ack":
                r = cache_transfer.ack(c,rid,tid,session,epoch,a.package,a.job,a.byte_proof)
            elif a.command=="inputs":r=inputs(c,rid,tid,session,epoch,a.work)
            elif a.command=="resume":r=resume(c,rid,tid,session,epoch,keys_only=a.keys_only)
            elif a.command=="resource-verified":r=verified(c,rid,tid,session,epoch,read_input())
            elif a.command=="heartbeat":
                if a.stage!="resource_download":need(has_verification(c,rid,tid,session,epoch),"verification required")
                c.heartbeat(rid,tid,session,epoch,a.stage);r={"status":"running","stage":a.stage}
            elif a.command in ("checkpoint","submit"):r=checkpoint(c,rid,tid,session,epoch,read_input(),a.command=="submit")
            elif a.command=="release":
                r=c.release(rid,tid,session,epoch,a.reason,a.resource_unavailable,a.review_page,
                            continue_session=a.continue_session)
            elif a.command=="archive":r=archive(c,rid,tid,session,epoch)
        print(obj(r))
    finally:c.close()
if __name__=="__main__":
    try:main()
    except (ProtocolError,ValueError,KeyError,TypeError,OSError,AssertionError,sqlite3.Error,subprocess.SubprocessError) as e:
        print(obj({"status":"error","error":str(e)}),file=sys.stderr);sys.exit(1)
