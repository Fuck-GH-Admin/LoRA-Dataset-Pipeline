#!/usr/bin/env python3
"""Build a deterministic author scan index from the package Manifest."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path


def build(manifest_path):
    manifest_bytes = manifest_path.read_bytes()
    manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest()
    authors = {}
    package_count = 0
    for line_number, line in enumerate(manifest_bytes.decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        package_count += 1
        author_id = str(row["author_id"])
        author = authors.setdefault(author_id, {
            "author_id": row["author_id"],
            "author_name": row["author_name"],
            "package_ids": [],
            "ugoira_package_ids": [],
            "works": {},
        })
        if row.get("asset_type", "image_zip") == "ugoira_archive":
            author["ugoira_package_ids"].append(row["package_id"])
            continue
        author["package_ids"].append(row["package_id"])
        for work in row.get("works", []):
            work_id = str(work["work_id"])
            item = author["works"].setdefault(work_id, {
                "work_id": work["work_id"],
                "page_numbers": set(),
                "package_ids": set(),
            })
            item["package_ids"].add(row["package_id"])
            for page in work.get("pages", []):
                item["page_numbers"].add(int(page["page"]))
    output = []
    for author in sorted(authors.values(), key=lambda x: int(x["author_id"])):
        works = []
        for work in sorted(author["works"].values(), key=lambda x: int(x["work_id"])):
            works.append({
                "work_id": work["work_id"],
                "page_numbers": sorted(work["page_numbers"]),
                "package_ids": sorted(work["package_ids"]),
            })
        output.append({
            "author_id": author["author_id"],
            "author_name": author["author_name"],
            "static_page_count": sum(len(w["page_numbers"]) for w in works),
            "static_work_count": len(works),
            "package_ids": sorted(set(author["package_ids"])),
            "ugoira_package_ids": sorted(set(author["ugoira_package_ids"])),
            "works": works,
        })
    metadata = {
        "schema_version": "1.0",
        "source_manifest_sha256": manifest_sha256,
        "package_count": package_count,
        "author_count": len(output),
        "static_work_count": sum(a["static_work_count"] for a in output),
        "static_page_count": sum(a["static_page_count"] for a in output),
        "description": "Deterministic author scan index derived from the package Manifest.",
    }
    return output, metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("metadata/package-manifest.jsonl"))
    parser.add_argument("--output", type=Path, default=Path("metadata/author-index.jsonl"))
    parser.add_argument("--metadata-output", type=Path, default=Path("metadata/author-index-manifest.json"))
    args = parser.parse_args()
    authors, metadata = build(args.manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        "".join(json.dumps(a, ensure_ascii=False, separators=(",", ":")) + "\n" for a in authors),
        encoding="utf-8",
    )
    args.metadata_output.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(metadata, ensure_ascii=False))


if __name__ == "__main__":
    main()
