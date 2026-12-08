#!/usr/bin/env python3
"""Isolated Worker throughput experiment. Never opens the production DB or GitHub."""
from __future__ import annotations
import argparse
from collections import Counter
from contextlib import ExitStack, closing
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
import zipfile

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "tests")]
from PIL import Image
import coordinator_v2_cli as coord
import worker_v2_cli as worker
import worker_cache_chat as chat
import cache_transfer as spool
from coordination_v2 import Core, ProtocolError, VOCAB, RAW_RUN, LEASE, obj
from test_coordination_v2 import author, bundle, RID
from verify_v2_artifact import verify_archive
import query

SESSION = "worker-throughput-fixture"
REPORT = "Synthetic workflow fixture; never production annotation."
CANDIDATES = ["scenery", "blue bg", "blue_background", "unmapped_fixture"]
FLAGS = ("claim_prepare", "ack_checkpoint", "delta_submit", "archive_next")
PRODUCTION_DB = Path("/srv/lora-dataset-pipeline/state/coordination.sqlite3")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def compact_bytes(x):
    return len(x) if isinstance(x, bytes) else len(obj(x).encode())


class LocalGit:
    """GitHub archive API shape, backed by real local Git objects/refs, no network."""
    registry = "tasks/registry/retained-submissions.json"

    def __init__(self, root):
        self.root = root
        root.mkdir()
        self.counts = Counter()
        self.fail_after_ref = False
        self.git("init", "-q", "--bare", "--initial-branch=main")
        tree = self.tree(None, [{"path": self.registry, "mode": "100644",
                                 "content": obj({"submissions": [], "submission_count": 0, "page_count": 0})}])
        commit = self.git("commit-tree", tree, "-m", "fixture initial registry")
        self.git("update-ref", "refs/heads/main", commit)

    def git(self, *args, data=None, binary=False):
        env = dict(os.environ, GIT_INDEX_FILE=str(self.root / "lab-index"))
        p = subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Fixture",
                            "-c", "user.email=fixture@example.invalid", *args], input=data,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, env=env)
        return p.stdout if binary else p.stdout.decode().strip()

    def head(self):
        return self.git("rev-parse", "refs/heads/main")

    def tree(self, base, changes):
        self.git("read-tree", base if base else "--empty")
        for change in changes:
            blob = self.git("hash-object", "-w", "--stdin", data=change["content"].encode())
            self.git("update-index", "--add", "--cacheinfo",
                     change["mode"], blob, change["path"])
        return self.git("write-tree")

    def raw(self, path, ref):
        self.counts["readback"] += 1
        return self.git("show", ref + ":" + path, binary=True)

    def api(self, path, method="GET", body=None, missing=False, **kw):
        self.counts[method] += 1
        if method == "GET" and path == "git/ref/heads/main":
            return {"object": {"sha": self.head()}}
        if method == "GET" and path.startswith("git/commits/"):
            return {"tree": {"sha": self.git("rev-parse", path.rsplit("/", 1)[-1] + "^{tree}")}}
        if method == "GET" and path.startswith("contents/"):
            assert missing and "?ref=" in path
            name, ref = path.removeprefix("contents/").split("?ref=", 1)
            try:
                self.git("cat-file", "-e", ref + ":" + name)
                return {"exists": True}
            except subprocess.CalledProcessError:
                return None
        if method == "POST" and path == "git/trees":
            return {"sha": self.tree(body["base_tree"], body["tree"])}
        if method == "POST" and path == "git/commits":
            return {"sha": self.git("commit-tree", body["tree"], "-p", body["parents"][0],
                                    "-m", body["message"])}
        if method == "PATCH" and path == "git/refs/heads/main":
            assert body["force"] is False
            old = self.head()
            self.git("merge-base", "--is-ancestor", old, body["sha"])
            self.git("update-ref", "refs/heads/main", body["sha"], old)
            if self.fail_after_ref:
                self.fail_after_ref = False
                raise TimeoutError("fixture: remote ref updated, response lost")
            return {"object": {"sha": body["sha"]}}
        if method == "GET" and path.startswith("commits?"):
            from urllib.parse import parse_qs
            q = parse_qs(path.split("?", 1)[1])
            receipt = self.git("log", "-1", "--format=%H", q["sha"][0], "--", q["path"][0])
            return [{"sha": receipt}] if receipt else []
        raise AssertionError(("unexpected local API", path, method))


