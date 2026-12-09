import sqlite3
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from session_audit import audit_worker, audit_coordinator

class SessionAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.db=sqlite3.connect(Path(self.tmp.name)/"audit.db"); self.db.row_factory=sqlite3.Row
        self.db.executescript('''
        CREATE TABLE events(seq INTEGER PRIMARY KEY,at REAL,round_id TEXT,actor TEXT,action TEXT,entity TEXT,detail TEXT);
        CREATE TABLE worker_batch_slots(round_id TEXT,session TEXT,slot INTEGER,task_id TEXT,epoch INTEGER,pages INTEGER,archive_handled INTEGER,stop_reason TEXT);
        CREATE TABLE tasks(id TEXT,author_id INTEGER,status TEXT,stage TEXT,owner TEXT,lease REAL,scope TEXT,epoch INTEGER DEFAULT 1);
        CREATE TABLE outputs(task_id TEXT);
        CREATE TABLE coordinator_plans(round_id TEXT,session TEXT,op_id TEXT,result TEXT);
        CREATE TABLE reservations(round_id TEXT,session TEXT,op_id TEXT,result TEXT);
        CREATE TABLE authors(round_id TEXT,author_id INTEGER,status TEXT,lease REAL,reason TEXT,owner TEXT);
        CREATE TABLE coordinator_requests(round_id TEXT,session TEXT,request_id TEXT,commit_sha TEXT);
        ''')
    def test_archived_without_next_slot(self):
        self.db.execute("INSERT INTO worker_batch_slots VALUES('r','w',1,'t',1,1,1,NULL)")
        self.db.execute("INSERT INTO tasks(id,author_id,status,stage,owner,lease,scope) VALUES('t',7,'submitted','submitted','w',0,'{}')")
        self.assertEqual(audit_worker(self.db,'r','w',100)['classification'],'archived_no_next_slot')
    def test_expired_claim(self):
        self.db.execute("INSERT INTO worker_batch_slots VALUES('r','w',1,'t',1,1,0,NULL)")
        self.db.execute("INSERT INTO tasks(id,author_id,status,stage,owner,lease,scope) VALUES('t',7,'claimed','claimed','w',50,'{}')")
        self.assertEqual(audit_worker(self.db,'r','w',100)['classification'],'claimed_no_resume')
    def test_running_expired_task(self):
        self.db.execute("INSERT INTO worker_batch_slots VALUES('r','w',1,'t',1,1,0,NULL)")
        self.db.execute("INSERT INTO tasks(id,author_id,status,stage,owner,lease,scope) VALUES('t',7,'running','normalization','w',50,'{}')")
        self.assertEqual(audit_worker(self.db,'r','w',100)['classification'],'expired_mid_task')
    def test_resource_verified_without_view(self):
        self.db.execute("INSERT INTO worker_batch_slots VALUES('r','w',1,'t',1,1,0,NULL)")
        self.db.execute("INSERT INTO tasks(id,author_id,status,stage,owner,lease,scope) VALUES('t',7,'running','visual_refinement','w',50,'{}')")
        self.db.execute("INSERT INTO events VALUES(1,40,'r','w','worker_resource_verified','t','{}')")
        self.assertEqual(audit_worker(self.db,'r','w',100)['classification'],'resource_verified_no_view')
    def test_valid_terminal_receipt(self):
        self.db.execute("INSERT INTO worker_batch_slots VALUES('r','w',1,NULL,NULL,0,0,'no_claimable_task')")
        self.assertEqual(audit_worker(self.db,'r','w',100)['classification'],'normal_terminal')
    def test_stale_resource_verified_no_view_is_not_reported_as_active(self):
        self.db.execute("INSERT INTO worker_batch_slots VALUES('r','w',1,'t',1,1,0,NULL)")
        self.db.execute("INSERT INTO tasks(id,author_id,status,stage,owner,lease,scope) VALUES('t',7,'running','visual_refinement','w',200,'{\"pages\":[[101,0]]}')")
        self.db.execute("INSERT INTO events VALUES(1,40,'r','w','worker_resource_verified','t','{}')")
        result=audit_worker(self.db,'r','w',100,30)
        self.assertEqual(result['classification'],'stale_resource_verified_no_view')
        self.assertEqual(result['inactive_seconds'],60)

    def test_stale_viewed_task_is_distinguished_from_fresh_active_task(self):
        self.db.execute("INSERT INTO worker_batch_slots VALUES('r','w',1,'t',1,1,0,NULL)")
        self.db.execute("INSERT INTO tasks(id,author_id,status,stage,owner,lease,scope) VALUES('t',7,'running','visual_refinement','w',200,'{\"pages\":[[101,0]]}')")
        self.db.execute("INSERT INTO events VALUES(1,50,'r','w','worker_cache_view','t','{}')")
        self.assertEqual(audit_worker(self.db,'r','w',100,30)['classification'],'stale_mid_task')
        self.assertEqual(audit_worker(self.db,'r','w',100,60)['classification'],'active_task')

    def test_stale_claimed_task_is_reported_without_stealing_lease(self):
        self.db.execute("INSERT INTO worker_batch_slots VALUES('r','w',1,'t',1,1,0,NULL)")
        self.db.execute("INSERT INTO tasks(id,author_id,status,stage,owner,lease,scope) VALUES('t',7,'claimed','claimed','w',200,'{\"pages\":[[101,0]]}')")
        self.db.execute("INSERT INTO events VALUES(1,40,'r','w','claim','t','{}')")
        result=audit_worker(self.db,'r','w',100,30)
        self.assertEqual(result['classification'],'stale_claimed_no_resume')
        self.assertEqual(result['inactive_seconds'],60)
        self.assertEqual(self.db.execute("SELECT lease FROM tasks WHERE id='t'").fetchone()[0],200)

    def test_old_coordinator_history_is_not_recent_interruption(self):
        self.db.execute("INSERT INTO coordinator_plans VALUES('r','c','op','{}')")
        self.db.execute("INSERT INTO events VALUES(1,1,'r','c','publish','1','{}')")
        self.assertEqual(audit_coordinator(self.db,'r','c',100000)['classification'],'historical_or_needs_review')
    def test_coordinator_terminal_receipt(self):
        self.db.execute("INSERT INTO events VALUES(1,90,'r','c','session_terminal','op','{\"role\":\"coordinator\",\"reason\":\"no_claimable_author\"}')")
        self.assertEqual(audit_coordinator(self.db,'r','c',100)['classification'],'normal_terminal')
    def test_coordinator_prepared_but_not_published(self):
        self.db.execute("INSERT INTO coordinator_plans VALUES('r','c','op','{\"authors\":[{\"author_id\":7}]}')")
        self.assertEqual(audit_coordinator(self.db,'r','c',100)['classification'],'prepared_no_dispatch')

    def test_transferred_worker_not_active(self):
        self.db.execute("INSERT INTO worker_batch_slots VALUES('r','w',1,'t',1,1,0,NULL)")
        self.db.execute("INSERT INTO tasks VALUES('t',7,'running','visual_refinement','other',200,'{}',2)")
        result=audit_worker(self.db,'r','w',100)
        self.assertEqual(result["classification"],"fenced")
        self.assertFalse(result["has_active_lease"])

    def test_submitted_waiting_archive(self):
        self.db.execute("INSERT INTO worker_batch_slots VALUES('r','w',1,'t',1,1,0,NULL)")
        self.db.execute("INSERT INTO tasks VALUES('t',7,'submitted','submitted','w',0,'{}',1)")
        self.assertEqual(audit_worker(self.db,'r','w',100)["classification"],"submitted_no_archive")

if __name__=='__main__': unittest.main()
