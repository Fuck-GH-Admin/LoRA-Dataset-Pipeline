import json
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_author_index import build


class AuthorIndexTests(unittest.TestCase):
    def test_groups_packages_and_deduplicates_work_pages(self):
        rows = [
            {"package_id":"a-1","author_id":10,"author_name":"Author","asset_type":"image_zip",
             "works":[{"work_id":100,"pages":[{"page":0},{"page":1}]}]},
            {"package_id":"a-2","author_id":10,"author_name":"Author","asset_type":"image_zip",
             "works":[{"work_id":100,"pages":[{"page":1},{"page":2}]},{"work_id":101,"pages":[{"page":0}]}]},
            {"package_id":"a-u","author_id":10,"author_name":"Author","asset_type":"ugoira_archive","works":[]},
            {"package_id":"b-1","author_id":20,"author_name":"Other","asset_type":"image_zip",
             "works":[{"work_id":200,"pages":[{"page":0}]}]},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.jsonl"
            path.write_text("".join(json.dumps(x)+"\n" for x in rows), encoding="utf-8")
            authors, metadata = build(path)
        self.assertEqual([x["author_id"] for x in authors], [10, 20])
        first = authors[0]
        self.assertEqual(first["static_page_count"], 4)
        self.assertEqual(first["static_work_count"], 2)
        self.assertEqual(first["package_ids"], ["a-1", "a-2"])
        self.assertEqual(first["ugoira_package_ids"], ["a-u"])
        self.assertEqual(first["works"][0]["page_numbers"], [0, 1, 2])
        self.assertEqual(first["works"][0]["package_ids"], ["a-1", "a-2"])
        self.assertEqual(metadata["package_count"], 4)
        self.assertEqual(metadata["author_count"], 2)


if __name__ == "__main__":
    unittest.main()
