#!/usr/bin/env python3
"""Read a verification plan and downloaded GitHub Artifacts or original server
cache ZIPs, verify bytes/volume identity/CRC and decode every image.
Outputs small evidence JSON only; never transfers images to the server.
Usage: python verify_v2_artifact.py --plan plan.json --artifacts ./downloads --out evidence.json
Save Artifacts as <artifact_id>.zip and cache archives as <archive_sha256>.zip in downloads.
"""
import argparse, hashlib, io, json, re, shutil, stat, tempfile, zipfile
from pathlib import Path, PurePosixPath
from PIL import Image

def need(v,msg):
    if not v:raise ValueError(msg)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def hash_stream(src,dst=None):
    h=hashlib.sha256();n=0
    while True:
        b=src.read(1024*1024)
        if not b:break
        h.update(b);n+=len(b)
        if dst is not None:dst.write(b)
    return h.hexdigest(),n
def safe(name):
    s=name.replace("\\","/")
    need(not s.startswith("/") and not re.match(r"^[A-Za-z]:",s),"unsafe ZIP path")
    t=s.rstrip("/").split("/")
    need(all(x not in ("",".","..") for x in t),"unsafe ZIP component")
    return "/".join(t)
def checkzip(z):
    members={}
    for i in z.infolist():
        path=safe(i.filename)
        if i.is_dir():continue
        need(path not in members and not stat.S_ISLNK(i.external_attr>>16),"duplicate or symlink ZIP member")
        members[path]=i
    need(z.testzip() is None,"ZIP CRC failed")
    return members
def read_json(z,name):
    return json.loads(z.read(name))
def verify_entry(entry,downloads,root,images_out=None,scope=None):
    p=entry["package"];pid=p["package_id"];mode=entry["mode"];prefix="packages/"+pid
    if mode == "server_cache":
        digest = p["archive_sha256"]
        need(re.fullmatch(r"[a-f0-9]{64}", digest), "invalid cache archive digest")
        return verify_archive(entry, downloads / (digest + ".zip"), images_out, scope)
    need(entry["artifact_set_complete"],"incomplete artifact set")
    arts=entry["artifacts"]
    paths=[]
    for a in arts:
        f=downloads/(str(a["id"])+".zip")
        need(f.is_file() and f.stat().st_size==a["size_bytes"] and sha(f)==a["sha256"],"outer Artifact SHA or size mismatch: "+str(a["id"]))
        paths.append(f)
    archive=root/"archive.zip"
    if mode=="package_artifact":
        need(len(paths)==1,"ordinary Artifact count mismatch")
        with zipfile.ZipFile(paths[0]) as z:
            checkzip(z)
            r=read_json(z,prefix+"/package.json")
            need(r["package_id"]==pid and r["status"]=="verified" and r["archive_sha256"]==p["archive_sha256"] and r["verified_volumes"]==p["volumes"],"package report mismatch")
            with z.open(prefix+"/archive/"+p["archive_name"]) as f,archive.open("xb") as out:
                digest,n=hash_stream(f,out)
            need(digest==p["archive_sha256"] and n==p["archive_size"],"archive SHA/size mismatch")
    elif mode=="volume_artifacts":
        volumes=sorted(p["volumes"],key=lambda v:v["number"])
        got={}
        for f in paths:
            with zipfile.ZipFile(f) as z:
                checkzip(z);r=read_json(z,prefix+"/volume.json")
                need(r["package_id"]==pid and r["archive_name"]==p["archive_name"] and r["archive_size"]==p["archive_size"] and r["archive_sha256"]==p["archive_sha256"],"volume report archive mismatch")
                v=r["volume"];num=v["number"]
                need(1<=num<=len(volumes) and num not in got,"invalid duplicate volume")
                ref=volumes[num-1]
                need(all(v[k]==ref[k] for k in ("number","file","size","sha256")),"volume report mismatch")
                part=root/("volume-"+str(num))
                with z.open(prefix+"/volumes/"+ref["file"]) as src,part.open("xb") as dst:
                    digest,n=hash_stream(src,dst)
                need(n==ref["size"] and digest==ref["sha256"],"volume bytes mismatch")
                got[num]=part
        need(set(got)==set(range(1,len(volumes)+1)),"missing original volumes")
        with archive.open("xb") as dst:
            for num in sorted(got):
                with got[num].open("rb") as src:shutil.copyfileobj(src,dst)
                got[num].unlink()
    else:raise ValueError("unknown delivery mode")
    return verify_archive(entry, archive, images_out, scope)


