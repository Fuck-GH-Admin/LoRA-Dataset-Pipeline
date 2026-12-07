#!/usr/bin/env python3
"""Sequential, resumable small-package cache. No task claims or publication."""
import argparse
import collections
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import time

from quark_package_export import QuarkBrowser, export_package, load_manifest, verify_file, verify_image_zip_archive, ExportError

ROOT=Path("/srv/lora-dataset-pipeline")
SOURCE=ROOT/"source"
CACHE=ROOT/"resources/small-packages"
STATE=ROOT/"state/small-package-cache"
CLIENT=ROOT/"secrets/quark-client"
MANIFEST_SHA="1b0278c673440d25b2c760b9c4f89acf6f271f89706bd4b9a10fea934db5fef5"
SMALL_LIMIT=10_000_000
FREE_RESERVE=3*1024**3
CACHE_LIMIT=12_000_000_000

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def write_json(path,obj):
    temp=path.with_name(path.name+".tmp")
    temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    os.replace(temp,path)

class CachedBrowser(QuarkBrowser):
    """Reuse successful directory listings, not credentials or downloaded images."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.listings=collections.OrderedDict()
    def browse(self,fid):
        k=str(fid)
        if k in self.listings:
            self.listings.move_to_end(k)
            return self.listings[k]
        before=self.counter
        try:
            rows=super().browse(fid)
            self.listings[k]=rows
            while len(self.listings)>16:
                self.listings.popitem(last=False)
            return rows
        finally:
            if self.counter>before:
                d=self.work_dir/"browse"/f"dir-{self.counter:06d}"
                shutil.rmtree(d,ignore_errors=True)
    def invalidate(self):
        self.listings.clear()

def cached(p):
    d=CACHE/p["package_id"]
    archive=d/"archive"/p["archive_name"]
    report=d/"package.json"
    if not archive.is_file() or not report.is_file():
        return False
    try:
        r=json.loads(report.read_text())
        if r["status"]!="verified" or r["archive_sha256"]!=p["archive_sha256"] or r["verified_volumes"]!=p["volumes"]:
            return False
        verify_file(archive,p["archive_size"],p["archive_sha256"],"cached archive")
        return True
    except (OSError,ValueError,KeyError,ExportError):
        return False

def priority_ids():
    db=sqlite3.connect("file:"+str(ROOT/"state/coordination.sqlite3")+"?mode=ro",uri=True)
    order={}
    try:
        row=db.execute("select id from rounds where active=1").fetchone()
        if row:
            for scope,stat in db.execute("select scope,status from authors where round_id=?",(row[0],)):
                if stat in ("preparing","ready"):
                    for pid in json.loads(scope)["package_ids"]:
                        order[pid]=0 if stat=="preparing" else 1
        retained={row[0] for row in db.execute("select author_id from retained")}
        return order,retained
    finally:
        db.close()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--limit",type=int,default=0,help="Smoke test only: limit new package attempts")
    ap.add_argument("--max-hours",type=float,default=10)
    args=ap.parse_args()
    os.umask(0o077)
    CACHE.mkdir(mode=0o700,parents=True,exist_ok=True)
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    config=CLIENT/"deepseek/config.json"
    assert config.is_file() and config.stat().st_mode&0o077==0,"missing or insecure private configuration"
    mp=SOURCE/"metadata/package-manifest.jsonl"
    with mp.open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==MANIFEST_SHA,"Manifest changed"
    packages=load_manifest(mp)
    priorities,retained=priority_ids()
    selected=sorted((p for p in packages.values() if p["asset_type"]=="image_zip" and p["archive_size"]<SMALL_LIMIT and int(p["author_id"]) not in retained),
                    key=lambda p:(priorities.get(p["package_id"],2),p["archive_size"],p["package_id"]))
    with (STATE/"run.lock").open("a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("another cache process is active")
        started=time.monotonic()
        status={"state":"scanning","started_at":now(),"selected_packages":len(selected),
                "selected_bytes":sum(p["archive_size"] for p in selected),"cached_packages":0,
                "cached_bytes":0,"attempts":0,"failed_packages":0,
                "disk_free_reserve_bytes":FREE_RESERVE,"cache_limit_bytes":CACHE_LIMIT}
        def progress(**extra):
            status.update(extra,updated_at=now())
            status["free_bytes"]=shutil.disk_usage(CACHE).free
            write_json(STATE/"status.json",status)
        progress()
        ready=[];pending=[]
        for p in selected:
            if cached(p):ready.append(p)
            else:pending.append(p)
        status.update(cached_packages=len(ready),cached_bytes=sum(p["archive_size"] for p in ready))
        progress(state="running",pending_packages=len(pending))
        print(json.dumps(status),flush=True)
        env=os.environ.copy()
        env.update(DSH_HOME=str(STATE/"dsh"),DSH_SESSION_ID="quark-small-package-cache",NO_PROXY="*",no_proxy="*",QK_E2E_ACTIVE="1",QK_E2E_WPK="0")
        Path(env["DSH_HOME"]).mkdir(mode=0o700,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fetch-",dir=STATE) as scratch:
            work=Path(scratch)
            browser=CachedBrowser(CLIENT/"scripts/quark-drive.cjs",work,env)
            failed={}
            consecutive=0
            reason=None
            attempts=collections.Counter()
            # One additional pass over failures; successful caches never re-download.
            queue=collections.deque(pending)
            while queue:
                if args.limit and status["attempts"]>=args.limit:
                    reason="smoke_limit";break
                if time.monotonic()-started>=args.max_hours*3600:
                    reason="runtime_limit";break
                p=queue.popleft(); pid=p["package_id"]; size=p["archive_size"]
                if shutil.disk_usage(CACHE).free<FREE_RESERVE+size*3 or status["cached_bytes"]+size>CACHE_LIMIT:
                    reason="disk_budget";break
                target=CACHE/pid
                if target.exists():
                    # Preserve unexpected existing files rather than overwrite them.
                    if not cached(p):
                        failed[pid]="existing cache failed integrity check"
                        continue
                status["attempts"]+=1
                attempts[pid]+=1
                progress(current_package=pid,pending_packages=len(queue)+1,failed_packages=len(failed))
                try:
                    if target.exists():
                        assert cached(p)
                    else:
                        # Use one same-filesystem staging area; remove temporary volumes after verification.
                        staging=work/"payload"
                        if staging.exists():shutil.rmtree(staging)
                        report=export_package(p,browser,staging,work,env)
                        assert report["status"]=="verified"
                        src=staging/"packages"/pid
                        assert not target.exists()
                        os.replace(src,target)
                    status["cached_packages"]+=1
                    status["cached_bytes"]+=size
                    failed.pop(pid,None)
                    consecutive=0
                    print(json.dumps({"status":"cached","package_id":pid,"bytes":size,"cached_packages":status["cached_packages"]},ensure_ascii=False),flush=True)
                except (OSError,ValueError,ExportError,AssertionError) as e:
                    # Keep output private and report only exception category / known transient code.
                    msg=str(e)
                    code=next((c for c in ("1007","53000","429") if c in msg),"other")
                    failed[pid]=type(e).__name__+":"+code
                    consecutive+=1
                    browser.invalidate()
                    with (STATE/"failures.jsonl").open("a",encoding="utf-8") as f:
                        f.write(json.dumps({"at":now(),"package_id":pid,"attempt":attempts[pid],"error":failed[pid]})+"\n")
                    if attempts[pid]<2 and not args.limit:
                        queue.append(p)
                    if consecutive>=5:
                        progress(state="cooldown",consecutive_failures=consecutive)
                        time.sleep(120)
                        browser.invalidate()
                        if consecutive>=10:
                            reason="persistent_retrieval_failures";break
                finally:
                    shutil.rmtree(work/"volumes"/pid,ignore_errors=True)
                    shutil.rmtree(work/"payload",ignore_errors=True)
                progress(state="running",current_package=None,pending_packages=len(queue),failed_packages=len(failed),consecutive_failures=consecutive)
                time.sleep(0.5)
            remaining=len(selected)-status["cached_packages"]
            progress(state="complete" if remaining==0 else "stopped",stop_reason=reason or "failed_packages",
                     current_package=None,pending_packages=remaining,failed_packages=len(failed),finished_at=now())
            write_json(STATE/"last-failures.json",failed)
            print(json.dumps(status),flush=True)
            return 0 if remaining==0 or (args.limit and status["cached_packages"]>len(ready)) else 1

if __name__=="__main__":
    sys.exit(main())
