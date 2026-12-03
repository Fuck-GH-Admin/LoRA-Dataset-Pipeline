"""Fetch a resumable Danbooru metadata update with one direct request per second."""

import argparse
import contextlib
import json
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

HOST = "danbooru.donmai.us"
FIELDS = {
    "tags": ("id", "name", "category", "post_count", "is_deprecated", "updated_at"),
    "tag_aliases": ("id", "antecedent_name", "consequent_name", "status"),
    "tag_implications": ("id", "antecedent_name", "consequent_name", "status"),
    "wiki_pages": ("id", "title", "body", "is_deleted", "updated_at"),
}


class Api:
    def __init__(self, ip):
        self.next_request = 0
        self.resolve = ["--resolve", f"{HOST}:443:{ip}"] if ip else []

    def get(self, table, **params):
        params.update(only=",".join(FIELDS[table]))
        url = f"https://{HOST}/{table}.json?{urlencode(params)}"
        for attempt in range(5):
            time.sleep(max(0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + 1
            result = subprocess.run(
                ["curl", "--noproxy", "*", *self.resolve, "--silent", "--show-error",
                 "--connect-timeout", "8", "--max-time", "45", "--compressed",
                 "--user-agent", "LoRA-Dataset-Pipeline vocabulary snapshot",
                 "--write-out", "\n__DANBOORU_RESPONSE__%{http_code} %{header_json}", url],
                capture_output=True,
            )
            body, _, tail = result.stdout.rpartition(b"\n__DANBOORU_RESPONSE__")
            code, _, header_bytes = tail.partition(b" ")
            if result.returncode == 0 and code == b"200":
                data = json.loads(body)
                if not isinstance(data, list) or any(set(FIELDS[table]) - row.keys() for row in data):
                    raise RuntimeError(f"Unexpected {table} API response")
                return data
            if code not in {b"", b"000", b"429", b"500", b"502", b"503", b"504"}:
                raise RuntimeError(f"{table} API returned HTTP {code.decode()}")
            headers = json.loads(header_bytes or b"{}")
            wait = headers.get("retry-after", [""])[0]
            seconds = int(wait) if wait.isdecimal() else (60 if code == b"429" else 2 ** attempt)
            self.next_request = max(self.next_request, time.monotonic() + seconds)
            print(f"{table} retry after HTTP {code.decode() or 'transport error'} in {seconds}s", flush=True)
        raise RuntimeError(f"{table} API unavailable after retries")


def sync(args, db):
    db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS capture (
          table_name TEXT PRIMARY KEY, cutoff INTEGER NOT NULL, cursor INTEGER NOT NULL,
          filter TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT
        );
        CREATE TABLE IF NOT EXISTS source_rows (
          table_name TEXT NOT NULL, id INTEGER NOT NULL, payload TEXT NOT NULL,
          PRIMARY KEY(table_name,id)
        ) WITHOUT ROWID;
    """)
    api = Api(args.resolve_ip)
    for table in args.tables:
        search = f">={args.tags_since}" if table == "tags" and args.tags_since else ""
        old = db.execute("SELECT cutoff,cursor,filter,finished_at FROM capture WHERE table_name=?",
                         (table,)).fetchone()
        if old:
            limit, cursor, saved, finished = old
            if saved != search:
                raise ValueError(f"{table}: use a new database to change the snapshot scope")
            if finished:
                continue
        else:
            # Keyset pagination forces descending ID order. Wiki's ordinary
            # index otherwise returns the most recently edited page.
            newest = api.get(table, limit=1, page="b2147483647")
            limit = newest[0]["id"] if newest else 0
            cursor = 0
            with db:
                db.execute("INSERT INTO capture VALUES (?,?,?,?,?,NULL)",
                           (table, limit, cursor, search, datetime.now(timezone.utc).isoformat()))
        print(f"{table}: after {cursor}, up to {limit}", flush=True)
        pages = 0
        while cursor < limit:
            params = {"limit": 1000, "page": f"a{cursor}", "search[id]": f"1..{limit}"}
            if search:
                params["search[updated_at]"] = search
            records = api.get(table, **params)
            if not records:
                break
            ids = [row["id"] for row in records]
            if min(ids) <= cursor or max(ids) > limit or len(set(ids)) != len(ids):
                raise RuntimeError(f"{table}: API cursor or ID filter failed")
            cursor = max(ids)
            with db:
                db.executemany("INSERT INTO source_rows VALUES (?,?,?)",
                               ((table, row["id"], json.dumps(row, ensure_ascii=False)) for row in records))
                db.execute("UPDATE capture SET cursor=? WHERE table_name=?", (cursor, table))
            pages += 1
            if pages % 20 == 0:
                print(f"{table}: saved through id {cursor}", flush=True)
        with db:
            db.execute("UPDATE capture SET finished_at=? WHERE table_name=?",
                       (datetime.now(timezone.utc).isoformat(), table))
        count = db.execute("SELECT count(*) FROM source_rows WHERE table_name=?", (table,)).fetchone()[0]
        print(f"{table}: {count} rows captured", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tables", nargs="+", choices=FIELDS,
                        default=["tag_aliases", "tag_implications", "tags"])
    parser.add_argument("--tags-since", help="Fetch tags updated as of this ISO date or timestamp")
    parser.add_argument("--resolve-ip", help="Optional direct DNS address for the unchanged HTTPS hostname")
    args = parser.parse_args()
    with contextlib.closing(sqlite3.connect(args.output)) as db:
        sync(args, db)


if __name__ == "__main__":
    main()