def verify_archive(entry, archive, images_out=None, scope=None):
    """Verify the original archive and every page, regardless of transfer mode."""
    p = entry["package"]
    mode = entry["mode"]
    if mode == "server_cache":
        need(entry["run_id"] is None and entry["artifacts"] == [], "unexpected cache transport metadata")
    volumes = sorted(p["volumes"], key=lambda v: v["number"])
    need(volumes and [v["number"] for v in volumes] == list(range(1, len(volumes) + 1))
         and all(type(v["size"]) is int and v["size"] > 0 for v in volumes)
         and sum(v["size"] for v in volumes) == p["archive_size"], "Manifest volume sequence mismatch")
    need(archive.stat().st_size==p["archive_size"] and sha(archive)==p["archive_sha256"],"reconstructed archive hash mismatch")
    # Independently verify each original volume slice even for ordinary archives.
    with archive.open("rb") as f:
        for v in volumes:
            left=v["size"];h=hashlib.sha256()
            while left:
                b=f.read(min(left,1024*1024));need(b,"short volume");left-=len(b);h.update(b)
            need(h.hexdigest()==v["sha256"],"original volume slice digest mismatch")
        need(not f.read(1),"trailing archive bytes")
    expected={(e["work_id"],e["page"]):e for e in entry["expected_pages"]}
    manifest_pages={(w["work_id"],pg["page"]):pg for w in p["works"] for pg in w["pages"]}
    need(len(expected)==len(entry["expected_pages"]) and set(expected)==set(manifest_pages),"Manifest page set mismatch")
    pages=[]
    with zipfile.ZipFile(archive) as z:
        members=checkzip(z)
        image_names={n for n in members if PurePosixPath(n).suffix.lower() in (".jpg",".jpeg",".png",".webp",".gif",".bmp",".tif",".tiff",".avif")}
        need(len(image_names)==len(expected),"archive image count mismatch")
        seen=set()
        for k,e in sorted(expected.items()):
            pg=manifest_pages[k];name=safe(pg["path"])
            if name not in members:
                matches=[n for n in image_names if PurePosixPath(n).name==pg["filename"]]
                need(len(matches)==1,"missing/ambiguous image path");name=matches[0]
            need(name in image_names and name not in seen,"duplicate image identity");seen.add(name)
            need(members[name].file_size==e["bytes"],"image member size mismatch")
            data=z.read(members[name])
            need(len(data)==e["bytes"] and hashlib.sha256(data).hexdigest()==e["sha256"],"raw image digest mismatch")
            with Image.open(io.BytesIO(data)) as im:im.verify()
            with Image.open(io.BytesIO(data)) as im:
                im.load();width,height=im.size
                need((width,height)==(e["width"],e["height"]),"image dimension mismatch")
            if images_out is not None and (scope is None or k in scope):
                output=images_out/f"{k[0]}_p{k[1]}{PurePosixPath(name).suffix.lower()}"
                need(not output.exists() or hashlib.sha256(output.read_bytes()).hexdigest()==e["sha256"],"existing image conflict")
                if not output.exists():output.write_bytes(data)
            pages.append({**e,"decode_ok":True})
        need(seen==image_names,"unexpected image member")
    result = {"package_id":p["package_id"],"mode":mode,"run_id":entry["run_id"],"archive_sha256":p["archive_sha256"],"archive_bytes":p["archive_size"],
              "outer_crc": None if mode == "server_cache" else True, "archive_crc":True,
              "verified_volumes":p["volumes"],"artifacts":entry["artifacts"],"pages":pages}
    if mode == "server_cache" and "cache_challenge" in entry:
        challenge = entry["cache_challenge"]
        need(re.fullmatch("[a-f0-9]{64}", challenge), "invalid worker cache challenge")
        digest = hashlib.sha256(bytes.fromhex(challenge))
        with archive.open("rb") as src:
            for block in iter(lambda: src.read(1024 * 1024), b""):
                digest.update(block)
        result["cache_proof"] = digest.hexdigest()
    return result
def verify(plan,downloads,images_out=None):
    out=[]
    if images_out is not None:images_out.mkdir(parents=True,exist_ok=True)
    scope={ (v["work_id"],v["page"]) for v in plan["scope"]["pages"] } if "scope" in plan else None
    for entry in plan["packages"]:
        with tempfile.TemporaryDirectory(prefix="v2-package-verify-") as d:
            out.append(verify_entry(entry,downloads,Path(d),images_out,scope))
    evidence = {"round_id":plan["round_id"],"author_id":plan["author_id"],"manifest_sha256":plan["manifest_sha256"],"packages":out}
    if "resource_recovery" in plan:
        evidence["resource_recovery"] = plan["resource_recovery"]
    return evidence
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan",type=Path,required=True);p.add_argument("--artifacts",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--images-out",type=Path,help="Save verified task-scope originals in the client workspace")
    a=p.parse_args();plan=json.loads(a.plan.read_text());e=verify(plan,a.artifacts,a.images_out)
    a.out.write_text(json.dumps(e,ensure_ascii=False,separators=(",",":"))+"\n")
    print(json.dumps({"author_id":e["author_id"],"packages":len(e["packages"]),"pages":sum(len(p["pages"]) for p in e["packages"]),"evidence_file":str(a.out)},ensure_ascii=False))
if __name__=="__main__":main()
