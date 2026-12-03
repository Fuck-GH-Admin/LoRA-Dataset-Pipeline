"""Resolve and search Danbooru names offline, through the CLI or localhost."""

import argparse
import contextlib
import json
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from build import APP_ID, SCHEMA_VERSION

TAG_FIELDS = "id,name,category,post_count,is_deprecated,source"
RELATION_FIELDS = "id,antecedent_name,consequent_name,status,source"


def open_vocab(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    if (db.execute("PRAGMA application_id").fetchone()[0] != APP_ID or
            db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION):
        db.close()
        raise sqlite3.DatabaseError("Unsupported Danbooru vocabulary schema")
    return db


def version(db):
    return {row["key"]: json.loads(row["value"]) for row in db.execute("SELECT * FROM vocab_metadata")}


def normalized(text):
    return re.sub(r"\s+", "_", text.strip().lower())


def aliases(db, name):
    rows = db.execute("""SELECT DISTINCT consequent_name,source FROM tag_aliases
                       WHERE antecedent_name=? AND status='active'
                       ORDER BY CASE source WHEN 'api' THEN 0 WHEN 'daily' THEN 1 ELSE 2 END,
                                consequent_name""", (name,)).fetchall()
    return list(dict.fromkeys(row[0] for row in rows if row[1] == rows[0][1]))


def tag(db, name):
    return db.execute(f"SELECT {TAG_FIELDS} FROM tags WHERE name=?", (name,)).fetchone()


def resolve_one(db, candidate, resolve_aliases):
    name = normalized(candidate)
    chain = [name]
    while len(chain) <= 16:
        targets = aliases(db, name) if resolve_aliases else []
        row = tag(db, name)
        if len(targets) > 1:
            return {"candidate": candidate, "match": "ambiguous", "candidates": targets, "chain": chain}
        if targets:
            name = targets[0]
            if name in chain:
                return {"candidate": candidate, "match": "error", "error_code": "alias_cycle",
                        "chain": chain + [name]}
            chain.append(name)
            continue
        if row and row["is_deprecated"] != 1:
            match = "active_alias" if len(chain) > 1 else "exact"
            return {"candidate": candidate, "match": match, "canonical": row["name"],
                    "tag": dict(row), "chain": chain}
        if len(chain) > 1:
            error = "deprecated_alias_target" if row else "missing_alias_target"
            return {"candidate": candidate, "match": "error", "error_code": error, "chain": chain}
        return {"candidate": candidate, "match": "deprecated_unmapped" if row else "unmatched"}
    return {"candidate": candidate, "match": "error", "error_code": "alias_chain_too_long", "chain": chain}


def resolve(db, candidates, resolve_aliases=True):
    if (not isinstance(candidates, list) or len(candidates) > 1000 or
            any(not isinstance(tag, str) or not tag.strip() or len(tag) > 512 for tag in candidates)):
        raise ValueError("Provide up to 1000 nonempty tag strings")
    if not isinstance(resolve_aliases, bool):
        raise ValueError("resolve_aliases must be a boolean")
    matches = [resolve_one(db, candidate, resolve_aliases) for candidate in candidates]
    return {"vocab_version": version(db)["version"], "matches": matches,
            "normalized_tags": list(dict.fromkeys(m["canonical"] for m in matches if "canonical" in m))}


def search(db, query, limit):
    if not isinstance(query, str) or not query.strip() or len(query) > 512:
        raise ValueError("Provide a nonempty query of at most 512 characters")
    limit = checked_limit(limit)
    prefix = normalized(query)
    terms = re.findall(r"[^\W_]+", query.lower())
    results = {}
    for row in db.execute(f"""SELECT {TAG_FIELDS} FROM tags
            WHERE name>=? AND name<? AND is_deprecated IS NOT 1
            ORDER BY name<>?,post_count DESC,name LIMIT ?""", (prefix, prefix + chr(0x10FFFF), prefix, limit)):
        results[row["name"]] = {**dict(row), "match": "exact" if row["name"] == prefix else "prefix"}
    if terms and len(results) < limit:
        expression = " AND ".join(f'"{term}"*' for term in terms)
        rows = db.execute(f"""SELECT {','.join('t.' + field for field in TAG_FIELDS.split(','))}
                             FROM tags_fts JOIN tags t ON t.rowid=tags_fts.rowid
                            WHERE tags_fts MATCH ? AND t.is_deprecated IS NOT 1
                            ORDER BY t.post_count DESC,t.name LIMIT ?""", (expression, limit))
        for row in rows:
            results.setdefault(row["name"], {**dict(row), "match": "tokens"})
    selected = list(results.values())[:limit]
    for result in selected:
        row = db.execute("SELECT body FROM wiki_pages WHERE title=?", (result["name"],)).fetchone()
        result["definition"] = row[0] if row else None
    return {"vocab_version": version(db)["version"], "results": selected}


def checked_limit(value):
    if type(value) is not int or not 1 <= value <= 100:
        raise ValueError("limit must be an integer between 1 and 100")
    return value


def get_records(db, path, params):
    limit = checked_limit(int(params.pop("limit", "20")))
    if path == "/tags.json":
        allowed = params.pop("search[name_matches]", None)
        if not allowed or params:
            raise ValueError("Expected search[name_matches] for one exact name")
        row = tag(db, normalized(allowed))
        return [dict(row)] if row else []
    if path == "/wiki_pages.json":
        name = params.pop("search[title]", None)
        if not name or params:
            raise ValueError("Expected search[title] for one exact title")
        row = db.execute("SELECT * FROM wiki_pages WHERE title=?", (normalized(name),)).fetchone()
        return [dict(row)] if row else []
    tables = {"/tag_aliases.json": "tag_aliases", "/tag_implications.json": "tag_implications"}
    name = params.pop("search[antecedent_name_matches]", None)
    status = params.pop("search[status]", "active")
    if not name or params:
        raise ValueError("Expected search[antecedent_name_matches] for one exact name")
    table = tables[path]
    rows = db.execute(f"""SELECT {RELATION_FIELDS} FROM {table}
                         WHERE antecedent_name=? AND status=?
                         ORDER BY consequent_name,source,id LIMIT ?""", (normalized(name), status, limit))
    return [dict(row) for row in rows]


class Handler(BaseHTTPRequestHandler):
    def send_json(self, code, result):
        payload = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def dispatch(self, post):
        path = urlsplit(self.path)
        try:
            with contextlib.closing(open_vocab(self.server.vocab_path)) as db:
                if post and path.path in {"/v1/resolve", "/v1/search"}:
                    length = int(self.headers.get("Content-Length", 0))
                    if not 0 < length <= 512_000:
                        raise ValueError("Invalid request size")
                    payload = json.loads(self.rfile.read(length))
                    if not isinstance(payload, dict):
                        raise ValueError("Expected a JSON object")
                    if path.path == "/v1/resolve":
                        data = resolve(db, payload.get("tags"), payload.get("resolve_aliases", True))
                    else:
                        data = search(db, payload.get("query"), payload.get("limit", 20))
                elif not post and path.path == "/v1/version":
                    data = version(db)
                elif not post and path.path == "/health":
                    data = {"status": "ok", "version": version(db)["version"]}
                elif not post and path.path in {"/tags.json", "/tag_aliases.json",
                                                "/tag_implications.json", "/wiki_pages.json"}:
                    params = {key: values[-1] for key, values in parse_qs(path.query).items()}
                    data = get_records(db, path.path, params)
                else:
                    self.send_json(404, {"status": "error", "error_code": "route_not_found"})
                    return
        except (ValueError, UnicodeError) as exc:
            self.send_json(400, {"status": "error", "message": str(exc)})
            return
        except sqlite3.Error:
            self.send_json(503, {"status": "error", "error_code": "vocab_unavailable"})
            return
        self.send_json(200, data)

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    cmds = parser.add_subparsers(dest="action", required=True)
    cmds.add_parser("check")
    cmds.add_parser("version")
    lookup = cmds.add_parser("resolve")
    lookup.add_argument("tags", nargs="+")
    lookup.add_argument("--no-aliases", action="store_true")
    find = cmds.add_parser("search")
    find.add_argument("query")
    find.add_argument("--limit", type=int, default=20)
    serve = cmds.add_parser("serve")
    serve.add_argument("--port", type=int, default=8768)
    args = parser.parse_args()
    with contextlib.closing(open_vocab(args.db)) as db:
        if args.action == "check":
            result = db.execute("PRAGMA integrity_check").fetchone()[0]
            if result != "ok":
                raise SystemExit(result)
            data = {"status": result, **version(db)}
        elif args.action == "resolve":
            data = resolve(db, args.tags, not args.no_aliases)
        elif args.action == "search":
            data = search(db, args.query, args.limit)
        else:
            data = version(db)
    if args.action == "serve":
        with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as http:
            http.vocab_path = args.db
            print(f"Serving {data['version']} at http://127.0.0.1:{args.port}", flush=True)
            http.serve_forever()
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
