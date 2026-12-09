"""Actual Worker composite CLI and fault tests using only disposable fixture resources."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"experiments/worker-throughput"))
from bench import Lab, RID, SESSION, REPORT, LEASE, run_case, obj, worker, chat
import worker_ops as ops
from coordination_v2 import Core


class WorkerOpsTests(unittest.TestCase):
    def cli(self, l, command, *args, payload=None, code=0, session=SESSION):
        out = io.StringIO()
        def connect(path):
            assert path.resolve() == l.db_path.resolve()
            return Core(path, l.source, clock=l.c.clock)
        argv = ["worker_v2_cli.py", "--db", str(l.db_path), command,
                "--round", RID, "--session", session, *map(str,args)]
        with patch.object(worker,"Core",side_effect=connect), patch.object(sys,"argv",argv), \
                patch.object(sys,"stdin",io.StringIO(obj(payload) if payload is not None else "")), redirect_stdout(out):
            if code:
                with self.assertRaises(SystemExit) as failure:
                    worker.main()
                self.assertEqual(failure.exception.code,code)
            else:
                worker.main()
        value=json.loads(out.getvalue())
        if command in ops.COMMANDS:
            self.assertEqual(value["status"],"ok" if not code else "partial_error",value)
            self.assertTrue(value["operation_id"])
            self.assertEqual(value["audit_warnings"],[])
        return value

    def prepare(self,l,slot=1,*extra):
        return self.cli(l,"prepare-next","--source","server-cache","--slot",slot,*extra)["result"]

    @staticmethod
    def task_args(claim):
        return ["--task",claim["id"],"--epoch",str(claim["epoch"])]

    def fixture_page(self,l,claim,key):
        v=l.view(claim,key)
        l.receive_image(v)
        return v,l.annotation(claim,key,l.normalize())

    def test_full_production_composite_cli_two_tasks_and_same_export(self):
        baseline=run_case()
        with Lab() as l:
            count=1
            cur=self.prepare(l)
            for slot in (1,2):
                self.assertEqual(cur["status"],"prepared")
                self.assertEqual(cur["next_action"],"observe_remaining")
                claim=cur["claim"]
                self.assertEqual(cur["verification"]["status"],"resource_verified")
                self.assertIsNotNone(cur["inputs"])
                self.assertEqual(cur["resume"]["stage"],"visual_refinement")
                remaining=cur["resume"]["remaining"]
                for i,key in enumerate(remaining):
                    v,b=self.fixture_page(l,claim,key)
                    # view + vocabulary + save/finish; native delivery counted separately.
                    count+=3
                    payload={"records":[b]}
                    if i==len(remaining)-1:
                        payload["report"]=REPORT
                        r=self.cli(l,"finish-next",*self.task_args(claim),"--source","server-cache",
                                   "--next-slot",slot+1,"--view-job",v["job_id"],payload=payload)["result"]
                        l.acknowledged.add(v["job_id"])
                        self.assertEqual(r["archive"]["status"],"archived")
                        self.assertEqual(r["previous"]["save"]["remaining"],[])
                        cur=r["next"]
                    else:
                        r=self.cli(l,"save-page",*self.task_args(claim),"--view-job",v["job_id"],payload=payload)["result"]
                        l.acknowledged.add(v["job_id"])
                        self.assertEqual(r["save"]["completed"],[key])
                        self.assertEqual(r["acks"][0]["status"],"view_output_released")
            self.assertEqual(cur["claim"]["reason"],"no_claimable_task")
            self.assertEqual(l.finish_result()["hashes"],baseline["hashes"])
            self.assertEqual(count,10)
            print("PRODUCTION_COMPOSITES: 2 tasks, 3 pages, 10 logical jobs (+initial session-state = 11), 3 image deliveries; archive hashes identical")

    def test_prepare_failure_is_logged_and_resumes_same_slot(self):
        with Lab() as l:
            with patch.object(chat,"verify_lease",side_effect=TimeoutError("fixture verify interrupted")):
                out=self.cli(l,"prepare-next","--source","server-cache","--slot",1,code=1)
            self.assertEqual(out["steps"][-1]["step"],"verify_cache")
            self.assertEqual(out["steps"][-1]["error_type"],"TimeoutError")
            self.assertEqual(out["after"]["slot"],1)
            cur=self.prepare(l)
            self.assertEqual((cur["claim"]["id"],cur["claim"]["epoch"]),(out["after"]["task_id"],out["after"]["epoch"]))
            self.assertEqual(l.c.db.execute("SELECT count(*) FROM events WHERE action='claim' AND actor=?",(SESSION,)).fetchone()[0],1)
            l.c.heartbeat(*l.args(cur["claim"])[1:],"normalization")
            replay=self.prepare(l)
            self.assertTrue(replay["verification"]["reused"])
            self.assertEqual(replay["resume"]["stage"],"normalization")
            self.assertEqual(l.c.db.execute("SELECT count(*) FROM events WHERE action='worker_resource_verified' AND actor=?",(SESSION,)).fetchone()[0],1)
            audit=l.c.db.execute("SELECT detail FROM events WHERE action='worker_operation_finished' AND actor=? ORDER BY seq",(SESSION,)).fetchall()
            self.assertEqual([json.loads(a[0])["status"] for a in audit],["partial_error","ok","ok"])
            self.assertNotIn("fixture verify interrupted",audit[0][0])

    def test_artifact_never_claims_cache_verification(self):
        with Lab() as l:
            pid="pkg-1"
            evidence=worker.package_evidence(l.c,RID,pid)
            evidence.update(mode="package_artifact",run_id=123,
                            artifacts=[{"id":42,"sha256":"a"*64,"expires_at":"2099-01-01T00:00:00Z","size_bytes":123}])
            l.c.db.execute("UPDATE verified_packages SET evidence=? WHERE package_id=?",(obj(evidence),pid))
            with patch.object(chat,"verify_lease",side_effect=AssertionError("must not verify Artifact on server")):
                r=self.cli(l,"prepare-next","--source","artifact","--slot",1,"--no-inputs")["result"]
            self.assertEqual(r["status"],"needs_client_verification")
            self.assertIsNone(r["verification"])
            self.assertIsNone(r["inputs"])
            self.assertEqual(r["plan"]["packages"][0]["mode"],"package_artifact")
            self.assertEqual(r["resume"]["stage"],"resource_download")
            self.assertFalse(worker.has_verification(*l.args(r["claim"])))

    def test_submit_cleanup_failure_replays_and_does_not_lose_page(self):
        with Lab() as l:
            cur=self.prepare(l); claim=cur["claim"]; keys=cur["resume"]["remaining"]
            for key in keys[:-1]:
                v,b=self.fixture_page(l,claim,key)
                self.cli(l,"save-page",*self.task_args(claim),"--view-job",v["job_id"],payload={"records":[b]})
            v,b=self.fixture_page(l,claim,keys[-1]);payload={"records":[b],"report":REPORT}
            with patch.object(chat,"ack_view",side_effect=TimeoutError("fixture ack failed")):
                out=self.cli(l,"save-page",*self.task_args(claim),"--submit","--view-job",v["job_id"],payload=payload,code=1)
            self.assertEqual(out["after"]["status"],"submitted")
            self.assertEqual(out["after"]["remaining_pages"],0)
            out=self.cli(l,"save-page",*self.task_args(claim),"--submit","--view-job",v["job_id"],payload=payload)
            self.assertEqual(out["result"]["save"]["status"],"submitted")
            self.assertEqual(l.c.db.execute("SELECT count(*) FROM events WHERE action='submit' AND entity=?",(claim["id"],)).fetchone()[0],1)
            fin=self.cli(l,"finish-next",*self.task_args(claim),"--next-slot",2,"--submitted","--source","server-cache")
            self.assertEqual(fin["result"]["archive"]["status"],"archived")

    def test_finish_next_remote_ref_timeout_and_next_prepare_failure(self):
        with Lab() as l:
            cur=self.prepare(l);claim=cur["claim"]
            rows=[]
            for key in cur["resume"]["remaining"]:
                v,b=self.fixture_page(l,claim,key)
                l.ack(claim,v)
                rows.append(b)
            payload={"records":rows,"report":REPORT}
            args=[*self.task_args(claim),"--source","server-cache","--next-slot",2]
            l.git.fail_after_ref=True
            out=self.cli(l,"finish-next",*args,payload=payload,code=1)
            self.assertEqual(out["steps"][-1]["step"],"archive")
            self.assertFalse(out["after"]["archive_handled"])
            self.assertEqual(l.git.counts["PATCH"],1)
            head=l.git.head()
            with patch.object(chat,"verify_lease",side_effect=TimeoutError("fixture next failed")):
                out=self.cli(l,"finish-next",*args,payload=payload,code=1)
            self.assertEqual(out["after"]["slot"],2)
            self.assertEqual(out["steps"][-1]["step"],"verify_cache")
            self.assertEqual(l.git.counts["PATCH"],1)
            next_id=out["after"]["task_id"]
            out=self.cli(l,"finish-next",*args,payload=payload)["result"]
            self.assertEqual(out["archive"]["commit"],head)
            self.assertEqual(out["next"]["claim"]["id"],next_id)
            self.assertEqual(l.git.counts["PATCH"],1)
            bad=self.cli(l,"finish-next",*self.task_args(claim),"--next-slot",3,"--submitted",code=1)
            self.assertIn("mismatch",bad["error"])

    def test_epoch_takeover_and_incomplete_submit_guards(self):
        with Lab() as l:
            tid=l.c.db.execute("SELECT id FROM tasks WHERE author_id=2").fetchone()[0]
            c=l.c.claim_next(RID,SESSION,1,[tid])
            cur=self.cli(l,"prepare-task",*self.task_args(c))["result"];claim=cur["claim"]
            v,b=self.fixture_page(l,claim,cur["resume"]["remaining"][0])
            out=self.cli(l,"save-page",*self.task_args(claim),"--submit","--view-job",v["job_id"],
                         payload={"records":[b],"report":REPORT},code=1)
            self.assertIn("incomplete",out["error"])
            self.assertEqual(out["after"]["saved_pages"],0)
            self.cli(l,"save-page",*self.task_args(claim),"--view-job",v["job_id"],payload={"records":[b]})
            future=l.c.clock()+LEASE+1
            l.c.clock=lambda:future
            new=l.c.claim_next(RID,"replacement-fixture",1,[tid])
            self.assertEqual(new["inherited_pages"],1)
            out=self.cli(l,"save-page",*self.task_args(claim),payload={"records":[b]},code=1)
            self.assertIn("fenced",out["error"])
            out=self.cli(l,"prepare-task",*self.task_args(new),session="replacement-fixture")["result"]
            self.assertEqual(out["resume"]["remaining"],new["remaining"])
            self.assertEqual(out["resume"]["completed"],new["completed"])

    def test_finish_current_archives_without_preclaiming_next(self):
        with Lab() as l:
            cur=self.prepare(l); claim=cur["claim"]
            records=[]; jobs=[]
            for key in cur["resume"]["remaining"]:
                view,b=self.fixture_page(l,claim,key)
                records.append(b); jobs.append(view["job_id"])
            args=[*self.task_args(claim)]
            for job in jobs:
                args.extend(["--view-job",job])
            out=self.cli(l,"finish-current",*args,payload={"records":records,"report":REPORT})["result"]
            self.assertEqual(out["archive"]["status"],"archived")
            self.assertEqual(out["next_action"],"claim_next")
            state=l.c.session_state(RID,SESSION)
            self.assertEqual((state["slot"],state["status"],state["has_active_lease"]),(1,"submitted",False))
            self.assertEqual(l.c.db.execute("SELECT count(*) FROM worker_batch_slots WHERE session=?",(SESSION,)).fetchone()[0],1)
            l.acknowledged.update(jobs)
            next_task=worker.claim_next(l.c,RID,"replacement-session",1,True,include_artifacts=False)
            self.assertNotEqual(next_task["id"],claim["id"])
            self.assertEqual(next_task["epoch"],1)

    def test_finish_current_then_prepare_next_reaches_terminal_with_same_export(self):
        baseline=run_case()
        with Lab() as l:
            slot=1
            current=self.prepare(l,slot)
            while "id" in current["claim"]:
                claim=current["claim"]
                remaining=current["resume"]["remaining"]
                for index,key in enumerate(remaining):
                    view,b=self.fixture_page(l,claim,key)
                    args=self.task_args(claim)
                    if index == len(remaining)-1:
                        result=self.cli(l,"finish-current",*args,"--view-job",view["job_id"],
                                        payload={"records":[b],"report":REPORT})["result"]
                        self.assertEqual(result["archive"]["status"],"archived")
                    else:
                        self.cli(l,"save-page",*args,"--view-job",view["job_id"],payload={"records":[b]})
                    l.acknowledged.add(view["job_id"])
                slot += 1
                current=self.cli(l,"prepare-next","--source","server-cache","--slot",slot)["result"]
            self.assertEqual(current["claim"]["reason"],"no_claimable_task")
            self.assertEqual(l.finish_result()["hashes"],baseline["hashes"])

    def test_finish_current_archive_retry_does_not_duplicate_remote_write(self):
        with Lab() as l:
            cur=self.prepare(l); claim=cur["claim"]
            records=[]; jobs=[]
            for key in cur["resume"]["remaining"]:
                view,b=self.fixture_page(l,claim,key)
                records.append(b); jobs.append(view["job_id"])
            args=[*self.task_args(claim)]
            for job in jobs:
                args.extend(["--view-job",job])
            l.git.fail_after_ref=True
            out=self.cli(l,"finish-current",*args,payload={"records":records,"report":REPORT},code=1)
            self.assertEqual(out["steps"][-1]["step"],"archive")
            self.assertEqual(out["after"]["task_status"],"submitted")
            self.assertFalse(out["after"]["archive_handled"])
            head=l.git.head()
            retry=self.cli(l,"finish-current",*self.task_args(claim),"--submitted")["result"]
            self.assertEqual(retry["archive"]["status"],"archived")
            self.assertEqual(retry["next_action"],"claim_next")
            self.assertEqual(l.git.head(),head)
            self.assertEqual(l.git.counts["PATCH"],1)
            state=l.c.session_state(RID,SESSION)
            self.assertFalse(state["has_active_lease"])
            self.assertEqual(l.c.db.execute("SELECT count(*) FROM worker_batch_slots WHERE session=?",(SESSION,)).fetchone()[0],1)

    def test_no_claimable_is_real_terminal_and_replayable(self):
        with Lab() as l:
            result=self.cli(l,"prepare-next","--source","artifact","--slot",1)["result"]
            self.assertEqual(result["claim"]["reason"],"no_claimable_task")
            self.assertEqual(result["next_action"],"stop")
            self.assertEqual(self.cli(l,"prepare-next","--source","artifact","--slot",1)["result"],result)
            self.assertEqual(l.c.db.execute("SELECT count(*) FROM worker_batch_slots WHERE session=?",(SESSION,)).fetchone()[0],1)



class RecoveryCursorTests(WorkerOpsTests):
    def test_compact_payload_preflight_and_resume_to_terminal(self):
        with Lab() as l:
            first=self.cli(l,"resume-session","--source","server-cache")["result"]
            cur=first; rounds=0
            while "id" in cur["claim"]:
                claim=cur["claim"];args=self.task_args(claim)
                resumed=self.cli(l,"resume-session","--source","server-cache","--no-inputs")["result"]
                self.assertEqual(resumed["claim"]["id"],claim["id"])
                for i,key in enumerate(resumed["resume"]["remaining"]):
                    view,b=self.fixture_page(l,claim,key)
                    r=b["refined"]
                    payload={"pages":[{"work_id":key[0],"page":key[1],"image_sha256":r["image_sha256"],
                        "refined":{k:v for k,v in r.items() if k not in ("work_id","page","author_id","image_sha256","schema_version","vocabulary_version","source_run_id")},
                        "normalized_tags":b["normalized"]["normalized_tags"],"search_tags_zh":b["search_zh"]["search_tags_zh"]}]}
                    if rounds==0 and i==0:
                        before=l.c.session_state(RID,SESSION)
                        bad=json.loads(obj(payload));bad["pages"][0]["refined"]["caption"]="[unknown|fixture]"
                        failed=self.cli(l,"validate-page",*args,payload=bad,code=1)
                        self.assertIn("unconfirmed caption role reference",failed["error"])
                        self.assertEqual(l.c.session_state(RID,SESSION),before)
                        good=self.cli(l,"validate-page",*args,payload=payload)
                        self.assertEqual(good["result"]["status"],"validated")
                        self.assertEqual(l.c.session_state(RID,SESSION),before)
                    last=i==len(resumed["resume"]["remaining"])-1
                    if last:
                        payload["report"]=REPORT
                    result=self.cli(l,"save-page",*args,*((["--submit"]) if last else []),
                                    "--view-job",view["job_id"],payload=payload)
                    l.acknowledged.add(view["job_id"])
                    self.assertEqual(result["continuation"]["action"],"finish_submitted" if last else "resume_task")
                # A fresh CLI invocation, with only the session id, finishes the archived boundary.
                finished=self.cli(l,"resume-session","--source","server-cache")
                self.assertEqual(finished["result"]["archive"]["status"],"archived")
                self.assertFalse(finished["after"]["has_active_lease"])
                self.assertEqual(finished["continuation"]["action"],"prepare_next")
                rounds+=1
                cur=self.cli(l,"resume-session","--source","server-cache")["result"]
            self.assertEqual(rounds,2)
            self.assertEqual(cur["claim"]["reason"],"no_claimable_task")
            self.assertEqual(l.finish_result()["hashes"],run_case()["hashes"])
            again=self.cli(l,"resume-session","--source","server-cache","--compact")
            self.assertEqual(again["continuation"]["action"],"stop")
            self.assertNotIn("before",again)

    def test_compact_payload_can_finish_without_model_generated_report(self):
        with Lab() as l:
            cur=self.cli(l,"resume-session","--source","server-cache")["result"]
            claim=cur["claim"];args=self.task_args(claim)
            pages=[]
            for key in cur["resume"]["remaining"]:
                view,b=self.fixture_page(l,claim,key)
                r=b["refined"]
                pages.append({"work_id":key[0],"page":key[1],"image_sha256":r["image_sha256"],
                    "refined":{k:v for k,v in r.items() if k not in ("work_id","page","author_id","image_sha256","schema_version","vocabulary_version","source_run_id")},
                    "normalized_tags":b["normalized"]["normalized_tags"],"search_tags_zh":b["search_zh"]["search_tags_zh"]})
                l.ack(claim,view)
            out=self.cli(l,"finish-current",*args,payload={"pages":pages})
            self.assertEqual(out["result"]["archive"]["status"],"archived")
            report=l.c.db.execute("SELECT report FROM tasks WHERE id=?",(claim["id"],)).fetchone()[0]
            self.assertIn("submitted scope:",report)

for _name in tuple(vars(WorkerOpsTests)):
    if _name.startswith("test_"):
        setattr(RecoveryCursorTests,_name,None)

if __name__=="__main__":
    unittest.main(verbosity=2)
