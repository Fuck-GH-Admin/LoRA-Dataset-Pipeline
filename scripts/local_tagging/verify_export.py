"""Check Pixiv JSONL shard checksums, image keys, counts and prediction values."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sqlite3

SHA = re.compile(r"[a-f0-9]{64}")
RUN_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,99}")


def check_scores(scores):
    if not isinstance(scores, dict) or any(not key or type(score) not in (float, int) or not 0 <= score <= 1
                                          for key, score in scores.items()):
        raise ValueError("Invalid native model scores")


def verify(root, catalog=None):
    run = json.loads((root / "run-manifest.json").read_text())
    models = run["models"]
    shards = run["shards"]
    expected = {s["path"] for s in shards}
    if (run["schema_version"] != "1.0" or not RUN_ID.fullmatch(run["run_id"]) or
            run["run_id"] != root.name or not models or not shards or len(expected) != len(shards) or
            expected != {p.name for p in root.glob("*.jsonl")}):
        raise ValueError("Invalid export manifest")
    seen = set()
    progress = {name: Counter() for name in models}
    for shard in shards:
        if not re.fullmatch(r"shard-[0-9]{4,}\.jsonl", shard["path"]):
            raise ValueError("Invalid shard name")
        path = root / shard["path"]
        sha = hashlib.sha256()
        lines = 0
        with path.open("rb") as stream:
            for line in stream:
                sha.update(line)
                row = json.loads(line)
                key = (row["work_id"], row["page"])
                if (row["schema_version"] != "1.0" or row["run_id"] != run["run_id"] or
                        key in seen or type(key[0]) is not int or key[0] < 1 or
                        type(key[1]) is not int or key[1] < 0 or
                        not isinstance(row["filename"], str) or Path(row["filename"]).name != row["filename"] or
                        (row["author_id"] is not None and type(row["author_id"]) is not int)):
                    raise ValueError(f"Malformed or duplicate image record in {path.name}")
                relpath = row["source_relpath"]
                if relpath is not None and (Path(relpath).is_absolute() or ".." in Path(relpath).parts):
                    raise ValueError("Export contains an unsafe source path")
                seen.add(key)
                lines += 1
                preds = row["predictions"]
                if preds.keys() != models.keys():
                    raise ValueError("Prediction models differ from manifest")
                meta = row["image_meta"]
                image_hash = meta.get("sha256")
                if image_hash is not None and not SHA.fullmatch(image_hash):
                    raise ValueError("Invalid image SHA-256")
                for name, pred in preds.items():
                    status = pred["status"]
                    progress[name][status] += 1
                    if status == "error":
                        if not pred.get("error_code") or type(pred.get("attempts")) is not int:
                            raise ValueError("Missing error details")
                        continue
                    if status != "ok" or not image_hash:
                        raise ValueError("Invalid prediction status or missing input hash")
                    categories = models[name]["thresholds"].keys()
                    if set(pred) - {"status", "extra_candidates"} != categories:
                        raise ValueError("Unexpected native category set")
                    for category in categories:
                        check_scores(pred[category])
                    if len(pred["rating"]) != 4:
                        raise ValueError("Missing native rating scores")
                    for group, scores in pred["extra_candidates"].items():
                        if group == "rating" or group not in categories:
                            raise ValueError("Unexpected extra candidate category")
                        check_scores(scores)
        if lines != shard["rows"] or path.stat().st_size != shard["bytes"] or sha.hexdigest() != shard["sha256"]:
            raise ValueError(f"Shard validation failed for {path.name}")
    if len(seen) != run["image_count"] or any(
        progress[name] != Counter(run["progress"][name]) for name in models
    ):
        raise ValueError("Manifest counts differ from verified shards")
    if catalog:
        with catalog.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != run["catalog_sha256"]:
                raise ValueError("Catalog SHA-256 mismatch")
        with sqlite3.connect(catalog.resolve().as_uri() + "?mode=ro", uri=True) as db:
            all_keys = set(db.execute("SELECT work_id,page FROM pages"))
        if not seen.issubset(all_keys) or (run["sample"] == 0 and seen != all_keys):
            raise ValueError("Image keys differ from catalog")
    return run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--catalog", type=Path)
    args = parser.parse_args()
    run = verify(args.directory, args.catalog)
    print(f"Verified {run['image_count']} image records and {len(run['shards'])} shards")


if __name__ == "__main__":
    main()
