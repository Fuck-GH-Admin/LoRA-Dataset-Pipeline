"""Continue Actions windows in disposable state, retaining request identity and lease fences."""
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_coordination_v2 import Core, RID, SHA, ProtocolError, author, obj
import coordinator_v2_cli as cli


class CoordinatorContinuationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.now=100.
        self.c=Core(self.root/"state.db", self.root, clock=lambda: self.now)
        self.addCleanup(self.c.close)
        cli.setup(self.c)
        self.c.open_round(RID,cli.MANIFEST_SHA,"f"*40,[])
        self.catalog=[author(i) for i in range(1,5)]
        self.pkgs=[{"package_id":a["package_ids"][0],"archive_size":10,"volumes":[{"number":1}]}
                   for a in self.catalog]
        (self.root/"metadata").mkdir()
        (self.root/"metadata/author-index.jsonl").write_text("".join(obj(a)+"\n" for a in self.catalog))
        patcher=patch.object(cli,"manifest",return_value=self.pkgs)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.old=self.c.reserve(RID,"original","old-window",self.catalog,16)
        for e in self.old:
            tid=e["task_ids"][0]
            self.c.db.execute("INSERT INTO preflight VALUES(?,?)",(tid,obj({"status":"pass","static_pages":1})))
            self.c.db.execute("INSERT INTO task_inputs VALUES(?,?)",(tid,obj({"fixture":True})))

    def request(self, name, aids, committed=True):
        pids=["pkg-"+str(i) for i in aids]
        body={"delivery_mode":"package_artifact","package_ids":pids,"request_id":name}
        self.c.db.execute("INSERT INTO coordinator_requests VALUES(?,?,?,?,?,?)",
                          (name,RID,"original","old-window",obj(body),SHA if committed else None))
        self.c.db.executemany("INSERT INTO coordinator_package_requests VALUES(?,?,?)",[(RID,p,name) for p in pids])

    @staticmethod
    def artifact(aid):
        return {"name":f"quark-package-pkg-{aid}-7","id":10+aid,"sha256":SHA,"size_bytes":100,
                "expired":False,"expires_at":"2100-01-01T00:00:00Z"}

    def test_takeover_reuses_mapped_requests_and_dispatch_recovers_unsent_original(self):
        self.request("alpha",[1,2])
        self.request("beta",[3],False)
        self.now+=20000
        self.c.recover_author(RID,4,"other-live")
        a=cli.next_window(self.c,RID,"new",1,16)
        self.assertEqual(a,cli.next_window(self.c,RID,"new",1,16))
        self.assertEqual(set(e["author_id"] for e in a["authors"]),{1,2,3})
        self.assertEqual({q["request_id"] for q in a["requests"] if q["reused"]},{"alpha","beta"})
        self.assertEqual([e["task_ids"] for e in a["authors"]],[e["task_ids"] for e in sorted(self.old,key=lambda e:e["author_id"])[:3]])
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM coordinator_requests").fetchone()[0],2)
        info=cli.progress(self.c,RID,"new",True)
        self.assertEqual((info["next_slot"],info["needs_dispatch"]),(2,[a["op_id"]]))
        self.assertEqual(cli.next_window(self.c,RID,"new",2,16)["status"],"pending")
        self.assertEqual(len(cli.progress(self.c,RID,"new",True)["authors"]),3)
        (self.root/"state").mkdir()
        sent=[]
        def remote(path,method="GET",body=None,missing=False):
            qid="alpha" if "alpha" in path else "beta"
            commit=SHA if qid=="alpha" else "a"*40
            if path.startswith("commits?"):
                return [{"sha":commit}]
            if missing:
                if qid=="beta" and not sent:
                    return None
                data=self.c.db.execute("SELECT body FROM coordinator_requests WHERE request_id=?",(qid,)).fetchone()[0]
                return {"content":base64.b64encode((data+"\n").encode()).decode()}
            if "registry" in path:
                return {"content":"eyJzdGF0dXMiOiJjbG9zZWQifQ=="}
            self.assertEqual((path,method),("contents/tasks/retrieval-requests/beta.json","PUT"))
            sent.append(qid)
            return {"commit":{"sha":commit}}
        with patch.object(cli,"ROOT",self.root), patch.object(cli,"gh",side_effect=remote):
            receipt=cli.dispatch(self.c,RID,"new",a["op_id"])
            self.assertEqual({r["request_id"] for r in receipt},{"alpha","beta"})
            self.assertEqual(cli.dispatch(self.c,RID,"new",a["op_id"]),receipt)
            self.assertEqual(sent,["beta"])
        self.assertFalse(cli.progress(self.c,RID,"new",True)["needs_dispatch"])

    def test_partial_failure_and_unreachable_request_dont_hide_ready_authors(self):
        self.request("mixed",[1,2,4])
        self.request("network",[3])
        self.c.db.execute("UPDATE authors SET lease=0 WHERE author_id=4")
        def remote(row):
            if row["request_id"]=="network":
                raise ProtocolError("fixture unavailable")
            return {"run_id":7,"status":"completed","conclusion":"failure","attempt":1,
                    "artifacts":[self.artifact(1),self.artifact(4)]}
        with patch.object(cli,"runs_for",side_effect=remote) as called:
            work=cli.progress(self.c,RID,"original",recoverable=True)
            self.assertEqual(called.call_count,2)
        self.assertEqual({a["author_id"]:a["status"] for a in work["authors"]},
                         {1:"verify_now",2:"waiting",3:"waiting"})
        self.assertEqual(work["recoverable_verify_now"],[{"author_id":4,"pages":1}])
        self.assertTrue(any(q["status"]=="lookup_error" for q in work["requests"]))
        with self.assertRaises(ProtocolError):
            self.c.recover_author(RID,1,"racer")
        self.assertEqual(self.c.recover_author(RID,4,"racer"),2)

    def test_handoff_replay_is_fenced_and_never_reclaims_the_same_issue(self):
        self.request("existing",[1,2,3,4])
        e=next(e for e in self.old if e["author_id"]==1)
        first=cli.defer_author(self.c,RID,"original",1,1,"client unavailable")
        self.assertEqual(first["status"],"deferred")
        claimed=cli.next_window(self.c,RID,"other",1,16)
        self.assertEqual([a["author_id"] for a in claimed["authors"]],[1])
        self.assertEqual(cli.defer_author(self.c,RID,"original",1,1,"client unavailable"),first)
        self.assertEqual(self.c.owned_author(RID,1,"other",2)["epoch"],2)
        with self.assertRaises(ProtocolError):
            cli.defer_author(self.c,RID,"original",1,1,"different reason")
        self.assertEqual(cli.renew_session(self.c,RID,"original")["renewed"],3)
        r=cli.defer_window(self.c,RID,"original","old-window","client unavailable")
        self.assertEqual(r,cli.defer_window(self.c,RID,"original","old-window","client unavailable"))
        self.assertEqual(cli.next_window(self.c,RID,"original",1,16)["status"],"no_claimable_author")
        self.assertEqual(self.c.task_rows(RID,1)[0]["id"],e["task_ids"][0])

    def test_coordinator_terminal_receipt_is_idempotent_and_fences_later_windows(self):
        self.c.db.execute("UPDATE authors SET status='complete',owner='',lease=0 WHERE round_id=?",(RID,))
        first=cli.next_window(self.c,RID,"terminal-session",1,16)
        self.assertEqual(first["status"],"no_claimable_author")
        replay=cli.next_window(self.c,RID,"terminal-session",1,16)
        self.assertEqual(replay["status"],"no_claimable_author")
        rows=list(self.c.db.execute("SELECT action,entity,detail FROM events WHERE round_id=? AND actor=? AND action='session_terminal'",(RID,"terminal-session")))
        self.assertEqual(len(rows),1)
        self.assertEqual(__import__('json').loads(rows[0]["detail"])["reason"],"no_claimable_author")
        with self.assertRaisesRegex(ProtocolError,"terminal receipt"):
            cli.next_window(self.c,RID,"terminal-session",2,16)

    def test_lost_retry_response_does_not_post_twice_or_repeat_other_packages(self):
        self.request("alpha",[1,2])
        job={"id":99,"run_id":7,"run_attempt":1,"name":"export (pkg-1)","conclusion":"failure","status":"completed"}
        run={"run_id":7,"status":"completed","conclusion":"failure","artifacts":[],"attempt":1}
        posts=[]
        def gh(path,method="GET"):
            if method=="POST":
                posts.append(path)
                raise ProtocolError("fixture response lost")
            return job
        def retry(aid):
            return cli.retry_job(self.c,RID,"original",aid,1,"pkg-"+str(aid),99)
        with patch.object(cli,"runs_for",return_value=run),patch.object(cli,"paged",return_value=[job]),patch.object(cli,"gh",side_effect=gh):
            with self.assertRaisesRegex(ProtocolError,"wrong export job"):
                retry(2)
            with self.assertRaisesRegex(ProtocolError,"response lost"):
                retry(1)
            self.assertEqual(retry(1)["status"],"retry_intent")
        self.assertEqual(posts,["actions/jobs/99/rerun"])


