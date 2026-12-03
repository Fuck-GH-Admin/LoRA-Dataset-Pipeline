#!/usr/bin/env python3
"""Recover one ordinary shared Package Artifact against a pinned Manifest."""
import argparse
import json
import shutil
import zipfile
from pathlib import Path
from quark_package_export import load_manifest, verify_file, verify_image_zip_archive, verify_and_extract_image_zip, ExportError

def recover(artifact, manifest, package_id, output, extract):
    p = load_manifest(manifest)[package_id]
    output.mkdir(parents=True, exist_ok=True)
    archive = output / p["archive_name"]
    if archive.exists():
        raise ExportError("Output archive already exists")
    prefix = "packages/" + package_id
    with zipfile.ZipFile(artifact) as z:
        if z.testzip():
            raise ExportError("Artifact CRC failed")
        names=z.namelist()
        if len(names)!=len(set(names)):
            raise ExportError("Duplicate Artifact members")
        report=json.loads(z.read(prefix+"/package.json"))
        if report["package_id"]!=package_id or report["status"]!="verified" or report["archive_sha256"]!=p["archive_sha256"]:
            raise ExportError("Package report mismatch")
        if report["verified_volumes"]!=p["volumes"]:
            raise ExportError("Verified volume list differs from Manifest")
        with z.open(prefix+"/archive/"+p["archive_name"]) as src, archive.open("xb") as dst:
            shutil.copyfileobj(src,dst,8*1024*1024)
    verify_file(archive,p["archive_size"],p["archive_sha256"],"recovered archive")
    if p["asset_type"]=="image_zip":
        counts=verify_image_zip_archive(archive,p)
        if counts["archive_image_member_count"]!=counts["expected_page_count"]:
            raise ExportError("Image count differs from manifest pages")
        if extract:
            verify_and_extract_image_zip(archive,p,output/"images")
    else:
        with zipfile.ZipFile(archive) as z:
            if z.testzip():
                raise ExportError("Ugoira CRC failed")
        counts={"expected_page_count":0}
    result={"package_id":package_id,"archive_sha256":p["archive_sha256"],"archive_size":p["archive_size"],"status":"verified",**counts}
    (output/"recovery.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("--artifact",required=True,type=Path)
    a.add_argument("--manifest",required=True,type=Path)
    a.add_argument("--package-id",required=True)
    a.add_argument("--output",required=True,type=Path)
    a.add_argument("--extract",action="store_true")
    x=a.parse_args()
    recover(x.artifact,x.manifest,x.package_id,x.output,x.extract)
