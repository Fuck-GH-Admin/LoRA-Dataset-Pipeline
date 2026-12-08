import contextlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from coordination_v2 import Core
from worker_performance import collect

class PerformanceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.path=self.root/"coord.sqlite";self.tunnel=self.root/"tunnel.sqlite"
        self.c=Core(self.path);self.addCleanup(self.c.close);self.c.bootstrap()
        self.c.open_round("r","a"*64,"b"*40,[])
        self.c.clock=lambda:1000
        with self.c.tx():
            self.c.event("r","worker-x","continuous_session_started","worker-x")
            self.c.event("r","worker-x","worker_operation_started","worker-x",{
                "operation_id":"op1","operation":"prepare-next","before":{"status":"not_started"}})
            self.c.event("r","worker-x","worker_operation_finished","worker-x",{
                "operation_id":"op1","operation":"prepare-next","status":"partial_error","elapsed_ms":25.5,
                "steps":[{"step":"verify_cache","status":"error","ms":20.5,"error_type":"TimeoutError"}],
                "after":{"status":"active_lease"},"error_type":"TimeoutError"})
            self.c.event("r","worker-x","worker_operation_started","worker-x",{"operation_id":"op2","operation":"save-page"})
        with contextlib.closing(sqlite3.connect(self.tunnel)) as d:
            d.execute("""CREATE TABLE plans(id TEXT,payload TEXT,created REAL,started REAL,finished REAL,state TEXT,exit_code INTEGER)""")
            rows=[
                ("one","python3 scripts/worker_v2_cli.py prepare-next --round r --session worker-x --slot 1",990,995,998,"finished",0),
                ("two","/usr/bin/python3 scripts/worker_v2_cli.py save-page --round r --session worker-x",996,997,1000,"failed",1),
                ("other","python3 scripts/worker_v2_cli.py state --round r --session worker-xy",990,995,999,"finished",0),
                ("diagnostic","echo 'python3 scripts/worker_v2_cli.py state --round r --session worker-x'",990,995,999,"finished",0),
                ("wrong-round","python3 scripts/worker_v2_cli.py state --round rr --session worker-x",990,995,999,"finished",0),
            ]
            d.executemany("INSERT INTO plans VALUES(?,?,?,?,?,?,?)",[(i,json.dumps({"command":cmd}),a,b,c,s,e) for i,cmd,a,b,c,s,e in rows]);d.commit()
    def test_compact_read_only_audit_and_overlap(self):
        before=self.path.read_bytes()
        x=collect(self.path,"r","worker-x",self.tunnel)
        self.assertEqual(x["operations_started_without_finish"],1)
        self.assertEqual(x["operation_totals"]["prepare-next"],{"attempts":1,"errors":1,"elapsed_ms":25.5})
        self.assertEqual(x["step_totals"]["verify_cache"]["elapsed_ms"],20.5)
        self.assertEqual(x["tunnel"]["matched_jobs"],2)
        self.assertEqual(x["tunnel"]["runtime_union_seconds"],5)
        self.assertEqual(x["tunnel"]["preview_to_start_sum_seconds"],6)
        self.assertNotIn("command",x["tunnel"]["jobs"][0])
        self.assertEqual(self.path.read_bytes(),before)
    def test_missing_tunnel_and_unknown_session(self):
        self.assertEqual(collect(self.path,"r","worker-x",self.root/"no.db")["tunnel"]["status"],"unavailable")
        self.assertFalse((self.root/"no.db").exists())
        x=collect(self.path,"r","unknown",self.tunnel)
        self.assertEqual(x["tunnel"]["status"],"no_events")
        self.assertEqual(x["operations"],[])

if __name__=="__main__": unittest.main()
