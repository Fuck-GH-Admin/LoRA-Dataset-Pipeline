"""Build a standalone Danbooru SQLite vocabulary from pinned metadata sources."""

import argparse
import contextlib
import csv
import hashlib
import json
import sqlite3
import tempfile
from pathlib import Path

SOURCE_CONFIG = Path(__file__).resolve().parents[2] / "vocab/sources.json"
RELATIONS = ("tag_aliases", "tag_implications")
SCHEMA_VERSION = 1
APP_ID = 0x44425631
SCHEMA = f"""
PRAGMA application_id={APP_ID};
PRAGMA user_version={SCHEMA_VERSION};
CREATE TABLE tags (
    name TEXT PRIMARY KEY, id INTEGER UNIQUE, category INTEGER NOT NULL,
    post_count INTEGER NOT NULL CHECK(post_count>=0),
    is_deprecated INTEGER CHECK(is_deprecated IN (0,1)),
    source TEXT NOT NULL
);
CREATE TABLE tag_aliases (
    id INTEGER, antecedent_name TEXT NOT NULL, consequent_name TEXT NOT NULL,
    status TEXT NOT NULL, source TEXT NOT NULL
);
CREATE TABLE tag_implications (
    id INTEGER NOT NULL UNIQUE, antecedent_name TEXT NOT NULL, consequent_name TEXT NOT NULL,
    status TEXT NOT NULL, source TEXT NOT NULL
);
CREATE TABLE wiki_pages (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL UNIQUE, body TEXT NOT NULL, updated_at TEXT
);
CREATE TABLE vocab_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
INDEXES = """
CREATE INDEX aliases_from ON tag_aliases(antecedent_name,status);
CREATE INDEX implications_from ON tag_implications(antecedent_name,status);
CREATE VIRTUAL TABLE tags_fts USING fts5(name, content='tags', content_rowid='rowid');
INSERT INTO tags_fts(tags_fts) VALUES ('rebuild');
CREATE VIRTUAL TABLE wiki_fts USING fts5(title,body,content='wiki_pages',content_rowid='id');
INSERT INTO wiki_fts(wiki_fts) VALUES ('rebuild');
"""


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def attach(db, path, name):
    db.execute(f"ATTACH DATABASE ? AS {name}", (path.resolve().as_uri() + "?mode=ro",))


def source_records(db, table):
    for payload, in db.execute("SELECT payload FROM api.source_rows WHERE table_name=? ORDER BY id", (table,)):
        yield json.loads(payload)


def api_tags(db, core_date, daily_date, restriction):
    if restriction and restriction[2:] > core_date:
        raise ValueError("Tag update leaves a gap after the community snapshot")
    # Preserve newer dated counts from the daily file when the corresponding API
    # row predates it. The API supplies the canonical ID and deprecated state.
    for row in source_records(db, "tags"):
        current = db.execute("SELECT post_count,source FROM tags WHERE name=?", (row["name"],)).fetchone()
        recent_daily = current and current[1] == "daily" and row["updated_at"][:10] < daily_date
        count, source = (current[0], "api+daily") if recent_daily else (row["post_count"], "api")
        db.execute("INSERT OR REPLACE INTO tags VALUES (?,?,?,?,?,?)",
                   (row["name"], row["id"], row["category"], count, int(row["is_deprecated"]), source))


def build(db, args, sources):
    attach(db, args.baseline, "baseline")
    db.executescript(SCHEMA)
    db.execute("""INSERT INTO tags
        SELECT name,id,category,post_count,is_deprecated,'baseline' FROM baseline.tags ORDER BY id""")
    api = {}
    if args.api:
        attach(db, args.api, "api")
        api = {row[0]: dict(zip(("cutoff", "cursor", "filter", "started_at", "finished_at"), row[1:]))
               for row in db.execute("SELECT * FROM api.capture")}
        if any(not meta["finished_at"] for meta in api.values()):
            raise ValueError("API snapshot still has unfinished captures")
    with args.daily.open(encoding="utf-8", newline="") as infile:
        for name, category, count, field in csv.reader(infile):
            db.execute("""INSERT INTO tags VALUES (?,NULL,?,?,NULL,'daily')
                ON CONFLICT(name) DO UPDATE SET category=excluded.category,
                    post_count=excluded.post_count,source='daily'""",
                       (name, int(category), int(count)))
            if "tag_aliases" not in api:
                db.executemany("INSERT INTO tag_aliases VALUES (NULL,?,?,'active','daily')",
                               ((alias, name) for alias in field.split(",") if alias and alias != name))
    if "tags" in api:
        api_tags(db, sources["baseline"]["captured_at"][:10], sources["daily"]["captured_at"],
                 api["tags"]["filter"])
    for table in RELATIONS:
        if table in api:
            db.executemany(f"INSERT INTO {table} VALUES (?,?,?,?,'api')",
                           ((row["id"], row["antecedent_name"], row["consequent_name"], row["status"])
                            for row in source_records(db, table)))
        else:
            db.execute(f"""INSERT INTO {table}
                SELECT id,antecedent_name,consequent_name,status,'baseline' FROM baseline.{table}""")
    if args.private_wiki:
        if "wiki_pages" not in api:
            raise ValueError("A completed Wiki API capture is required for --private-wiki")
        db.executemany("INSERT INTO wiki_pages VALUES (?,?,?,?)",
                       ((row["id"], row["title"], row["body"], row["updated_at"])
                        for row in source_records(db, "wiki_pages") if not row["is_deleted"]))
    db.executescript(INDEXES)
    counts = {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
              for table in ("tags", *RELATIONS, "wiki_pages")}
    counts["active_aliases"] = db.execute(
        "SELECT count(*) FROM tag_aliases WHERE status='active'").fetchone()[0]
    counts["active_implications"] = db.execute(
        "SELECT count(*) FROM tag_implications WHERE status='active'").fetchone()[0]
    counts["tags_without_api_id"] = db.execute("SELECT count(*) FROM tags WHERE id IS NULL").fetchone()[0]
    details = {
        "version": args.version, "schema_version": SCHEMA_VERSION, "sources": sources,
        "api_captures": api if args.private_wiki else {k: v for k, v in api.items() if k != "wiki_pages"},
        "counts": counts, "wiki_coverage": "local_public_api_pages" if args.private_wiki else "omitted",
        "redistribution": "local_only" if args.private_wiki else "public_core",
        "coverage": "Community baseline and daily high-frequency snapshot, optionally refreshed by public API captures.",
    }
    db.executemany("INSERT INTO vocab_metadata VALUES (?,?)",
                   ((k, json.dumps(v, ensure_ascii=False, sort_keys=True)) for k, v in details.items()))
    db.commit()
    db.execute("VACUUM")
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise RuntimeError("SQLite integrity check failed")
    return details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--daily", type=Path, required=True)
    parser.add_argument("--api", type=Path)
    parser.add_argument("--private-wiki", action="store_true")
    parser.add_argument("--version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sources = json.loads(SOURCE_CONFIG.read_text())
    for key in ("baseline", "daily"):
        path = getattr(args, key)
        if sha256(path) != sources[key]["sha256"]:
            parser.error(f"{key} SHA-256 mismatch")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Build off to the side so a failed rebuild keeps the current database usable.
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        partial = Path(tmp) / "vocab.sqlite"
        with contextlib.closing(sqlite3.connect(partial, uri=True)) as db:
            details = build(db, args, sources)
        partial.replace(args.output)
    print(json.dumps(details, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
