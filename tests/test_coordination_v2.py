"""Synthetic tests only: no network, real images, or production task state."""
import concurrent.futures
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from coordination_v2 import Core, ProtocolError, RAW_RUN, VOCAB, obj, scope_keys

RID = "round-test-v2"
SHA = "a"*64

def author(aid, sizes=(1,)):
    package = "pkg-"+str(aid)
    works = [{"work_id": aid*100+i+1, "page_numbers": list(range(n)),
              "package_ids": [package]} for i,n in enumerate(sizes)]
    return {"author_id":aid,"author_name":str(aid),"works":works,
            "static_page_count":sum(sizes),"static_work_count":len(works),
            "package_ids":[package],"ugoira_package_ids":[]}

def bundle(aid,w,p):
    k={"work_id":w,"page":p,"author_id":aid}
    return {"refined":{**k,"schema_version":"1.2","vocabulary_version":VOCAB,
                       "image_sha256":SHA,"caption":"Synthetic fixture.",
                       "caption_zh":"测试占位","characters":{},"watermark":{"present":False,"note":None}},
            "normalized":{**k,"normalized_tags":["scenery"]},
            "search_zh":{**k,"search_tags_zh":["测试"]}}

def reserve_all(c, catalog):
    result = []
    for i in range(10):
        r=c.reserve(RID,"coordinator",f"op-{i}",catalog)
        assert r==c.reserve(RID,"coordinator",f"op-{i}",catalog)
        result+=r
        if not r: break
    return result

def fake_verify(c, entries):
    # Fixture injection deliberately bypasses real verification ONLY in temporary test DB.
    for e in entries:
        aid=e["author_id"]
        with c.tx():
            for pid in e["package_ids"]:
                c.db.execute("INSERT INTO verified_packages VALUES(?,?,?)",(RID,pid,obj({"synthetic":True})))
            for t in c.task_rows(RID,aid):
                s=json.loads(t["scope"])
                c.db.execute("INSERT INTO preflight VALUES(?,?)",(t["id"],obj({"status":"pass","static_pages":len(s["pages"])})))
                for w,p in scope_keys(s):
                    c.db.execute("INSERT INTO verified_pages VALUES(?,?,?,?,?,?)",
                                 (RID,w,p,SHA,s["package_ids"][0],"/synthetic/not-an-image"))
        c.publish(RID,aid,"coordinator",e["epoch"])

class Tests(unittest.TestCase):
    def test_coordinator_window_96_and_legacy_bounds(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"window.sqlite3"
            c=Core(path);c.bootstrap();c.open_round(RID,SHA,"b"*40,[])
            catalog=[author(i) for i in range(1,193)]
            try:
                first=c.reserve(RID,"coord-a","window-a",catalog)
                self.assertEqual(len(first),96)
                self.assertEqual(first,c.reserve(RID,"coord-a","window-a",catalog,96))
                # A second independent coordinator cannot re-reserve the first window.
                second=c.reserve(RID,"coord-b","window-b",catalog,96)
                self.assertGreater(len(second),0)
                self.assertLessEqual(len(second),96)
                self.assertFalse({x["author_id"] for x in first}&{x["author_id"] for x in second})
                for n in (15,97):
                    with self.assertRaises(ProtocolError):
                        c.reserve(RID,"coord-c",f"bad-{n}",catalog,n)
                self.assertEqual(c.db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            finally:
                c.close()
    def test_25_parallel_claims_and_saves(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"test.sqlite3"
            c=Core(path)
            c.bootstrap()
            retained={"author_id":999,"status":"submitted","scope":{"pages":[{"work_id":99901,"page":0}]}}
            c.open_round(RID,SHA,"b"*40,[retained])
            catalog=[author(i) for i in range(1,26)]+[author(999)]
            entries=reserve_all(c,catalog)
            self.assertEqual(len(entries),25)
            self.assertEqual(len({e["author_id"] for e in entries}),25)
            self.assertNotIn(999,{e["author_id"] for e in entries})
            with self.assertRaises(ProtocolError):
                c.publish(RID,entries[0]["author_id"],"coordinator",1)
            fake_verify(c,entries)
            start=threading.Barrier(25,timeout=30)
            submit=threading.Barrier(25,timeout=30)
            def worker(i):
                w=Core(path)
                try:
                    session=f"worker-{i}"
                    start.wait()
                    t=w.claim(RID,session)
                    assert t is not None
                    assert w.claim(RID,session)["id"]==t["id"]
                    aid=t["author_id"]; epoch=t["epoch"]
                    rows=[bundle(aid,*k) for k in scope_keys(t["scope"])]
                    submit.wait()
                    done=w.save(RID,t["id"],session,epoch,rows,True,"Synthetic test report")
                    assert done["status"]=="submitted"
                    assert w.save(RID,t["id"],session,epoch,rows,True,"Synthetic test report")["status"]=="submitted"
                    return t["id"]
                finally:
                    w.close()
            with concurrent.futures.ThreadPoolExecutor(max_workers=25) as pool:
                tids=list(pool.map(worker,range(25)))
            self.assertEqual(len(set(tids)),25)
            self.assertIsNone(c.claim(RID,"extra-worker"))
            s=c.status()
            self.assertEqual(s["tasks"],{"submitted":25})
            self.assertEqual(s["authors"],{"complete":25})
            self.assertEqual(s["complete_author_pages"],25)
            self.assertEqual(c.db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            print("25 parallel sessions: 25 distinct claims, 25 atomic submissions, 0 duplicates; fixture only")
            c.close()

    def test_whole_author_gate_and_fencing(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"test.sqlite3"
            now=[100000.0]
            c=Core(path,clock=lambda:now[0]);c.bootstrap();c.open_round(RID,SHA,"b"*40,[])
            entries=reserve_all(c,[author(44,(30,31))])
            self.assertEqual(len(entries),1)
            self.assertEqual(len(entries[0]["task_ids"]),2)
            fake_verify(c,entries)
            first=c.claim(RID,"old-worker")
            now[0]+=10801
            second=c.claim(RID,"replacement")
            # An unclaimed task may be selected first; claim the expired task with a second replacement if so.
            if second["id"]!=first["id"]:
                other=second
                second=c.claim(RID,"replacement-2")
            else:
                other=c.claim(RID,"other")
            self.assertEqual(second["id"],first["id"])
            self.assertEqual(second["epoch"],first["epoch"]+1)
            with self.assertRaises(ProtocolError):
                c.heartbeat(RID,first["id"],"old-worker",first["epoch"])
            rows=[bundle(44,*k) for k in scope_keys(second["scope"])]
            with self.assertRaises(ProtocolError):
                c.save(RID,second["id"],second["owner"],second["epoch"],rows[:1],True,"incomplete")
            self.assertEqual(c.status()["saved_pages"],0)
            c.save(RID,second["id"],second["owner"],second["epoch"],rows,True,"fixture")
            self.assertEqual(c.status()["complete_author_pages"],0)
            with self.assertRaises(ProtocolError):
                c.export_author(RID,44)
            c.save(RID,other["id"],other["owner"],other["epoch"],
                   [bundle(44,*k) for k in scope_keys(other["scope"])],True,"fixture")
            self.assertEqual(c.status()["complete_author_pages"],61)
            exported=c.export_author(RID,44)
            self.assertEqual(len(exported["refined.jsonl"].splitlines()),61)
            print("Split author: partial submission rejected, stale epoch fenced, 61/61 required before export")
            c.close()

if __name__=="__main__":
    unittest.main(verbosity=2)
