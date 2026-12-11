"""Page facade against actual transactional core and isolated local Git/image fixtures."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"experiments/worker-throughput"))
from bench import Lab, RID, SESSION, worker, chat, obj
import worker_page_cli as page


class PageTests(unittest.TestCase):
    def image(self, lab, packet):
        t = packet["ticket"]
        k = (t["work_id"], t["page"])
        claim = {"id": t["task_id"], "epoch": t["epoch"], "author_id": packet["author_id"]}
        view = lab.view(claim, k)
        lab.receive_image(view)
        b = lab.annotation(claim, k, lab.normalize())
        a = {"refined": b["refined"], "normalized_tags": b["normalized"]["normalized_tags"],
             "search_tags_zh": b["search_zh"]["search_tags_zh"]}
        return {"ticket": t, "annotation": a, "view_jobs": [view["job_id"]]}

    def fetch(self, lab):
        packet = page.fetch(lab.c, SESSION)
        self.assertEqual(packet["status"], "page", packet)
        self.assertEqual(packet["raw"]["work_id"], packet["ticket"]["work_id"])
        self.assertEqual(packet["raw"]["page"], packet["ticket"]["page"])
        self.assertEqual(set(packet["raw"]["predictions"]), {"pixai_v1", "camie_v2"})
        self.assertNotIn("plan", packet)
        self.assertNotIn("inputs", packet)
        self.assertTrue(chat.VIEW_COMMAND.fullmatch(packet["view_command"]))
        return packet

    def submit(self, lab, payload):
        result = page.report(lab.c, SESSION, payload)
        self.assertNotEqual(result["status"], "error", result)
        self.assertEqual(result["warnings"], [], result)
        for j in payload["view_jobs"]:
            self.assertFalse((lab.tunnel/"jobs"/j/"stdout").exists())
            lab.acknowledged.add(j)
        return result

    def test_complete_loop_piggyback_and_replay(self):
        with Lab() as l:
            r = self.fetch(l)
            pages = tasks = fetches = 0
            while r["status"] == "page":
                p = self.image(l, r)
                result = self.submit(l, p)
                replay = self.submit(l, p)
                self.assertTrue(replay["replayed"])
                self.assertTrue(replay["saved"])
                pages += 1
                if "next_page" in result:
                    r = result["next_page"]
                    self.assertEqual(replay["next_page"]["ticket"], r["ticket"])
                else:
                    tasks += 1
                    self.assertEqual(result["status"], "archived")
                    # No extra claim during report, even after exact replay.
                    self.assertEqual(l.c.session_state(RID, SESSION)["task_id"], p["ticket"]["task_id"])
                    r = page.fetch(l.c, SESSION)
                    fetches += 1
            self.assertEqual((pages,tasks,fetches), (3,2,2))
            self.assertEqual(r["status"], "empty")
            self.assertEqual(page.fetch(l.c, SESSION)["reason"], "no_claimable_task")
            l.finish_result()

    def test_late_replay_does_not_advance_or_claim(self):
        with Lab() as l:
            r = self.fetch(l)
            while True:
                p = self.image(l, r)
                result = self.submit(l, p)
                if "next_page" not in result: break
                r = result["next_page"]
            other = self.fetch(l)
            self.assertNotEqual(other["ticket"]["task_id"], p["ticket"]["task_id"])
            before = l.c.session_state(RID, SESSION)
            replay = self.submit(l, p)
            self.assertEqual(replay["status"], "already_submitted")
            self.assertEqual(l.c.session_state(RID, SESSION), before)

    def test_wrong_job_and_wrong_sha_rejected_without_save(self):
        with Lab() as l:
            r = self.fetch(l)
            p = self.image(l, r)
            bad = json.loads(obj(p)); bad["view_jobs"] = ["a"*32]
            self.assertEqual(page.report(l.c, SESSION, bad)["status"], "error")
            self.assertEqual(l.c.status()["saved_pages"], 0)
            bad = json.loads(obj(p)); bad["ticket"]["image_sha256"] = "a"*64
            self.assertEqual(page.report(l.c, SESSION, bad)["status"], "error")
            self.assertEqual(l.c.status()["saved_pages"], 0)
            result = self.submit(l, p)
            bad = json.loads(obj(p)); bad["annotation"]["refined"]["caption"] = "conflicting"
            self.assertEqual(page.report(l.c, SESSION, bad)["status"], "error")
            self.assertEqual(l.c.status()["saved_pages"], 1)
            if "next_page" in result:
                r2 = result["next_page"]
                p2 = self.image(l, r2)
                p2["view_jobs"] = p["view_jobs"]
                self.assertEqual(page.report(l.c, SESSION, p2)["status"], "error")
                self.assertEqual(l.c.status()["saved_pages"], 1)

    def test_archiving_response_loss_recovered(self):
        with Lab() as l:
            r = self.fetch(l)
            while r["remaining_pages"] > 1:
                r = self.submit(l, self.image(l, r))["next_page"]
            p = self.image(l, r)
            l.git.fail_after_ref = True
            failed = page.report(l.c, SESSION, p)
            self.assertEqual(failed["status"], "error", failed)
            self.assertEqual(failed["cursor"]["status"], "submitted")
            self.assertEqual(l.git.counts["PATCH"], 1)
            head = l.git.head()
            recovered = self.submit(l, p)
            self.assertTrue(recovered["replayed"])
            self.assertEqual(recovered["status"], "archived")
            self.assertEqual(l.git.head(), head)
            self.assertEqual(l.git.counts["PATCH"], 1)

    def test_lost_checkpoint_reply_and_pruned_view_receipt(self):
        with Lab() as l:
            r = self.fetch(l)
            p = self.image(l, r)
            result = self.submit(l, p)
            with l.tunnel_db:
                l.tunnel_db.execute("DELETE FROM plans WHERE id=?", (p["view_jobs"][0],))
            replay = page.report(l.c, SESSION, p)
            self.assertTrue(replay["saved"], replay)
            self.assertTrue(replay["replayed"])
            self.assertEqual(len(replay["warnings"]), 1)
            self.assertEqual(l.c.status()["saved_pages"], 1)

    def test_review_disposition_retains_hold_and_does_not_annotate(self):
        with Lab() as l:
            r = self.fetch(l)
            p = self.image(l, r)
            held = {"ticket": p["ticket"], "disposition": "review_required",
                    "reason": "Synthetic content-review state-machine test", "view_jobs": p["view_jobs"]}
            result = page.report(l.c, SESSION, held)
            self.assertEqual(result["status"], "review_required", result)
            self.assertEqual(l.c.status()["saved_pages"], 0)
            self.assertEqual(page.report(l.c, SESSION, held)["status"], "review_required")
            nxt = self.fetch(l)
            self.assertNotEqual(nxt["ticket"]["task_id"], p["ticket"]["task_id"])
            self.assertEqual(l.c.status()["tasks"]["review_required"], 1)

    def test_expired_old_page_is_fenced(self):
        with Lab() as l:
            r = self.fetch(l)
            p = self.image(l, r)
            l.c.db.execute("UPDATE tasks SET lease=0 WHERE id=?", (p["ticket"]["task_id"],))
            result = page.report(l.c, SESSION, p)
            self.assertEqual(result["status"], "error", result)
            self.assertEqual(l.c.status()["saved_pages"], 0)
            self.assertEqual(page.fetch(l.c, SESSION)["status"], "interrupted")

    def test_fetch_refuses_inconsistent_original_sha(self):
        with Lab() as l:
            r = self.fetch(l)
            tid = r["ticket"]["task_id"]
            row = l.c.db.execute("SELECT payload FROM task_inputs WHERE task_id=?", (tid,)).fetchone()
            data = json.loads(row[0])
            data["raw"][0]["sha256"] = "a"*64
            l.c.db.execute("UPDATE task_inputs SET payload=? WHERE task_id=?", (obj(data),tid))
            result = page.fetch(l.c, SESSION)
            self.assertEqual(result["status"], "error")
            self.assertIn("SHA mismatch", result["error"])
            self.assertEqual(l.c.status()["saved_pages"], 0)


if __name__ == "__main__":
    unittest.main()
