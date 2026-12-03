"""Resume local dual-model inference against a fixed Pixiv catalog."""

import argparse
import contextlib
import fcntl
import hashlib
import json
import re
import sqlite3
import time
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from io import BytesIO
from itertools import islice
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from models import MODELS, Tagger, preprocess, sha256

DEFAULT_MODELS = ("camie_v2", "pixai_v1")
ADAPTER_SHA256 = sha256(Path(__file__).with_name("models.py"))
DCT = np.cos(np.pi / 32 * np.arange(8)[:, None] * (np.arange(32) + .5))
SHARD_BYTES = 16 * 1024 * 1024


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path):
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def readonly(path):
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


@contextlib.contextmanager
def locked(state):
    state.mkdir(parents=True, exist_ok=True)
    with (state / "run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("A scan or export already owns this state directory")
        yield


def prepare(args, db):
    if not args.input.is_dir():
        raise SystemExit("Image directory is unavailable")
    key = sha256(args.catalog)
    db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS run (config TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS image (
            ordinal INTEGER PRIMARY KEY, work_id INTEGER NOT NULL, page INTEGER NOT NULL,
            author_id INTEGER, filename TEXT NOT NULL, relpath TEXT NOT NULL,
            age_rating TEXT, meta TEXT, UNIQUE(work_id,page)
        );
        CREATE TABLE IF NOT EXISTS model (id TEXT PRIMARY KEY, config TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS result (
            model TEXT NOT NULL, ordinal INTEGER NOT NULL, status TEXT NOT NULL,
            payload TEXT NOT NULL, attempts INTEGER NOT NULL,
            PRIMARY KEY(model,ordinal)
        ) WITHOUT ROWID;
    """)
    saved = db.execute("SELECT config FROM run").fetchone()
    config = {"id": args.run_id, "catalog_sha256": key, "models": args.models,
              "created_at": utc_now(), "sample": args.sample}
    if saved:
        old = json.loads(saved[0])
        if any(old[k] != config[k] for k in config if k != "created_at"):
            raise SystemExit("Existing run uses a different catalog, run ID, sample, or set of models")
        return
    with contextlib.closing(readonly(args.catalog)) as catalog:
        rows = catalog.execute("""
            SELECT p.work_id,p.page,w.author_id,p.filename,p.archive_path,w.age_rating
            FROM pages p LEFT JOIN works w USING (work_id)
            ORDER BY p.archive_path,p.work_id,p.page
        """).fetchall()
    if args.sample:
        rng = np.random.default_rng(21)
        rare = [i for i, row in enumerate(rows) if row[5] in ("R-18", "R-18G")]
        chosen = set()
        for rating in ("R-18", "R-18G"):
            group = [i for i in rare if rows[i][5] == rating]
            take = min(len(group), max(1, args.sample // 10), args.sample - len(chosen))
            chosen.update(int(i) for i in rng.choice(group, take, replace=False))
        other = [i for i in range(len(rows)) if i not in chosen]
        chosen.update(int(i) for i in rng.choice(other, min(len(other), args.sample - len(chosen)), replace=False))
        rows = [rows[i] for i in sorted(chosen)]
    if not rows:
        raise SystemExit("Catalog contains no image pages")
    with db:
        db.executemany("INSERT INTO image VALUES (?,?,?,?,?,?,?,NULL)",
                       ((i, *row) for i, row in enumerate(rows)))
        db.execute("INSERT INTO run VALUES (?)", (json.dumps(config),))


def image_metadata(raw, frame):
    preview = frame.convert("RGB").resize((64, 64), Image.Resampling.BOX)
    colors = np.asarray(preview, dtype=np.int16)
    gray = np.asarray(preview.convert("L").resize((32, 32), Image.Resampling.LANCZOS))
    coeffs = (DCT @ gray @ DCT.T).ravel()
    mask = coeffs > np.median(coeffs[1:])
    phash = np.packbits(mask).tobytes().hex()
    return {
        "width": frame.width, "height": frame.height, "format": frame.format.lower(),
        "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
        "decode_status": "ok", "is_monochrome": bool(np.quantile(np.ptp(colors, axis=2), .99) <= 3),
        "perceptual_hash": phash,
    }


def load_input(root, row, tagger):
    if row["author_id"] is None:
        return None, None, "missing_author_metadata"
    relative = Path(row["relpath"])
    if relative.is_absolute() or ".." in relative.parts:
        return None, None, "invalid_relative_path"
    try:
        raw = (root / relative).read_bytes()
    except FileNotFoundError:
        return None, {"decode_status": "missing"}, "missing_image"
    except OSError:
        return None, {"decode_status": "error"}, "read_error"
    try:
        with Image.open(BytesIO(raw)) as frame:
            frame.load()
            meta = image_metadata(raw, frame)
            if row["meta"]:
                previous = json.loads(row["meta"]).get("sha256")
                if previous and previous != meta["sha256"]:
                    return None, None, "source_sha256_changed"
            return preprocess(frame, tagger.name, tagger.size), meta, None
    except (OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        return None, {"decode_status": "error", "size_bytes": len(raw),
                      "sha256": hashlib.sha256(raw).hexdigest()}, "image_decode_or_preprocess_error"


def vectors_for(db, args, name, tagger):
    count = db.execute("SELECT count(*) FROM image").fetchone()[0]
    config = {
        **tagger.manifest, "adapter_sha256": ADAPTER_SHA256, "torch_version": torch.__version__,
        "vector_dtype": "<f2", "vector_shape": [count, len(tagger.labels)],
    }
    old = db.execute("SELECT config FROM model WHERE id=?", (name,)).fetchone()
    path = args.state / f"{name}.npy"
    if old:
        if json.loads(old[0]) != config:
            raise SystemExit(f"{name} cannot resume with changed runtime, model files, or adapter")
        vectors = np.load(path, mmap_mode="r+", allow_pickle=False)
        if list(vectors.shape) != config["vector_shape"] or vectors.dtype != np.dtype("<f2"):
            raise SystemExit(f"Incorrect vector layout for {name}")
        return vectors
    vectors = np.lib.format.open_memmap(path, mode="w+", dtype="<f2", shape=tuple(config["vector_shape"]))
    vectors.flush()
    label_path = args.state / f"{name}-labels.json"
    label_path.write_text(json.dumps(list(zip(tagger.labels, tagger.categories)), ensure_ascii=False) + "\n")
    with db:
        db.execute("INSERT INTO model VALUES (?,?)", (name, json.dumps(config)))
    return vectors


def run_model(db, args, name):
    query = """SELECT i.* FROM image i LEFT JOIN result r
            ON r.ordinal=i.ordinal AND r.model=? WHERE r.ordinal IS NULL"""
    if args.retry_errors:
        query += " OR r.status='error'"
    rows = db.execute(query + " ORDER BY i.ordinal", (name,)).fetchall()
    if not rows:
        print(f"{name} complete", flush=True)
        return
    print(f"{name} loading model for {len(rows)} images", flush=True)
    tagger = Tagger(name, args.models_dir / name, args.device, args.precision)
    vectors = vectors_for(db, args, name, tagger)
    batch_size = args.batch or (16 if name == "camie_v2" else 3)
    started = time.monotonic()
    processed = 0
    counters = Counter()
    next_log = 0
    pending = deque()
    queued = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        while processed < len(rows):
            if not args.input.is_dir():
                raise RuntimeError("Image directory went offline. Retry after remounting it.")
            batch = rows[processed:processed + batch_size]
            # Keep the CPU preparing the next batch while the GPU runs this one.
            # Unconsumed results stay in order if a GPU retry reduces the batch size.
            lookahead = min(len(rows), processed + 2 * batch_size)
            while queued < lookahead:
                pending.append(pool.submit(load_input, args.input, rows[queued], tagger))
                queued += 1
            prepared = [future.result() for future in islice(pending, len(batch))]
            inputs = [item[0] for item in prepared if item[0] is not None]
            try:
                predictions = iter(tagger.predict(inputs)) if inputs else iter(())
            except torch.OutOfMemoryError:
                if batch_size == 1:
                    raise
                batch_size = 2 if batch_size == 3 else max(1, batch_size // 2)
                print(f"{name} OOM, retrying at batch={batch_size}", flush=True)
                torch.cuda.empty_cache()
                continue
            records = []
            for row, (_, meta, error) in zip(batch, prepared, strict=True):
                if not error:
                    probs = next(predictions)
                    if np.isfinite(probs).all():
                        vectors[row["ordinal"]] = probs
                        payload = tagger.candidates(probs)
                    else:
                        error = "non_finite_predictions"
                if error:
                    payload = {"status": "error", "error_code": error}
                records.append((row["ordinal"], meta, payload))
            # Materialize the vector writes before marking the corresponding rows complete.
            vectors.flush()
            with db:
                for ordinal, meta, payload in records:
                    if meta:
                        db.execute("""UPDATE image SET meta=? WHERE ordinal=?
                            AND (meta IS NULL OR ?='ok' OR json_extract(meta,'$.decode_status')<>'ok')""",
                                   (json.dumps(meta), ordinal, meta["decode_status"]))
                    db.execute("""INSERT INTO result VALUES (?,?,?,?,1)
                        ON CONFLICT(model,ordinal) DO UPDATE SET
                            status=excluded.status,payload=excluded.payload,attempts=attempts+1""",
                               (name, ordinal, payload["status"], json.dumps(payload, ensure_ascii=False,
                                                                             separators=(",", ":"))))
                    counters[payload["status"]] += 1
            for _ in batch:
                pending.popleft()
            processed += len(batch)
            elapsed = time.monotonic() - started
            if processed >= next_log or processed == len(rows):
                print(f"{name} {processed}/{len(rows)} ok={counters['ok']} errors={counters['error']} "
                      f"{processed / elapsed:.2f} images/s batch={batch_size}", flush=True)
                next_log = processed + 100
    if args.device.startswith("cuda"):
        print(f"{name} peak allocated {torch.cuda.max_memory_allocated() / 2**30:.2f} GiB", flush=True)


def status(db):
    count = db.execute("SELECT count(*) FROM image").fetchone()[0]
    config = json.loads(db.execute("SELECT config FROM run").fetchone()[0])
    models = {}
    for name in config["models"]:
        counts = dict(db.execute("SELECT status,count(*) FROM result WHERE model=? GROUP BY status",
                                 (name,)).fetchall())
        models[name] = {"ok": counts.get("ok", 0), "error": counts.get("error", 0),
                        "pending": count - sum(counts.values())}
    ratings = dict(db.execute("SELECT coalesce(age_rating,''),count(*) FROM image GROUP BY 1").fetchall())
    return {**config, "image_count": count, "rating_counts": ratings, "progress": models}


def export(args, db):
    summary = status(db)
    output = args.output
    if output.name != summary["id"]:
        raise SystemExit("Output directory name must equal the run ID")
    if any(count["pending"] for count in summary["progress"].values()):
        raise SystemExit("Complete both model passes before exporting")
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = output.with_name(f".{output.name}.staging")
    staging.mkdir(exist_ok=True)
    for path in staging.glob("shard-*.jsonl"):
        path.unlink()
    shards, lines, buf = [], 0, bytearray()

    def save_shard():
        nonlocal lines
        filename = f"shard-{len(shards) + 1:04}.jsonl"
        (staging / filename).write_bytes(buf)
        shards.append({"path": filename, "rows": lines, "bytes": len(buf),
                       "sha256": hashlib.sha256(buf).hexdigest()})
        lines = 0
        buf.clear()

    names = summary["models"]
    # Merge two ordered SQLite cursors to keep export memory bounded.
    cursors = [iter(db.execute("SELECT ordinal,payload,attempts FROM result WHERE model=? ORDER BY ordinal",
                               (name,))) for name in names]
    for row in db.execute("SELECT * FROM image ORDER BY ordinal"):
        predictions = {}
        for name, cursor in zip(names, cursors, strict=True):
            ordinal, payload, attempts = next(cursor)
            if ordinal != row["ordinal"]:
                raise RuntimeError(f"Inconsistent {name} row ordinal")
            pred = json.loads(payload)
            if pred["status"] == "error":
                pred["attempts"] = attempts
            predictions[name] = pred
        relative = Path(row["relpath"])
        record = {"schema_version": "1.0", "run_id": summary["id"],
                  "work_id": row["work_id"], "page": row["page"], "author_id": row["author_id"],
                  "filename": row["filename"],
                  "source_relpath": None if relative.is_absolute() or ".." in relative.parts else row["relpath"],
                  "source_age_rating": row["age_rating"],
                  "image_meta": json.loads(row["meta"]) if row["meta"] else {"decode_status": "unknown"},
                  "predictions": predictions}
        line = (json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()
        if len(buf) + len(line) > SHARD_BYTES and buf:
            save_shard()
        buf.extend(line)
        lines += 1
    if buf:
        save_shard()
    for cursor in cursors:
        if next(cursor, None) is not None:
            raise RuntimeError("Extra prediction rows")
    if sum(s["rows"] for s in shards) != summary["image_count"]:
        raise RuntimeError("Export image count mismatch")
    summary["models"] = {name: json.loads(config) for name, config in db.execute("SELECT * FROM model")}
    summary.update(schema_version="1.0", run_id=summary.pop("id"), exported_at=utc_now(), shards=shards)
    (staging / "run-manifest.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    if output.exists():
        existing = json.loads((output / "run-manifest.json").read_text())
        if existing["shards"] != shards or any(sha256(output / shard["path"]) != shard["sha256"]
                                              for shard in shards):
            raise SystemExit("Output exists with different content; move it before rebuilding")
        for shard in shards:
            (staging / shard["path"]).unlink()
        (staging / "run-manifest.json").unlink()
        staging.rmdir()
    else:
        staging.rename(output)
    print(f"{summary['image_count']} records, {len(shards)} shards", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    cmd.add_parser("doctor")
    scan = cmd.add_parser("scan")
    scan.add_argument("--state", type=Path, required=True)
    scan.add_argument("--input", type=Path, required=True)
    scan.add_argument("--catalog", type=Path, required=True)
    scan.add_argument("--models-dir", type=Path, required=True)
    scan.add_argument("--run-id", required=True)
    scan.add_argument("--models", nargs="+", choices=MODELS, default=list(DEFAULT_MODELS))
    scan.add_argument("--sample", type=int, default=0)
    scan.add_argument("--batch", type=int)
    scan.add_argument("--workers", type=int, default=4)
    scan.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    scan.add_argument("--precision", choices=("fp16", "fp32"), default="fp16")
    scan.add_argument("--retry-errors", action="store_true")
    cmd.add_parser("status").add_argument("--state", type=Path, required=True)
    out = cmd.add_parser("export")
    out.add_argument("--state", type=Path, required=True)
    out.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if args.action == "doctor":
        print(json.dumps({"torch": torch.__version__, "hip": torch.version.hip,
                          "gpu": torch.cuda.get_device_name() if torch.cuda.is_available() else None}, indent=2))
        return
    path = args.state / "progress.sqlite"
    if args.action == "status":
        with contextlib.closing(readonly(path)) as db:
            print(json.dumps(status(db), indent=2, ensure_ascii=False))
        return
    with locked(args.state):
        if args.action == "export":
            with contextlib.closing(readonly(path)) as db:
                export(args, db)
            return
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,99}", args.run_id):
            parser.error("Use a lowercase alphanumeric run ID with optional hyphens")
        if args.sample < 0 or args.workers < 1 or (args.batch is not None and args.batch < 1):
            parser.error("Sample must be nonnegative and workers/batch must be positive")
        if len(set(args.models)) != len(args.models):
            parser.error("Each model can be selected only once")
        if args.device == "cuda" and not torch.cuda.is_available():
            parser.error("GPU unavailable")
        if args.device == "cpu" and args.precision == "fp16":
            parser.error("Use --precision fp32 for CPU")
        torch.set_num_threads(1)
        with contextlib.closing(connect(path)) as db:
            prepare(args, db)
            for name in args.models:
                if args.device == "cuda":
                    torch.cuda.reset_peak_memory_stats()
                run_model(db, args, name)
                if args.device == "cuda":
                    torch.cuda.empty_cache()
            print(json.dumps(status(db), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
