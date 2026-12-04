import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.recover_quark_package_volumes import recover


class SplitVolumeRecoveryTests(unittest.TestCase):
    def test_reassemble_three_independent_volume_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive_bytes_path = root / "source.zip"
            with zipfile.ZipFile(archive_bytes_path,"w") as z:
                z.writestr("Artist (1)/11_p0.jpg",b"image bytes")
            archive_bytes = archive_bytes_path.read_bytes()
            cuts = [archive_bytes[:len(archive_bytes)//3], archive_bytes[len(archive_bytes)//3:2*len(archive_bytes)//3], archive_bytes[2*len(archive_bytes)//3:]]
            volumes=[]
            artifact_paths=[]
            for index,data in enumerate(cuts,1):
                filename=f"package-0001.zip.{index:03d}"
                volumes.append({"number":index,"file":filename,"size":len(data),"sha256":hashlib.sha256(data).hexdigest()})
                artifact=root/f"artifact-{index}.zip"
                with zipfile.ZipFile(artifact,"w",compression=zipfile.ZIP_STORED) as z:
                    prefix="packages/author-1-work-11-0001"
                    report={"package_id":"author-1-work-11-0001","asset_type":"image_zip","archive_name":"package-0001.zip","archive_size":len(archive_bytes),"archive_sha256":hashlib.sha256(archive_bytes).hexdigest(),"volume_count":3,"volume":{"number":index,"file":filename,"size":len(data),"sha256":hashlib.sha256(data).hexdigest()},"status":"volume_verified"}
                    z.writestr(prefix+"/volume.json",json.dumps(report))
                    z.writestr(prefix+"/volumes/"+filename,data)
                artifact_paths.append(artifact)
            package={
                "package_id":"author-1-work-11-0001","asset_type":"image_zip","author_id":1,"author_name":"Artist",
                "quark_directory":"traindata/pixiv_downloads/Artist (1)","archive_name":"package-0001.zip",
                "archive_size":len(archive_bytes),"archive_sha256":hashlib.sha256(archive_bytes).hexdigest(),
                "volumes":volumes,"works":[{"work_id":11,"page_count":1,"pages":[{"page":0,"filename":"11_p0.jpg","path":"Artist (1)/11_p0.jpg"}]}]
            }
            manifest=root/"manifest.jsonl"
            manifest.write_text(json.dumps(package)+"\\n",encoding="utf-8")
            output=root/"recovered"
            report=recover(artifact_paths,manifest,package["package_id"],output,True)
            self.assertEqual(report["status"],"verified")
            self.assertEqual(report["volume_count"],3)
            self.assertEqual((output/"package-0001.zip").read_bytes(),archive_bytes)
            self.assertEqual((output/"images"/"Artist (1)"/"11_p0.jpg").read_bytes(),b"image bytes")

    def test_missing_volume_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            artifact=root/"empty.zip"
            with zipfile.ZipFile(artifact,"w") as z:
                pass
            package={"package_id":"p","asset_type":"image_zip","archive_name":"p.zip","archive_size":1,"archive_sha256":"0"*64,"volumes":[{"number":1,"file":"p.zip.001","size":1,"sha256":"0"*64}],"works":[]}
            manifest=root/"manifest.jsonl"
            manifest.write_text(json.dumps(package)+"\\n",encoding="utf-8")
            with self.assertRaises(Exception):
                recover([artifact],manifest,"p",root/"out",False)


if __name__=="__main__":
    unittest.main()
