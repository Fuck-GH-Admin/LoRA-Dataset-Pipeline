import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class RenderWorkerPromptTests(unittest.TestCase):
    def test_renders_all_placeholders_from_claim(self):
        claim = {
            "task_id": "refine-test-001",
            "coordinator_session_id": "coordinator-01",
            "worker_session_id": "worker-01",
            "operation": "gpt_refine",
            "output_path": "tasks/results/refine-test-001/",
            "expected_coverage": "2 works, 3 pages",
            "task_instructions": "Focus on character identity and caption completeness.",
            "scope": {
                "author_ids": [123],
                "package_ids": ["123-pkg-001"],
                "work_ids": [456, 457],
                "pages": [{"work_id": 457, "page": 1}, {"work_id": 456, "page": 0}],
                "complete_author": False,
            },
            "inputs": {
                "base_commit": "abcdef0123456789",
                "source_run_id": "pixiv-dual-test",
                "vocabulary_version": "danbooru-test-v1",
                "schema_version": "1.2",
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            claim_path = temp / "claim.json"
            output_path = temp / "prompt.md"
            claim_path.write_text(json.dumps(claim), encoding="utf-8")
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "render_worker_prompt.py"),
                    "--claim", str(claim_path),
                    "--template", str(ROOT / "prompts" / "WORKER_TASK_PROMPT_TEMPLATE.md"),
                    "--output", str(output_path),
                ],
                check=True,
            )
            rendered = output_path.read_text(encoding="utf-8")
            self.assertIn("refine-test-001", rendered)
            self.assertIn("123-pkg-001", rendered)
            self.assertIn("456:p0, 457:p1", rendered)
            self.assertIn("Focus on character identity and caption completeness.", rendered)
            self.assertNotRegex(rendered, r"{{[A-Z0-9_]+}}")


if __name__ == "__main__":
    unittest.main()
