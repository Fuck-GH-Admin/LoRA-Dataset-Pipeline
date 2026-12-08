"""Regression tests for optional orchestration composites; production guards remain untouched."""
from contextlib import closing
import copy
import io
import json
import unittest
from unittest.mock import patch

from bench import Lab, RID, SESSION, FLAGS, CANDIDATES, REPORT, RAW_RUN, LEASE, run_case, obj, worker, chat, ProtocolError, sha, query


class ExperimentTests(unittest.TestCase):
    def test_every_variant_preserves_archive_content_and_terminal(self):
        base = run_case()
        for flag, saved in (("claim_prepare",2),("ack_checkpoint",3),("delta_submit",2),("archive_next",4)):
            with self.subTest(flag=flag):
                result = run_case([flag])
                self.assertEqual(result["hashes"],base["hashes"])
                self.assertEqual(result["jobs"],base["jobs"]-saved)
                self.assertEqual(result["image_deliveries"],3)
                self.assertEqual(result["terminal"],"no_claimable_task")
        combined = run_case(FLAGS)
        self.assertEqual(combined["hashes"],base["hashes"])
        self.assertEqual((base["jobs"],combined["jobs"]),(22,13))
        self.assertLess(combined["request_bytes"],base["request_bytes"])
        self.assertEqual(combined["archive_api"]["PATCH"],2)
        for result in (base,combined):
            self.assertEqual(len(result["operations"]),result["jobs"]+result["image_deliveries"])
            self.assertEqual([r["operation_id"] for r in result["operations"]],list(range(1,len(result["operations"])+1)))
            self.assertTrue(all(r["ms"]>=0 and r["status"]=="ok" and r["session"]==SESSION
                                for r in result["operations"]))
            p, = result["resume_payloads"]
            self.assertLess(p["keys_only"],p["full"])

    def test_claim_prepare_recovers_same_slot_after_failure_without_duplicate_claim(self):
        with Lab() as l:
            with patch.object(chat,"verify_lease",side_effect=TimeoutError("fixture verify interrupted")):
                with self.assertRaises(TimeoutError):
                    l.claim_prepare(1)
            state=l.c.session_state(RID,SESSION)
            self.assertEqual(state["status"],"active_lease")
            self.assertEqual(state["slot"],1)
            first=l.claim_prepare(1)
            claim=first["claim"]
            self.assertEqual((claim["id"],claim["epoch"]),(state["task_id"],state["epoch"]))
            self.assertEqual(first["verification"]["status"],"resource_verified")
            l.c.heartbeat(*l.args(claim)[1:],"normalization")
            replay=l.claim_prepare(1)
            self.assertEqual(replay["claim"]["id"],claim["id"])
            self.assertEqual(l.c.session_state(RID,SESSION)["stage"],"normalization")
            self.assertEqual(l.c.db.execute("SELECT count(*) FROM events WHERE action='claim' AND actor=?",(SESSION,)).fetchone()[0],1)
            self.assertEqual(l.c.db.execute("SELECT count(*) FROM events WHERE action='worker_resource_verified' AND actor=?",(SESSION,)).fetchone()[0],1)

    def test_checkpoint_then_ack_can_replay_when_cleanup_response_is_lost(self):
        with Lab() as l:
            p=l.claim_prepare(1); claim=p["claim"]; key=p["resume"]["remaining"][0]
            v=l.view(claim,key); l.receive_image(v)
            b=l.annotation(claim,key,l.normalize())
            stdout=l.tunnel/"jobs"/v["job_id"]/"stdout"
            self.assertTrue(stdout.exists())
            def checkpoint_ack():
                r=l.save(claim,[b],False)
                return r,l.ack(claim,v)
            with patch.object(chat,"ack_view",side_effect=TimeoutError("fixture cleanup interrupted")):
                with self.assertRaises(TimeoutError):
                    checkpoint_ack()
            self.assertEqual(worker.resume(*l.args(claim),keys_only=True)["completed"],[key])
            self.assertTrue(stdout.exists())
            saved,ack=checkpoint_ack()
            self.assertEqual(saved["completed"],[key])
            self.assertEqual(ack["status"],"view_output_released")
            self.assertFalse(stdout.exists())
            self.assertEqual(l.c.db.execute("SELECT count(*) FROM events WHERE action='checkpoint' AND actor=?",(SESSION,)).fetchone()[0],1)
            self.assertEqual(l.ack(claim,v),ack)
            with self.assertRaises(ProtocolError):
                chat.ack_view(*l.args(claim)[:-1],claim["epoch"]+1,v["job_id"])

    def two_page(self,l):
        tid=l.c.db.execute("SELECT id FROM tasks WHERE author_id=2").fetchone()[0]
        claim=l.c.claim_next(RID,SESSION,1,[tid])
        return l.prepare(claim)

    def page(self,l,claim,key):
        v=l.view(claim,key)
        l.receive_image(v)
        b=l.annotation(claim,key,l.normalize())
        l.ack(claim,v)
        return b

    def test_delta_submission_and_keys_only_resume_preserve_coverage(self):
        with Lab() as l:
            p=self.two_page(l); claim=p["claim"]; first,last=p["resume"]["remaining"]
            a=self.page(l,claim,first)
            # A premature final submit must roll back even its new record.
            with self.assertRaisesRegex(ProtocolError,"incomplete"):
                l.save(claim,[a],True)
            self.assertEqual(worker.resume(*l.args(claim),keys_only=True)["completed"],[])
            l.save(claim,[a],False)
            full=worker.resume(*l.args(claim))
            keys=worker.resume(*l.args(claim),keys_only=True)
            self.assertEqual(full["records"],[a])
            self.assertEqual(keys["remaining"],[last])
            self.assertNotIn("records",keys)
            b=self.page(l,claim,last)
            bad=copy.deepcopy(b)
            for row in bad.values(): row["image_sha256"]="0"*64
            with self.assertRaisesRegex(ProtocolError,"verified image identity"):
                l.save(claim,[bad],True)
            saved=l.save(claim,[b],True)
            self.assertEqual(saved["status"],"submitted")
            self.assertEqual(saved["remaining"],[])
            self.assertEqual(l.save(claim,[b],True),saved)
            self.assertEqual(l.save(claim,[],True),saved)
            self.assertEqual(worker.resume(*l.args(claim))["records"],[a,b])

    def test_archive_next_replays_after_remote_ref_updated_without_duplicate_archive(self):
        with Lab() as l:
            p=l.claim_prepare(1); claim=p["claim"]
            records=[self.page(l,claim,key) for key in p["resume"]["remaining"]]
            for row in records: l.save(claim,[row],False)
            with self.assertRaisesRegex(ProtocolError,"submit and archive"):
                l.claim(2)
            l.git.fail_after_ref=True
            with self.assertRaisesRegex(TimeoutError,"response lost"):
                l.finish_next(claim,records,2,prepare=True)
            head=l.git.head()
            self.assertEqual(l.git.counts["PATCH"],1)
            self.assertFalse(l.c.session_state(RID,SESSION)["archive_handled"])
            with self.assertRaisesRegex(ProtocolError,"submit and archive"):
                l.claim(2)
            result=l.finish_next(claim,records,2,prepare=True)
            self.assertEqual(result["archive"]["commit"],head)
            self.assertEqual(l.git.counts["PATCH"],1)
            nxt=result["next"]["claim"]
            self.assertNotEqual(nxt["id"],claim["id"])
            again=l.finish_next(claim,records,2,prepare=True)
            self.assertEqual(again["next"]["claim"]["id"],nxt["id"])
            self.assertEqual(again["next"]["claim"]["epoch"],nxt["epoch"])
            self.assertEqual(l.git.counts["PATCH"],1)
            self.assertEqual(l.c.db.execute("SELECT count(*) FROM events WHERE action='claim' AND actor=?",(SESSION,)).fetchone()[0],2)

    def test_new_epoch_inherits_checkpoint_and_fences_previous_worker(self):
        with Lab() as l:
            p=self.two_page(l); claim=p["claim"]; first,last=p["resume"]["remaining"]
            a=self.page(l,claim,first)
            l.save(claim,[a],False)
            future=l.c.clock()+LEASE+1
            l.c.clock=lambda:future
            # Direct production state-machine claim restricted to the two-page task.
            new=l.c.claim_next(RID,"replacement-fixture",1,[claim["id"]])
            self.assertGreater(new["epoch"],claim["epoch"])
            self.assertEqual(new["inherited_pages"],1)
            self.assertEqual(new["remaining"],[last])
            with self.assertRaisesRegex(ProtocolError,"fenced"):
                l.save(claim,[a],False)
            with self.assertRaisesRegex(ProtocolError,"fenced"):
                l.view(claim,last)
            args=l.args(new,"replacement-fixture")
            chat.verify_lease(*args)
            out=io.BytesIO()
            chat.view(*args,*last,None,out)
            l.observed[tuple(last)]=sha(out.getvalue())
            b=l.annotation(new,last,l.normalize())
            done=worker.checkpoint(*args,{"records":[b],"report":REPORT},True)
            self.assertEqual(done["status"],"submitted")
            self.assertEqual(worker.resume(*args)["records"],[a,b])
            self.assertEqual(worker.archive(*args)["status"],"archived")

    def test_finish_next_replays_when_next_prepare_failed(self):
        with Lab() as l:
            p=l.claim_prepare(1); claim=p["claim"]
            rows=[self.page(l,claim,key) for key in p["resume"]["remaining"]]
            for row in rows: l.save(claim,[row],False)
            with patch.object(chat,"verify_lease",side_effect=TimeoutError("next verification interrupted")):
                with self.assertRaises(TimeoutError):
                    l.job("finish+archive+next",lambda:l.finish_next(claim,rows,2,prepare=True))
            state=l.c.session_state(RID,SESSION)
            self.assertEqual(state["slot"],2)
            self.assertEqual(state["status"],"active_lease")
            self.assertEqual(l.git.counts["PATCH"],1)
            trace=l.records[-1]
            self.assertEqual((trace["status"],trace["error_type"]),("error","TimeoutError"))
            self.assertEqual((trace["slot_before"],trace["slot"]),(1,2))
            self.assertEqual(trace["task_id"],state["task_id"])
            receipt=l.finish_next(claim,rows,2,prepare=True)
            self.assertEqual(receipt["next"]["claim"]["id"],state["task_id"])
            self.assertEqual(receipt["next"]["claim"]["epoch"],state["epoch"])
            self.assertEqual(l.git.counts["PATCH"],1)

    def test_final_page_submit_then_ack_replays_without_duplicate_submission(self):
        with Lab() as l:
            p=self.two_page(l); claim=p["claim"]; first,last=p["resume"]["remaining"]
            a=self.page(l,claim,first); l.save(claim,[a],False)
            v=l.view(claim,last); l.receive_image(v)
            b=l.annotation(claim,last,l.normalize())
            def final_ack():
                return l.save(claim,[b],True),l.ack(claim,v)
            with patch.object(chat,"ack_view",side_effect=TimeoutError("cleanup response lost")):
                with self.assertRaises(TimeoutError):
                    final_ack()
            self.assertEqual(l.c.session_state(RID,SESSION)["status"],"submitted")
            done,ack=final_ack()
            self.assertEqual(done["status"],"submitted")
            self.assertEqual(ack["status"],"view_output_released")
            self.assertEqual(l.c.db.execute("SELECT count(*) FROM events WHERE action='submit' AND actor=?",(SESSION,)).fetchone()[0],1)
            self.assertEqual(worker.archive(*l.args(claim))["status"],"archived")

    def test_existing_batch_vocab_resolves_aliases_and_unknown_identically(self):
        with Lab() as l, closing(query.open_vocab(l.vocab_path)) as db:
            single=[query.resolve_one(db,x,True) for x in CANDIDATES]
            batch=query.resolve(db,CANDIDATES)
            self.assertEqual(single,batch["matches"])
            self.assertEqual(batch["normalized_tags"],["scenery","blue_background"])
            self.assertEqual([x["match"] for x in single],["exact","active_alias","exact","unmatched"])
        normal=run_case()
        individual=run_case(per_tag=True)
        self.assertEqual(individual["hashes"],normal["hashes"])
        self.assertEqual(individual["jobs"]-normal["jobs"],9)


if __name__=="__main__":
    unittest.main(verbosity=2)
