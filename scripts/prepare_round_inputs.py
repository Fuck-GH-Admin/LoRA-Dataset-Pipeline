#!/usr/bin/env python3
"""Prepare fixed round inputs; verify exact manifest scope, metadata and existing raw predictions."""
import argparse,hashlib,json,re
from pathlib import Path
from collections import Counter
def digest(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def j(p): return json.loads(p.read_text(encoding="utf-8"))
def dump(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def rated(x):
    return str(x or "").upper().replace("-","").replace("_","").replace(" ","") in {"R18","R18G"}
def validate_visual_scope(rows, scope, tid):
    """Return declared pages and required packages; allow sharing a package, not splitting a work."""
    authors = set(map(str, scope["author_ids"]))
    assert len(authors) == 1, tid + " must have exactly one author"
    assert set(scope["asset_types"]) == {"image_zip"}, tid + " is not a static visual task"
    declared_list = [(int(p["work_id"]), int(p["page"])) for p in scope["pages"]]
    declared = set(declared_list)
    assert declared and len(declared_list) == len(declared), tid + " empty or duplicate declared pages"
    work_ids = set(map(int, scope["work_ids"]))
    assert {w for w, _ in declared} == work_ids, tid + " work scope mismatch"
    author_pages = set()
    required_packages = set()
    for r in rows:
        if r["asset_type"] != "image_zip" or str(r["author_id"]) not in authors:
            continue
        pkg_pages = {(int(w["work_id"]), int(p["page"])) for w in r.get("works", []) for p in w["pages"]}
        author_pages.update(pkg_pages)
        if pkg_pages & declared:
            required_packages.add(r["package_id"])
    expected = {key for key in author_pages if key[0] in work_ids}
    assert declared == expected, tid + " incomplete work or wrong author"
    assert required_packages == set(scope["package_ids"]), tid + " Package coverage mismatch"
    if scope["complete_author"]:
        assert author_pages == declared, tid + " incomplete static author"
    return declared, required_packages

def main(plan_path,out):
    root=Path.cwd()
    plan=j(plan_path)
    manifest_path=root/"metadata/package-manifest.jsonl"
    manifest_hash=digest(manifest_path)
    assert manifest_hash==plan["manifest_sha256"],"Manifest digest mismatch"
    rows=[json.loads(line) for line in manifest_path.open(encoding="utf-8") if line.strip()]
    packages={r["package_id"]:r for r in rows}
    claims=[j(root/"tasks/claims"/(t["task_id"]+".json")) for t in plan["tasks"]]
    assert len({t["task_id"] for t in claims})==len(claims)
    all_keys=set(); wanted={}
    for t in claims:
        assert t["inputs"]["manifest_sha256"]==manifest_hash
        assert not (all_keys & set(t["conflict_keys"])),"Conflicting scopes"
        all_keys.update(t["conflict_keys"])
        for p in t["scope"]["pages"]:
            k=(int(p["work_id"]),int(p["page"]))
            assert k not in wanted,"Duplicate page assignment"
            wanted[k]=t["task_id"]
    run=root/"tags/raw/pixiv-dual-20261203"
    raw_manifest=j(run/"run-manifest.json")
    found={}
    for shard in raw_manifest["shards"]:
        path=run/shard["path"]
        assert digest(path)==shard["sha256"],"Raw shard SHA mismatch"
        with path.open(encoding="utf-8") as f:
            for line in f:
                r=json.loads(line)
                k=(int(r["work_id"]),int(r["page"]))
                if k in wanted:
                    assert k not in found,"Duplicate raw page"
                    found[k]=r
    report={"round":plan["round"],"manifest_sha256":manifest_hash,"raw_shards_verified":len(raw_manifest["shards"]),"tasks":[]}
    for t in claims:
        tid=t["task_id"]
        d=out/"tasks"/tid
        d.mkdir(parents=True,exist_ok=True)
        pages, required_packages=validate_visual_scope(rows,t["scope"],tid)
        selected=[packages[p] for p in t["scope"]["package_ids"]]
        actual_works={wid for wid,_ in pages}
        assert set(t["conflict_keys"])=={f"image:{wid}:{page}" for wid,page in pages},tid+" page conflict keys mismatch"
        raw_records=[found[k] for k in sorted(pages) if k in found]
        flagged=set()
        for r in raw_records:
            if rated(r.get("source_age_rating")):flagged.add(r["work_id"])
        meta={}
        for p in selected:
            directory=root/"metadata/pixiv_downloads"/p["author_dir"]
            work_ids=[w["work_id"] for w in p.get("works",[])] if p["asset_type"]=="image_zip" else [p["work_id"]]
            for wid in work_ids:
                files=[x for x in directory.glob(str(wid)+"*.json") if re.fullmatch(str(wid)+r"(?:_p)?\.json",x.name)]
                assert len(files)==1,f"{tid}: metadata for work {wid} missing or ambiguous"
                val=j(files[0])
                if any(rated(v) for v in val.get("Tags",[])):flagged.add(wid)
                if int(wid) in actual_works and int(wid) not in meta:meta[int(wid)]=val
        missing=sorted(pages-set(found))
        counts={model:dict(Counter(r["predictions"].get(model,{}).get("status","missing") for r in raw_records)) for model in ("pixai_v1","camie_v2")}
        summary={"task_id":tid,"packages":len(selected),"works":len(actual_works),"static_pages":len(pages),"archive_bytes":sum(r["archive_size"] for r in selected),"volumes":sum(len(r["volumes"]) for r in selected),"metadata_works":len(meta),"raw_rows":len(raw_records),"raw_model_status":counts,"missing_raw_keys":missing,"excluded_rating_work_ids":sorted(flagged),"status":"blocked" if flagged or missing else "pass"}
        report["tasks"].append(summary)
        print(json.dumps(summary,ensure_ascii=False))
        dump(d/"preflight.json",summary)
        if summary["status"]=="pass":
            (d/"package-manifest.jsonl").write_text("".join(json.dumps(p,ensure_ascii=False)+"\n" for p in selected),encoding="utf-8")
            (d/"raw.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in raw_records),encoding="utf-8")
            for wid,val in meta.items(): dump(d/"metadata"/(str(wid)+".json"),val)
    report["status"]="pass" if all(t["status"]=="pass" for t in report["tasks"]) else "blocked"
    dump(out/"preflight-report.json",report)
    print("ROUND_PREFLIGHT "+json.dumps(report,ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--plan",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    x=p.parse_args()
    main(x.plan,x.out)
