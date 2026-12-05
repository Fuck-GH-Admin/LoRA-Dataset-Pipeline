import json
import hashlib
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from plan_quark_retrieval import plan, plan_request, ExportError

class RetrievalPlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.write("metadata/package-manifest.jsonl", {"package_id":"a-001","asset_type":"ugoira_archive","quark_directory":"a","archive_name":"a.zip","archive_size":1,"archive_sha256":"0"*64,"volumes":[{"number":1,"file":"a.zip","size":1,"sha256":"0"*64}]})
        self.write("tasks/registry/retrieval-queue.json", {"active":[],"waiting":[]})
    def write(self,path,data):
        p=self.root/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(data),encoding="utf-8")
    def test_manual_selection(self):
        self.assertEqual(plan("workflow_dispatch","refs/heads/main",{"inputs":{"package_ids":"a-001 a-001"}},self.root),["a-001"])
    def test_pr_and_unrelated_push_no_export(self):
        self.assertEqual(plan("pull_request","refs/heads/main",{},self.root),[])
        self.assertEqual(plan("push","refs/heads/main",{"head_commit":{"added":["README.md"]}},self.root),[])
    def test_active_claim_request(self):
        r={"request_id":"req-001","task_id":"task-001","worker_session_id":"worker-001","package_id":"a-001","ticket":1}
        self.write("tasks/registry/retrieval-queue.json",{"active":[r],"waiting":[]})
        self.write("tasks/claims/task-001.json",{"worker_session_id":"worker-001","status":"retrieving","scope":{"package_ids":["a-001"]}})
        self.write("tasks/retrieval-requests/req-001.json",r)
        event={"head_commit":{"added":["tasks/retrieval-requests/req-001.json"]}}
        self.assertEqual(plan("push","refs/heads/main",event,self.root),["a-001"])
        self.write("tasks/claims/task-001.json",{"worker_session_id":"other","status":"retrieving","scope":{"package_ids":["a-001"]}})
        with self.assertRaises(ExportError):
            plan("push","refs/heads/main",event,self.root)
        with self.assertRaises(ExportError):
            plan("workflow_dispatch","refs/heads/main",{"inputs":{"package_ids":"a-001"}},self.root)
    def test_smoke(self):
        self.write("tasks/retrieval-requests/smoke-001.json",{"mode":"coordinator_smoke","request_id":"smoke-001","package_id":"a-001"})
        self.assertEqual(plan("push","refs/heads/main",{"head_commit":{"added":["tasks/retrieval-requests/smoke-001.json"]}},self.root),["a-001"])

    def test_coordinator_prefetch_batch(self):
        manifest_path = self.root / "metadata/package-manifest.jsonl"
        manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        request = {"mode":"coordinator_prefetch","request_id":"prefetch-round02-001","coordinator_session_id":"coordinator-round02","round_id":"02","manifest_sha256":manifest_sha,"package_ids":["a-001"]}
        path = "tasks/retrieval-requests/prefetch-round02-001.json"
        self.write(path, request)
        self.assertEqual(plan("push","refs/heads/main",{"head_commit":{"added":[path]}},self.root),["a-001"])

    def test_coordinator_prefetch_does_not_wait_for_legacy_fifo(self):
        manifest_path = self.root / "metadata/package-manifest.jsonl"
        manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        request = {"mode":"coordinator_prefetch","request_id":"prefetch-round02-002","coordinator_session_id":"coordinator-round02","round_id":"02","manifest_sha256":manifest_sha,"package_ids":["a-001"]}
        path = "tasks/retrieval-requests/prefetch-round02-002.json"
        self.write(path, request)
        self.write("tasks/registry/retrieval-queue.json", {"active":[{"request_id":"old"}],"waiting":[{"request_id":"older"}]})
        self.assertEqual(plan("push","refs/heads/main",{"head_commit":{"added":[path]}},self.root),["a-001"])


    def test_coordinator_prefetch_does_not_need_legacy_fifo_file(self):
        (self.root / "tasks/registry/retrieval-queue.json").unlink()
        manifest_path = self.root / "metadata/package-manifest.jsonl"
        manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        request = {
            "mode":"coordinator_prefetch",
            "request_id":"prefetch-no-fifo-001",
            "coordinator_session_id":"coordinator-a",
            "round_id":"round-a",
            "manifest_sha256":manifest_sha,
            "package_ids":["a-001"],
        }
        path = "tasks/retrieval-requests/prefetch-no-fifo-001.json"
        self.write(path, request)
        self.assertEqual(
            plan("push","refs/heads/main",{"head_commit":{"added":[path]}},self.root),
            ["a-001"],
        )

    def test_coordinator_prefetch_rejects_manifest_mismatch(self):
        request = {"mode":"coordinator_prefetch","request_id":"prefetch-round02-003","coordinator_session_id":"coordinator-round02","round_id":"02","manifest_sha256":"f"*64,"package_ids":["a-001"]}
        path = "tasks/retrieval-requests/prefetch-round02-003.json"
        self.write(path, request)
        with self.assertRaises(ExportError):
            plan("push","refs/heads/main",{"head_commit":{"added":[path]}},self.root)

    def test_coordinator_prefetch_rejects_duplicate_packages(self):
        manifest_path = self.root / "metadata/package-manifest.jsonl"
        manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        request = {"mode":"coordinator_prefetch","request_id":"prefetch-round02-004","coordinator_session_id":"coordinator-round02","round_id":"02","manifest_sha256":manifest_sha,"package_ids":["a-001","a-001"]}
        path = "tasks/retrieval-requests/prefetch-round02-004.json"
        self.write(path, request)
        with self.assertRaises(ExportError):
            plan("push","refs/heads/main",{"head_commit":{"added":[path]}},self.root)

    def test_coordinator_prefetch_volume_artifacts_returns_one_matrix_item_per_volume(self):
        manifest_path = self.root / "metadata/package-manifest.jsonl"
        manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        request = {
            "mode":"coordinator_prefetch",
            "delivery_mode":"volume_artifacts",
            "request_id":"prefetch-volumes-001",
            "coordinator_session_id":"coordinator-round03",
            "round_id":"03",
            "manifest_sha256":manifest_sha,
            "package_ids":["a-001"]
        }
        path = "tasks/retrieval-requests/prefetch-volumes-001.json"
        self.write(path, request)
        result = plan_request(
            "push","refs/heads/main",{"head_commit":{"added":[path]}},self.root
        )
        self.assertEqual(result["packages"],[])
        self.assertEqual(len(result["volume_parts"]),1)
        self.assertEqual(result["volume_parts"][0]["package_id"],"a-001")
        self.assertEqual(result["volume_parts"][0]["volume_number"],1)
        self.assertEqual(result["volume_parts"][0]["volume_size"],1)

    def test_volume_artifact_mode_rejects_volume_over_45mb(self):
        manifest_path = self.root / "metadata/package-manifest.jsonl"
        row = json.loads(manifest_path.read_text())
        row["archive_size"] = 45_000_001
        row["volumes"][0]["size"] = 45_000_001
        self.write("metadata/package-manifest.jsonl", row)
        manifest_sha = hashlib.sha256((self.root/"metadata/package-manifest.jsonl").read_bytes()).hexdigest()
        request = {
            "mode":"coordinator_prefetch","delivery_mode":"volume_artifacts",
            "request_id":"prefetch-volumes-002","coordinator_session_id":"coordinator-round03",
            "round_id":"03","manifest_sha256":manifest_sha,"package_ids":["a-001"]
        }
        path = "tasks/retrieval-requests/prefetch-volumes-002.json"
        self.write(path,request)
        with self.assertRaises(ExportError):
            plan_request("push","refs/heads/main",{"head_commit":{"added":[path]}},self.root)

    def test_volume_artifact_mode_can_retry_only_requested_volume_numbers(self):
        manifest_path = self.root / "metadata/package-manifest.jsonl"
        row = json.loads(manifest_path.read_text())
        row["archive_size"] = 3
        row["volumes"] = [
            {"number":1,"file":"a.zip.001","size":1,"sha256":"0"*64},
            {"number":2,"file":"a.zip.002","size":1,"sha256":"1"*64},
            {"number":3,"file":"a.zip.003","size":1,"sha256":"2"*64},
        ]
        self.write("metadata/package-manifest.jsonl",row)
        manifest_sha=hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        request={
            "mode":"coordinator_prefetch","delivery_mode":"volume_artifacts",
            "request_id":"prefetch-volumes-retry-003","coordinator_session_id":"coordinator-round03",
            "round_id":"03","manifest_sha256":manifest_sha,"package_ids":["a-001"],
            "volume_numbers":[3]
        }
        path="tasks/retrieval-requests/prefetch-volumes-retry-003.json"
        self.write(path,request)
        result=plan_request("push","refs/heads/main",{"head_commit":{"added":[path]}},self.root)
        self.assertEqual(result["packages"],[])
        self.assertEqual([x["volume_number"] for x in result["volume_parts"]],[3])
