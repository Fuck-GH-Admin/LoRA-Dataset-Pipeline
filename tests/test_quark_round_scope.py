import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from prepare_round_inputs import validate_visual_scope

def pkg(pid, author, works, asset="image_zip"):
    return {"package_id": pid, "author_id": author, "asset_type": asset,
            "works": [{"work_id": w, "pages": [{"page": p} for p in pages]} for w, pages in works]}

class RoundScopeTests(unittest.TestCase):
    def setUp(self):
        self.rows = [pkg("a", 10, [(1,[0,1]),(2,[0])]), pkg("b",10,[(1,[2]),(3,[0])]),
                     pkg("other",20,[(4,[0])]), pkg("animation",10,[],"ugoira_archive")]
    def scope(self, pairs, packages, complete=False, authors=[10]):
        return {"author_ids":authors,"asset_types":["image_zip"],"pages":[{"work_id":w,"page":p} for w,p in pairs],
                "work_ids":sorted({w for w,p in pairs}),"package_ids":packages,"complete_author":complete}
    def test_shared_package_and_whole_work(self):
        a=self.scope([(1,0),(1,1),(1,2)],["a","b"])
        b=self.scope([(2,0)],["a"])
        self.assertEqual(validate_visual_scope(self.rows,a,"a")[1],{"a","b"})
        self.assertEqual(validate_visual_scope(self.rows,b,"b")[0],{(2,0)})
    def test_whole_static_author_excludes_animation(self):
        s=self.scope([(1,0),(1,1),(1,2),(2,0),(3,0)],["a","b"],True)
        self.assertEqual(len(validate_visual_scope(self.rows,s,"a")[0]),5)
    def test_missing_page_or_package_rejected(self):
        for s in [self.scope([(1,0),(1,1)],["a"]),self.scope([(1,0),(1,1),(1,2)],["a"])]:
            with self.assertRaises(AssertionError): validate_visual_scope(self.rows,s,"a")
    def test_wrong_author_or_incomplete_author_rejected(self):
        for s in [self.scope([(4,0)],["other"]),self.scope([(2,0)],["a"],True),self.scope([(2,0)],["a"],False,[10,20])]:
            with self.assertRaises(AssertionError): validate_visual_scope(self.rows,s,"a")
    def test_extra_package_and_duplicate_page_rejected(self):
        for s in [self.scope([(2,0)],["a","b"]),self.scope([(2,0),(2,0)],["a"])]:
            with self.assertRaises(AssertionError): validate_visual_scope(self.rows,s,"a")