def make_vocab(path):
    path.parent.mkdir(parents=True)
    with sqlite3.connect(path) as db:
        db.executescript(f"""
          PRAGMA application_id={query.APP_ID}; PRAGMA user_version={query.SCHEMA_VERSION};
          CREATE TABLE vocab_metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
          CREATE TABLE tags(id INTEGER,name TEXT PRIMARY KEY,category INTEGER,post_count INTEGER,is_deprecated INTEGER,source TEXT);
          CREATE TABLE tag_aliases(id INTEGER,antecedent_name TEXT,consequent_name TEXT,status TEXT,source TEXT);
        """)
        db.execute("INSERT INTO vocab_metadata VALUES('version',?)", (json.dumps(VOCAB),))
        db.executemany("INSERT INTO tags VALUES(?,?,?,?,?,?)",
                       [(1,"scenery",0,100,0,"fixture"), (2,"blue_background",0,80,0,"fixture")])
        db.execute("INSERT INTO tag_aliases VALUES(1,'blue_bg','blue_background','active','api')")


class Lab:
    def __init__(self):
        self.stack = ExitStack()

    def __enter__(self):
        try:
            self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix="worker-throughput-")))
            self.db_path = self.root / "fixture.sqlite3"
            assert self.db_path.resolve() != PRODUCTION_DB.resolve()
            self.source = self.root / "source"
            self.source.mkdir()
            (self.root / "state").mkdir()
            self.c = Core(self.db_path, self.source)
            self.stack.callback(self.c.close)
            coord.setup(self.c)
            self.c.open_round(RID, worker.MANIFEST_SHA, "f"*40, [])
            self.git = LocalGit(self.root / "git-remote")
            self.vocab_path = self.root / "vocab" / "danbooru-vocab.sqlite"
            make_vocab(self.vocab_path)
            self.packages, self.cache, self.images = [], {}, {}
            self.tunnel = self.root / "tunnel"
            self.tunnel.mkdir()
            self.tunnel_db = sqlite3.connect(self.tunnel / "state.sqlite3")
            self.stack.callback(self.tunnel_db.close)
            self.tunnel_db.execute("CREATE TABLE plans(id PRIMARY KEY,payload,digest,state,exit_code,stdout_bytes,stdout_dropped,expires)")
            self.jobs = 0
            self.records = []
            self.observed = {}
            self.acknowledged = set()
            # All patched production-bound endpoints are strictly scoped to this fixture.
            for module, fields in [
                (worker, {"DB": self.db_path, "ROOT": self.root,
                          "manifest": lambda source: self.packages,
                          "cache_archive": lambda p: self.cache[p["package_id"]]}),
                (coord, {"DB": self.db_path, "ROOT": self.root,
                         "gh": self.git.api, "raw_remote": self.git.raw}),
                (spool, {"DB": self.db_path, "SOURCE": self.source,
                         "TUNNEL_STATE": self.tunnel,
                         "cache_archive": lambda p: self.cache[p["package_id"]]}),
            ]:
                for name, value in fields.items():
                    self.stack.enter_context(patch.object(module, name, value))
            # Only the disposable spool capacity check is mocked: never reap real jobs.
            self.stack.enter_context(patch.object(spool, "reclaim_if_needed", return_value=False))
            self._publish_fixture()
            self.zero = time.perf_counter()
            return self
        except BaseException:
            self.stack.close()
            raise

    def __exit__(self, *args):
        return self.stack.__exit__(*args)

    def _publish_fixture(self):
        catalog = [author(1, (1,)), author(2, (2,))]
        reservations = self.c.reserve(RID, "coordinator-fixture", "window-1", catalog, 16)
        assert len(reservations) == 2
        for a in catalog:
            aid = a["author_id"]
            pid, = a["package_ids"]
            members, expected, works = {}, [], []
            for w in a["works"]:
                pages = []
                for p in w["page_numbers"]:
                    wid = w["work_id"]
                    name = f"{wid}_p{p}.png"
                    b = io.BytesIO()
                    Image.new("RGB", (40, 30), (aid*40, p*60, 160)).save(b, format="PNG")
                    data = b.getvalue()
                    members[name] = self.images[(wid,p)] = data
                    pages.append({"page":p,"path":name,"filename":name})
                    expected.append({"work_id":wid,"page":p,"filename":name,"bytes":len(data),
                                     "sha256":sha(data),"width":40,"height":30})
                works.append({"work_id":w["work_id"],"pages":pages})
            archive = self.root / f"{pid}.zip"
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
                for name, data in members.items():
                    z.writestr(name, data)
            raw = archive.read_bytes()
            pkg = {"package_id":pid,"archive_name":"original.zip","archive_sha256":sha(raw),
                   "archive_size":len(raw),"volumes":[{"number":1,"file":"volume.1","size":len(raw),"sha256":sha(raw)}],
                   "works":works}
            self.packages.append(pkg)
            self.cache[pid] = archive
            entry = {"package":pkg,"mode":"server_cache","run_id":None,"artifacts":[],"expected_pages":expected}
            evidence = verify_archive(entry, archive)
            evidence["archive_name"] = pkg["archive_name"]
            row = next(r for r in reservations if r["author_id"] == aid)
            tid, = row["task_ids"]
            scope = json.loads(self.c.task_rows(RID, aid)[0]["scope"])
            self.c.db.execute("INSERT INTO preflight VALUES(?,?)",(tid,obj({"status":"pass","static_pages":len(expected)})))
            inputs = {"scope":scope, "raw":[{**p,"predictions":{"pixai_v1":{"status":"ok"},"camie_v2":{"status":"ok"}}}
                                            for p in expected],
                      "metadata":{str(w["work_id"]):{"Title":"Synthetic test","Tags":["scenery"]} for w in works}}
            self.c.db.execute("INSERT INTO task_inputs VALUES(?,?)",(tid,obj(inputs)))
            assert self.c.publish(RID, aid, "coordinator-fixture", row["epoch"], [(pid,evidence,expected)]) == "ready"

    def args(self, claim, session=SESSION):
        return self.c, RID, claim["id"], session, claim["epoch"]

    def claim(self, slot, session=SESSION):
        return worker.claim_next(self.c, RID, session, slot, True, include_artifacts=False)

    def prepare(self, claim):
        args = self.args(claim)
        resumed = worker.resume(*args, keys_only=True)
        plan = worker.plan(*args)
        inputs = worker.inputs(*args)
        if not worker.has_verification(*args):
            verified = chat.verify_lease(*args)
            self.c.heartbeat(*args[1:], "visual_refinement")
        else:
            verified = {"status":"resource_verified","task_id":claim["id"],"epoch":claim["epoch"]}
        return {"claim":claim,"resume":resumed,"plan":plan,"inputs":inputs,"verification":verified}

    def claim_prepare(self, slot):
        claim = self.claim(slot)
        return {"claim":claim} if "id" not in claim else self.prepare(claim)

    def view(self, claim, key):
        args = self.args(claim)
        out = io.BytesIO()
        chat.view(*args, *key, None, out)
        data = out.getvalue()
        self.jobs += 1
        job = f"{self.jobs:032x}"
        cmd = (f"{spool.VIEW_PREFIX} --round {RID} --task {claim['id']} --session {SESSION} "
               f"--epoch {claim['epoch']} --work {key[0]} --page {key[1]} --temporary-output")
        st = self.source.stat()
        payload = json.dumps({"id":job,"command":cmd,"cwd":str(self.source),"cwd_device":st.st_dev,
                              "cwd_inode":st.st_ino,"effective_uid":0,"input":None})
        with self.tunnel_db:
            self.tunnel_db.execute("INSERT INTO plans VALUES(?,?,?,?,0,?,0,0)",
                                   (job,payload,sha(payload.encode()),"finished",len(data)))
        directory = self.tunnel / "jobs" / job
        directory.mkdir(parents=True)
        (directory / "stdout").write_bytes(data)
        return {"job_id":job,"bytes":len(data),"key":key}

    def receive_image(self, view):
        # Simulated model image delivery: read actual rendered fixture bytes; no image inference.
        data = (self.tunnel / "jobs" / view["job_id"] / "stdout").read_bytes()
        assert data == self.images[tuple(view["key"])]
        self.observed[tuple(view["key"])] = sha(data)
        return data

    def ack(self, claim, view):
        result = chat.ack_view(*self.args(claim), view["job_id"])
        assert result["status"] == "view_output_released"
        self.acknowledged.add(view["job_id"])
        return result

    def normalize(self, candidates=CANDIDATES):
        with closing(query.open_vocab(self.vocab_path)) as db:
            return query.resolve(db, candidates)

    def annotation(self, claim, key, result):
        assert tuple(key) in self.observed
        b = bundle(claim["author_id"], *key)
        for row in b.values():
            row["image_sha256"] = self.observed[tuple(key)]
        b["refined"].update(source_run_id=RAW_RUN, caption="Synthetic image fixture.",
                            caption_zh="合成图像测试。")
        b["normalized"]["normalized_tags"] = result["normalized_tags"]
        b["search_zh"]["search_tags_zh"] = ["风景","蓝色背景"]
        return b

    def save(self, claim, records, complete):
        payload = {"records":records}
        if complete:
            payload["report"] = REPORT
        return worker.checkpoint(*self.args(claim), payload, complete)

    def finish_next(self, claim, records, slot, *, prepare=False, submitted=False, view=None):
        submission = (worker.resume(*self.args(claim), keys_only=True)
                      if submitted else self.save(claim, records, True))
        ack = self.ack(claim, view) if view is not None else None
        archive = worker.archive(*self.args(claim))
        assert archive["status"] == "archived"
        nxt = self.claim_prepare(slot) if prepare else {"claim":self.claim(slot)}
        return {"submission":submission,"ack":ack,"archive":archive,"next":nxt}

    def job(self, name, fn, *, request=None, kind="job"):
        before = self.c.session_state(RID, SESSION)
        start = time.perf_counter()
        result = None
        error = None
        try:
            result = fn()
            return result
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            end = time.perf_counter()
            state = self.c.session_state(RID, SESSION)
            receipt = {"name":name,"kind":kind,"start_ms":round((start-self.zero)*1000,6),
                       "ms":round((end-start)*1000,6),
                       "request_bytes":compact_bytes(request) if request is not None else 0,
                       "response_bytes":compact_bytes(result) if error is None else 0,
                       "status":"ok" if error is None else "error",
                       "error_type":error,"operation_id":len(self.records)+1,
                       "session":SESSION,"slot_before":before.get("slot"),
                       "task_before":before.get("task_id"),"epoch_before":before.get("epoch"),
                       "slot":state.get("slot"),"task_id":state.get("task_id"),
                       "epoch":state.get("epoch"),"stage":state.get("stage"),
                       "session_status":state.get("status")}
            self.records.append(receipt)

    def finish_result(self):
        status = self.c.status()
        assert status["tasks"] == {"submitted":2} and status["authors"] == {"archived":2}
        assert status["saved_pages"] == 3
        assert self.c.session_state(RID, SESSION)["reason"] == "no_claimable_task"
        assert self.c.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert len(self.observed) == 3 and len(self.acknowledged) == 3
        assert self.c.db.execute("SELECT count(*) FROM worker_batch_slots WHERE archive_handled=1").fetchone()[0] == 2
        ledger = json.loads(self.git.raw(LocalGit.registry,self.git.head()))
        assert ledger["page_count"] == 3 and ledger["submission_count"] == 2
        hashes = {}
        for a in ledger["submissions"]:
            for name,digest in a["output_sha256"].items():
                assert sha(self.git.raw(a["output_path"]+name,self.git.head())) == digest
            hashes[str(a["author_id"])] = a["output_sha256"]
        assert self.git.counts["PATCH"] == 2
        return {"pages":3,"tasks":2,"authors":2,"terminal":"no_claimable_task","hashes":hashes}