class SharedResourceWaitTests(CoordinatorContinuationTests):
    # Inherit the existing disposable setup, but run only new scenarios here.
    def test_shared_wait_is_not_reclaimed_or_mislabeled_terminal(self):
        self.request("alpha",[1,2,3,4])
        for e in self.old:
            cli.defer_author(self.c,RID,"original",e["author_id"],e["epoch"],"export still waiting",kind="resource_wait")
        for who in ("coord-A","coord-B","coord-C"):
            receipt=cli.next_window(self.c,RID,who,1,16)
            self.assertEqual(receipt["status"],"waiting_resources")
            self.assertEqual(receipt["shared_resource_wait"],4)
            self.assertEqual(cli.next_window(self.c,RID,who,1,16),receipt)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM events WHERE action='recover_author'").fetchone()[0],0)
        self.assertEqual(self.c.db.execute("SELECT max(epoch) FROM authors").fetchone()[0],1)
        queued={"run_id":7,"status":"queued","artifacts":[]}
        with patch.object(cli,"runs_for",return_value=queued):
            self.assertRaisesRegex(ProtocolError,"shared resource wait",cli.recover_checked,self.c,RID,1,"coord-A")
            self.assertEqual(cli.progress(self.c,RID,"coord-A",recoverable=True)["continuation"]["action"],"poll_recoverable")
        done={"run_id":7,"status":"completed","conclusion":"failure","artifacts":[self.artifact(1)]}
        with patch.object(cli,"runs_for",return_value=done):
            pr=cli.progress(self.c,RID,"coord-A",recoverable=True)
            self.assertEqual(pr["recoverable_verify_now"],[{"author_id":1,"pages":1}])
            self.assertEqual(cli.recover_checked(self.c,RID,1,"coord-A"),2)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM events WHERE action='session_terminal'").fetchone()[0],0)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM events WHERE action='recover_author'").fetchone()[0],1)

    def test_successor_after_lost_write_reply_preserves_original_and_siblings(self):
        self.request("alpha",[1,2])
        self.request("beta",[3,4])
        (self.root/"state").mkdir()
        files={}; writes=[]
        def remote(path,method="GET",body=None,missing=False):
            if path.startswith("contents/tasks/registry/"):
                return {"content":base64.b64encode(b'{"status":"closed"}').decode()}
            if method=="PUT":
                files[path]=body["content"]; writes.append(path)
                raise ProtocolError("fixture remote commit succeeded, response lost")
            if path.startswith("commits?"):return [{"sha":"a"*40}]
            return {"content":files[path.split("?")[0]]} if path.split("?")[0] in files else None
        run={"run_id":7,"status":"completed","conclusion":"failure","attempt":2,"artifacts":[self.artifact(2)]}
        original=self.c.db.execute("SELECT body FROM coordinator_requests WHERE request_id='alpha'").fetchone()[0]
        with patch.object(cli,"ROOT",self.root),patch.object(cli,"gh",side_effect=remote),patch.object(cli,"runs_for",return_value=run):
            with self.assertRaisesRegex(ProtocolError,"response lost"):
                cli.requeue_package(self.c,RID,"original",1,1,"pkg-1","alpha")
            qid=self.c.db.execute("SELECT request_id FROM coordinator_package_requests WHERE package_id='pkg-1'").fetchone()[0]
            self.assertNotEqual(qid,"alpha")
            self.assertEqual(cli.progress(self.c,RID,"original",local_only=True)["pending_recovery_dispatch"],
                [{"package_id":"pkg-1","request_id":qid,"author_id":1,"epoch":1}])
            receipt=cli.requeue_package(self.c,RID,"original",1,1,"pkg-1","alpha")
            self.assertEqual(receipt["request_id"],qid)
            self.assertEqual(cli.dispatch_recovery(self.c,RID,"original",1,1,qid),receipt)
            self.assertRaises(ProtocolError,cli.requeue_package,self.c,RID,"original",2,1,"pkg-2","alpha")
            self.assertRaises(ProtocolError,cli.requeue_package,self.c,RID,"original",1,1,"pkg-1",qid)
        self.assertEqual(len(writes),1)
        self.assertEqual(self.c.db.execute("SELECT body FROM coordinator_requests WHERE request_id='alpha'").fetchone()[0],original)
        self.assertEqual(self.c.db.execute("SELECT request_id FROM coordinator_package_requests WHERE package_id='pkg-2'").fetchone()[0],"alpha")
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM events WHERE action='recovery_request'").fetchone()[0],1)

    def test_expired_recovery_does_not_erase_shared_hold(self):
        self.request("alpha",[1,2,3,4])
        for e in self.old:
            cli.defer_author(self.c,RID,"original",e["author_id"],e["epoch"],"resource pending",kind="resource_wait")
        ready={"run_id":7,"status":"completed","conclusion":"success","artifacts":[self.artifact(1)]}
        with patch.object(cli,"runs_for",return_value=ready):
            self.assertEqual(cli.recover_checked(self.c,RID,1,"interrupted"),2)
        self.now+=20000
        self.assertTrue(self.c.resource_wait(RID,1))
        self.assertEqual(cli.next_window(self.c,RID,"next-coordinator",1,16)["status"],"waiting_resources")
        self.assertEqual(self.c.db.execute("SELECT epoch FROM authors WHERE author_id=1").fetchone()[0],2)

    def test_missing_run_requires_grace_and_no_blind_redispatch(self):
        self.request("alpha",[1])
        row=self.c.db.execute("SELECT * FROM coordinator_requests WHERE request_id='alpha'").fetchone()
        pkg=self.pkgs[0]
        missing={"run_id":None,"status":"not_observed","artifacts":[]}
        self.assertIsNone(cli.recovery_reason(self.c,RID,pkg,row,missing))
        self.c.event(RID,"original","dispatch","alpha",{"commit":row["commit_sha"]})
        self.assertIsNone(cli.recovery_reason(self.c,RID,pkg,row,missing))
        self.now+=cli.RECOVERY_GRACE+1
        self.assertEqual(cli.recovery_reason(self.c,RID,pkg,row,missing),"missing_workflow_run")
        self.c.event(RID,"original","retry_intent","alpha/quark-package-pkg-1-7",{})
        self.assertIsNone(cli.recovery_reason(self.c,RID,pkg,row,missing))

# Do not repeat inherited baseline tests in this suite.
for _name in tuple(vars(CoordinatorContinuationTests)):
    if _name.startswith("test_"):
        setattr(SharedResourceWaitTests,_name,None)