def run_case(flags=(), per_tag=False):
    flags = set(flags)
    with Lab() as l:
        l.job("session-state",lambda:l.c.session_state(RID,SESSION))
        slot = 1
        if "claim_prepare" in flags:
            cur = l.job("claim+prepare",lambda:l.claim_prepare(slot))
        else:
            cur = {"claim":l.job("claim-next",lambda:l.claim(slot))}
        resume_bytes = []
        while "id" in cur["claim"]:
            claim = cur["claim"]
            if "resume" not in cur:
                cur = l.job("resume+plan+inputs+verify+heartbeat",lambda:l.prepare(claim))
            records = []
            remaining = cur["resume"]["remaining"]
            for i,key in enumerate(remaining):
                v = l.job("view",lambda:l.view(claim,key))
                l.job("image_output",lambda:l.receive_image(v),kind="image_delivery")
                if "ack_checkpoint" not in flags:
                    def ack_stage():
                        receipt = l.ack(claim,v)
                        l.c.heartbeat(*l.args(claim)[1:],"normalization")
                        return receipt
                    l.job("ack-view+heartbeat",ack_stage)
                if per_tag:
                    matches = []
                    for candidate in CANDIDATES:
                        matches.extend(l.job("vocab-one",lambda:l.normalize([candidate]),request=[candidate])["matches"])
                    norm = {"matches":matches,"normalized_tags":list(dict.fromkeys(m["canonical"] for m in matches if "canonical" in m))}
                else:
                    norm = l.job("vocab-batch",l.normalize,request=CANDIDATES)
                b = l.annotation(claim,key,norm)
                records.append(b)
                # Final-page submit can atomically save just the last page, no resending prior rows.
                is_last = i == len(remaining)-1
                delta = is_last and "delta_submit" in flags
                def save_page():
                    result = l.save(claim,[b],delta)
                    if "ack_checkpoint" in flags:
                        return {"save":result,"ack":l.ack(claim,v)}
                    return result
                l.job(("submit-delta" if delta else "checkpoint")+("+ack" if "ack_checkpoint" in flags else ""),
                      save_page,request={"records":[b],"report":REPORT} if delta else {"records":[b]})
                if not is_last:
                    # Same database state, separate measurement; not counted as workflow jobs.
                    full = worker.resume(*l.args(claim))
                    keys = worker.resume(*l.args(claim),keys_only=True)
                    assert full["remaining"] == keys["remaining"] and full["completed"] == keys["completed"]
                    resume_bytes.append({"full":compact_bytes(full),"keys_only":compact_bytes(keys)})
            slot += 1
            already_submitted = "delta_submit" in flags
            if "archive_next" in flags:
                req = None if already_submitted else {"records":records,"report":REPORT}
                result = l.job("finish+archive+next",lambda:l.finish_next(claim,records,slot,
                               prepare="claim_prepare" in flags,submitted=already_submitted),request=req)
                cur = result["next"]
            else:
                if not already_submitted:
                    l.job("submit",lambda:l.save(claim,records,True),request={"records":records,"report":REPORT})
                l.job("archive",lambda:worker.archive(*l.args(claim)))
                cur = l.job("claim+prepare",lambda:l.claim_prepare(slot)) if "claim_prepare" in flags else {"claim":l.job("claim-next",lambda:l.claim(slot))}
        assert cur["claim"]["reason"] == "no_claimable_task"
        end = l.finish_result()
        jobs = [r for r in l.records if r["kind"]=="job"]
        return {**end,"flags":sorted(flags),"per_tag":per_tag,
                "jobs":len(jobs),"image_deliveries":sum(r["kind"]=="image_delivery" for r in l.records),
                "local_ms":round(sum(r["ms"] for r in l.records),3),
                "request_bytes":sum(r["request_bytes"] for r in jobs),
                "response_bytes":sum(r["response_bytes"] for r in jobs),
                "resume_payloads":resume_bytes,"archive_api":dict(l.git.counts),
                "operations":l.records}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--json",type=Path)
    args=p.parse_args()
    cases={"baseline":run_case(),
           **{flag:run_case([flag]) for flag in FLAGS},
           "vocab_individual_sensitivity":run_case(per_tag=True),
           "combined":run_case(FLAGS)}
    base=cases["baseline"]
    for name,result in cases.items():
        assert result["hashes"] == base["hashes"], (name,"archive content differs")
        result["jobs_saved"]=base["jobs"]-result["jobs"]
        # Scenario estimate from 428.43s / 42 session-linked historical preview-to-start intervals.
        result["estimated_preview_start_saved_seconds"]=round(result["jobs_saved"]*428.43/42,2)
        print(json.dumps({k:v for k,v in result.items() if k not in ("hashes","operations")}|{"case":name},ensure_ascii=False))
    if args.json:
        args.json.write_text(json.dumps(cases,ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    main()
