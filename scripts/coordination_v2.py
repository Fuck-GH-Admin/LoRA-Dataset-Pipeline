#!/usr/bin/env python3
"""Server-local V2 transactional core. No network or image processing inside write transactions."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import random
import re
import sqlite3
import sys
import time
import uuid
from collections import defaultdict
from pathlib import Path

VERSION = "2.5"
ROOT = Path("/srv/lora-dataset-pipeline")
SOURCE = ROOT / "source"
DB = ROOT / "state/coordination.sqlite3"
LEASE = 3 * 3600
RAW_RUN = "pixiv-dual-20261203"
VOCAB = "danbooru-vocab-2026-12-03-v1"
SOURCE_COMMIT = "cb511a371cf71afa5362a1fbc3b5a77663b7e515"
IDENTITY = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,159}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")
OUTPUT_NAMES = ("refined", "normalized", "search_zh")
BATCH_STANDALONE = 30
COORDINATOR_WINDOW_DEFAULT = 96
COORDINATOR_WINDOW_MIN = 16
COORDINATOR_WINDOW_MAX = 96
BATCH_TARGET = 36
BATCH_MAX_PAGES = 40
BATCH_MAX_AUTHORS = 24


class ProtocolError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise ProtocolError(message)


def obj(v):
    return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def load(v):
    return json.loads(v)


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity(value):
    require(isinstance(value, str) and IDENTITY.fullmatch(value), "invalid identity")
    return value


def key(row):
    require(type(row.get("work_id")) is int and type(row.get("page")) is int
            and row["work_id"] > 0 and row["page"] >= 0, "invalid work/page identity")
    return (row["work_id"], row["page"])


def scope_keys(scope):
    return {(p["work_id"], p["page"]) for p in scope["pages"]}


def page_pairs(values):
    pairs = set()
    for pair in values:
        require(isinstance(pair, (list, tuple)) and len(pair) == 2, "expected work_id and page")
        item = key({"work_id": pair[0], "page": pair[1]})
        require(item not in pairs, "duplicate page")
        pairs.add(item)
    return [list(pair) for pair in sorted(pairs)]

def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


SCHEMA = """
CREATE TABLE IF NOT EXISTS rounds(
 id TEXT PRIMARY KEY, active INTEGER NOT NULL CHECK(active IN (0,1)),
 manifest_sha TEXT NOT NULL, base_commit TEXT NOT NULL,
 raw_run TEXT NOT NULL, vocab TEXT NOT NULL, created REAL NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_round ON rounds(active) WHERE active=1;
CREATE TABLE IF NOT EXISTS retained(
 author_id INTEGER PRIMARY KEY, pages INTEGER NOT NULL, source TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reservations(
 round_id TEXT NOT NULL REFERENCES rounds(id), op_id TEXT NOT NULL,
 session TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(round_id,op_id));
CREATE TABLE IF NOT EXISTS authors(
 round_id TEXT NOT NULL REFERENCES rounds(id), author_id INTEGER NOT NULL,
 scope TEXT NOT NULL, status TEXT NOT NULL, owner TEXT NOT NULL,
 epoch INTEGER NOT NULL, lease REAL NOT NULL, reason TEXT,
 PRIMARY KEY(round_id,author_id));
CREATE TABLE IF NOT EXISTS tasks(
 id TEXT PRIMARY KEY, round_id TEXT NOT NULL, author_id INTEGER NOT NULL,
 scope TEXT NOT NULL, status TEXT NOT NULL, owner TEXT, epoch INTEGER NOT NULL DEFAULT 0,
 lease REAL NOT NULL DEFAULT 0, stage TEXT, report TEXT, reason TEXT,
 FOREIGN KEY(round_id,author_id) REFERENCES authors(round_id,author_id));
CREATE INDEX IF NOT EXISTS ready_tasks ON tasks(round_id,status,lease);
CREATE TABLE IF NOT EXISTS worker_bindings(
 round_id TEXT NOT NULL, session TEXT NOT NULL, task_id TEXT NOT NULL REFERENCES tasks(id),
 PRIMARY KEY(round_id,session));
CREATE TABLE IF NOT EXISTS worker_batch_slots(
 round_id TEXT NOT NULL REFERENCES rounds(id), session TEXT NOT NULL, slot INTEGER NOT NULL CHECK(slot>=1),
 task_id TEXT REFERENCES tasks(id), epoch INTEGER, pages INTEGER NOT NULL,
 archive_handled INTEGER NOT NULL DEFAULT 0 CHECK(archive_handled IN (0,1)), stop_reason TEXT,
 PRIMARY KEY(round_id,session,slot),
 CHECK((task_id IS NULL AND epoch IS NULL AND pages=0 AND stop_reason IS NOT NULL)
    OR (task_id IS NOT NULL AND epoch IS NOT NULL AND pages>0 AND stop_reason IS NULL)));
CREATE TABLE IF NOT EXISTS preflight(
 task_id TEXT PRIMARY KEY REFERENCES tasks(id), evidence TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS verified_packages(
 round_id TEXT NOT NULL, package_id TEXT NOT NULL, evidence TEXT NOT NULL,
 PRIMARY KEY(round_id,package_id));
CREATE TABLE IF NOT EXISTS verified_pages(
 round_id TEXT NOT NULL, work_id INTEGER NOT NULL, page INTEGER NOT NULL,
 sha256 TEXT NOT NULL, package_id TEXT NOT NULL, image_path TEXT NOT NULL,
 PRIMARY KEY(round_id,work_id,page),
 FOREIGN KEY(round_id,package_id) REFERENCES verified_packages(round_id,package_id));
CREATE TABLE IF NOT EXISTS outputs(
 task_id TEXT NOT NULL REFERENCES tasks(id), work_id INTEGER NOT NULL, page INTEGER NOT NULL,
 refined TEXT NOT NULL, normalized TEXT NOT NULL, search_zh TEXT NOT NULL,
 PRIMARY KEY(task_id,work_id,page));
CREATE TABLE IF NOT EXISTS events(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, round_id TEXT NOT NULL,
 actor TEXT NOT NULL, action TEXT NOT NULL, entity TEXT, detail TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS task_events_by_action ON events(round_id,entity,action,seq);
"""


class Core:
    def __init__(self, path=DB, source=SOURCE, clock=time.time):
        self.path = Path(path)
        self.source = Path(source)
        self.clock = clock
        self.db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA busy_timeout=30000")

    def close(self):
        self.db.close()

    def bootstrap(self):
        require(self.db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal", "WAL unavailable")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript(SCHEMA)
        require(self.db.execute("PRAGMA quick_check").fetchone()[0] == "ok", "DB integrity error")
        return {"version": VERSION, "journal_mode": "wal", "active_round": self.active_id()}

    @contextlib.contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    @contextlib.contextmanager
    def snapshot(self):
        """Read a consistent view across queries without acquiring a write lock."""
        with self.db:
            self.db.execute("BEGIN")
            yield

    def active_id(self):
        row = self.db.execute("SELECT id FROM rounds WHERE active=1").fetchone()
        return row[0] if row else None

    def active(self, round_id):
        identity(round_id)
        row = self.db.execute("SELECT * FROM rounds WHERE id=? AND active=1", (round_id,)).fetchone()
        require(row is not None, "inactive or wrong round")
        return row

    def event(self, rid, actor, action, entity=None, detail=None):
        self.db.execute("INSERT INTO events(at,round_id,actor,action,entity,detail) VALUES(?,?,?,?,?,?)",
                        (self.clock(), rid, actor, action, str(entity) if entity is not None else None,
                         obj(detail or {})))

    def _retirement(self, rid, session):
        return self.db.execute("""SELECT detail FROM events WHERE round_id=? AND entity=?
            AND action='session_retired' AND actor='operator' LIMIT 1""", (rid, session)).fetchone()

    def assert_session_open(self, rid, session):
        identity(session)
        require(self._retirement(rid, session) is None, "session retired by operator")

    def retire_sessions(self, rid, workers, coordinators):
        workers = sorted({identity(s) for s in workers})
        coordinators = sorted({identity(s) for s in coordinators})
        require(workers or coordinators, "specify at least one session")
        require(set(workers).isdisjoint(coordinators), "a session may have only one retirement role")
        receipts = []
        with self.tx():
            self.active(rid)
            for role, sessions in (("worker", workers), ("coordinator", coordinators)):
                for session in sessions:
                    prior = self._retirement(rid, session)
                    if prior:
                        receipt = load(prior[0])
                        require(receipt["role"] == role, "retirement role mismatch")
                    else:
                        receipt = self._retire_session(rid, role, session)
                        self.event(rid, "operator", "session_retired", session, receipt)
                    receipts.append(receipt)
        return {"status": "sessions_retired", "round_id": rid, "sessions": receipts,
                "released_tasks": sum(len(r.get("tasks", [])) for r in receipts),
                "saved_pages_retained": sum(t["saved_pages"] for r in receipts for t in r.get("tasks", [])),
                "preparing_authors_released": sum(len(r.get("preparing_authors", [])) for r in receipts)}

    def _retire_session(self, rid, role, session):
        receipt = {"session": session, "role": role}
        if role == "worker":
            known = self.db.execute("""SELECT 1 FROM worker_bindings WHERE round_id=? AND session=?
                UNION ALL SELECT 1 FROM worker_batch_slots WHERE round_id=? AND session=? LIMIT 1""",
                (rid, session, rid, session)).fetchone()
            require(known is not None, "unknown Worker session: " + session)
            receipt["tasks"] = [dict(row) for row in self.db.execute("""SELECT t.id, t.epoch,
                (SELECT count(*) FROM outputs o WHERE o.task_id=t.id) AS saved_pages
                FROM tasks t WHERE t.round_id=? AND t.owner=? AND t.status IN ('claimed','running') ORDER BY t.id""",
                (rid, session))]
            self.db.execute("""UPDATE tasks SET status='ready',owner=NULL,epoch=epoch+1,lease=0,stage='released',
                reason='operator retired worker session' WHERE round_id=? AND owner=? AND status IN ('claimed','running')""",
                (rid, session))
        else:
            known = self.db.execute("""SELECT 1 FROM reservations WHERE round_id=? AND session=?
                UNION ALL SELECT 1 FROM authors WHERE round_id=? AND owner=? LIMIT 1""",
                (rid, session, rid, session)).fetchone()
            require(known is not None, "unknown Coordinator session: " + session)
            receipt["preparing_authors"] = [row[0] for row in self.db.execute("""SELECT author_id FROM authors
                WHERE round_id=? AND owner=? AND status='preparing' ORDER BY author_id""", (rid, session))]
            self.db.execute("""UPDATE authors SET epoch=epoch+1,lease=0
                WHERE round_id=? AND owner=? AND status='preparing'""", (rid, session))
        return receipt

    def open_round(self, rid, manifest_sha, base_commit, retained):
        identity(rid)
        require(HEX.fullmatch(manifest_sha), "invalid manifest digest")
        require(re.fullmatch(r"[0-9a-f]{40}", base_commit), "invalid base commit")
        with self.tx():
            require(self.active_id() is None, "another active round exists")
            for e in retained:
                aid = int(e["author_id"])
                pages = len(scope_keys(e["scope"]))
                require(pages > 0 and e["status"] == "submitted", "invalid retained author")
                row = self.db.execute("SELECT pages FROM retained WHERE author_id=?", (aid,)).fetchone()
                if row:
                    require(row[0] == pages, "retained author coverage changed")
                else:
                    self.db.execute("INSERT INTO retained VALUES(?,?,?)", (aid, pages, obj(e)))
            self.db.execute("INSERT INTO rounds VALUES(?,?,?,?,?,?,?)",
                            (rid, 1, manifest_sha, base_commit, RAW_RUN, VOCAB, self.clock()))
            self.event(rid, "operator", "open")
        return rid

    @staticmethod
    def groups(a, target=60):
        groups, current, count = [], [], 0
        for w in sorted(a["works"], key=lambda x: x["work_id"]):
            n = len(w["page_numbers"])
            require(n > 0, "empty work")
            if current and count + n > target:
                groups.append(current)
                current, count = [], 0
            current.append(w)
            count += n
        if current:
            groups.append(current)
        scopes = []
        for group in groups:
            pages = [{"work_id": int(w["work_id"]), "page": int(p)}
                     for w in group for p in w["page_numbers"]]
            packages = sorted({p for w in group for p in w["package_ids"]})
            scopes.append({"author_ids": [int(a["author_id"])], "work_ids": [int(w["work_id"]) for w in group],
                           "pages": pages, "package_ids": packages, "complete_author": len(groups) == 1,
                           "asset_types": ["image_zip"], "needs_retrieval": True})
        full = [key(p) for s in scopes for p in s["pages"]]
        require(len(full) == len(set(full)) == a["static_page_count"], "author scope mismatch")
        require(set(a["package_ids"]) == {p for s in scopes for p in s["package_ids"]}, "package scope mismatch")
        return scopes

    def resource_wait(self, rid, aid):
        """A durable shared resource wait, including pre-v3 deferred rows."""
        row = self.db.execute("""SELECT a.epoch,a.status,a.lease,e.detail FROM authors a
            JOIN events e ON e.round_id=a.round_id AND e.entity=CAST(a.author_id AS TEXT)
                AND e.action='coordinator_deferred'
            WHERE a.round_id=? AND a.author_id=? AND a.status='preparing' AND a.lease<=?
            ORDER BY e.seq DESC LIMIT 1""", (rid,aid,self.clock())).fetchone()
        if not row or load(row["detail"]).get("kind","resource_wait") != "resource_wait":
            return False
        # Incomplete preparation must remain recoverable through the normal window.
        # An undispatched successor is instead recovered through its persisted request.
        if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='coordinator_package_requests'").fetchone():
            incomplete=self.db.execute("""SELECT 1 FROM authors a,json_each(a.scope,'$.package_ids') j
                LEFT JOIN coordinator_package_requests p ON p.round_id=a.round_id AND p.package_id=j.value
                LEFT JOIN coordinator_requests q ON q.request_id=p.request_id
                WHERE a.round_id=? AND a.author_id=? AND (q.request_id IS NULL OR
                    (q.commit_sha IS NULL AND json_extract(q.body,'$.recovery_of') IS NULL)) LIMIT 1""",
                (rid,aid)).fetchone()
            if incomplete: return False
        return True

    def reserve(self, rid, session, op_id, catalog, window=COORDINATOR_WINDOW_DEFAULT, *,
                recover_preparing=False, recovery_source="actions"):
        identity(session); identity(op_id)
        require(type(window) is int and COORDINATOR_WINDOW_MIN <= window <= COORDINATOR_WINDOW_MAX,
                f"window must be {COORDINATOR_WINDOW_MIN}-{COORDINATOR_WINDOW_MAX} authors")
        require(len(catalog) > 0, "empty catalog")
        # No remote I/O in transaction. Reusing op_id is idempotent.
        with self.tx():
            self.active(rid)
            self.assert_session_open(rid, session)
            old = self.db.execute("SELECT session,result FROM reservations WHERE round_id=? AND op_id=?",
                                  (rid, op_id)).fetchone()
            if old:
                require(old["session"] == session, "reservation identity collision")
                return load(old["result"])
            require(not self.db.execute("SELECT 1 FROM events WHERE round_id=? AND actor=? AND action='session_terminal' AND json_extract(detail,'$.role')='coordinator' LIMIT 1",(rid,session)).fetchone(),
                    "Coordinator session already has a terminal receipt")
            unavailable = {x[0] for x in self.db.execute("SELECT author_id FROM retained")}
            unavailable.update(x[0] for x in self.db.execute("SELECT author_id FROM authors WHERE round_id=?", (rid,)))
            recoverable = {}
            if recover_preparing:
                # Retry cache-local failures only in a different session. Each session attempts each failing author once.
                rows = self.db.execute("""SELECT author_id,epoch FROM authors a WHERE round_id=? AND status='preparing'
                    AND lease<=? AND NOT EXISTS(SELECT 1 FROM retained r WHERE r.author_id=a.author_id)
                    AND NOT EXISTS(SELECT 1 FROM events e WHERE e.round_id=a.round_id AND e.actor=?
                        AND e.entity=CAST(a.author_id AS TEXT) AND e.action IN ('cache_deferred','coordinator_deferred'))""", (rid, self.clock(), session))
                recoverable = {r["author_id"]: r["epoch"] for r in rows
                               if recovery_source == "cache" or not self.resource_wait(rid,r["author_id"])}
            selected = [a for a in catalog if a["author_id"] in recoverable and a["static_page_count"] > 0
                        and not a["ugoira_package_ids"]][:window] if recoverable else []
            if not selected:
                start = random.randrange(len(catalog))
                # Search a random circular window; try another window only if entirely unavailable.
                for offset in range(0, len(catalog), window):
                    current = [catalog[(start + i) % len(catalog)] for i in range(offset, min(offset + window, len(catalog)))]
                    selected = [a for a in current if a["static_page_count"] > 0 and not a["ugoira_package_ids"]
                                and a["author_id"] not in unavailable]
                    if selected:
                        break
            result = []
            for a in selected:
                aid = int(a["author_id"])
                if aid in recoverable:
                    epoch = recoverable[aid] + 1
                    self.db.execute("UPDATE authors SET owner=?,epoch=?,lease=?,reason=NULL WHERE round_id=? AND author_id=?",
                                    (session, epoch, self.clock() + LEASE, rid, aid))
                    tids = [t["id"] for t in self.task_rows(rid, aid)]
                    result.append({"author_id": aid, "epoch": epoch, "task_ids": tids, "pages": a["static_page_count"],
                                   "package_ids": a["package_ids"], "recovered": True})
                    self.event(rid, session, "recover_author", aid, {"epoch": epoch})
                    continue
                scopes = self.groups(a)
                self.db.execute("INSERT INTO authors VALUES(?,?,?,?,?,?,?,NULL)",
                                (rid, aid, obj(a), "preparing", session, 1, self.clock() + LEASE))
                tids = []
                for i, scope in enumerate(scopes, 1):
                    tid = f"{rid}-a{aid}-{i}"
                    self.db.execute("INSERT INTO tasks(id,round_id,author_id,scope,status) VALUES(?,?,?,?,?)",
                                    (tid, rid, aid, obj(scope), "draft"))
                    tids.append(tid)
                result.append({"author_id": aid, "epoch": 1, "task_ids": tids,
                               "pages": a["static_page_count"], "package_ids": a["package_ids"]})
            self.db.execute("INSERT INTO reservations VALUES(?,?,?,?)", (rid, op_id, session, obj(result)))
            self.event(rid, session, "reserve", op_id, {"authors": len(result)})
            return result

    def owned_author(self, rid, aid, session, epoch):
        self.active(rid)
        a = self.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?", (rid, aid)).fetchone()
        require(a is not None and a["owner"] == session and a["epoch"] == epoch
                and a["status"] == "preparing" and a["lease"] > self.clock(), "coordinator fenced or author not preparing")
        return a

    def recover_author(self, rid, aid, session, *, expected_epoch=None):
        identity(session)
        with self.tx():
            self.active(rid)
            self.assert_session_open(rid, session)
            a = self.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?", (rid, aid)).fetchone()
            require(a is not None, "author not recoverable")
            require(expected_epoch is None or a["epoch"]==expected_epoch,
                    "author recovery snapshot changed; inspect current state")
            if a["status"] == "ready":
                # A lost maintenance handoff response can be replayed by its current owner.
                if a["owner"] == session and self.db.execute("""SELECT 1 FROM events WHERE round_id=?
                    AND entity=? AND action='recover_author' AND actor=? AND json_extract(detail,'$.epoch')=?
                    AND json_extract(detail,'$.maintenance')=1 LIMIT 1""",
                    (rid, str(aid), session, a["epoch"])).fetchone():
                    return a["epoch"]
                retired = self._retirement(rid, a["owner"])
                require(retired is not None and load(retired[0])["role"] == "coordinator",
                        "published author coordinator is still registered")
                lease = 0
            else:
                require(not self.db.execute("SELECT 1 FROM events WHERE round_id=? AND actor=? AND action='session_terminal' AND json_extract(detail,'$.role')='coordinator' LIMIT 1",(rid,session)).fetchone(),
                        "Coordinator session already has a terminal receipt")
                require(a["status"] == "preparing" and a["lease"] <= self.clock(), "author not recoverable")
                lease = self.clock() + LEASE
            epoch = a["epoch"] + 1
            self.db.execute("UPDATE authors SET owner=?,epoch=?,lease=? WHERE round_id=? AND author_id=?",
                            (session, epoch, lease, rid, aid))
            detail = {"epoch": epoch}
            if a["status"] == "ready":
                detail["maintenance"] = True
            self.event(rid, session, "recover_author", aid, detail)
            return epoch

    def renew_author(self, rid, aid, session, epoch):
        with self.tx():
            self.owned_author(rid, aid, session, epoch)
            self.db.execute("UPDATE authors SET lease=? WHERE round_id=? AND author_id=?",
                            (self.clock()+LEASE, rid, aid))

    def block_author(self, rid, aid, session, epoch, reason, excluded=False):
        require(isinstance(reason, str) and reason.strip(), "reason required")
        with self.tx():
            self.active(rid)
            prior = self.db.execute("SELECT status,owner,epoch,reason FROM authors WHERE round_id=? AND author_id=?",
                                    (rid,aid)).fetchone()
            if prior and tuple(prior) == ("excluded" if excluded else "blocked", session, epoch, reason):
                return
            self.owned_author(rid, aid, session, epoch)
            self.db.execute("UPDATE authors SET status=?,reason=?,lease=0 WHERE round_id=? AND author_id=?",
                            ("excluded" if excluded else "blocked", reason, rid, aid))
            self.db.execute("UPDATE tasks SET status='blocked',reason=? WHERE round_id=? AND author_id=?",
                            (reason, rid, aid))
            self.event(rid, session, "exclude" if excluded else "block", aid, {"reason": reason})

    def task_rows(self, rid, aid):
        return list(self.db.execute("SELECT * FROM tasks WHERE round_id=? AND author_id=? ORDER BY id", (rid, aid)))

    def write_verified_packages(self, rid, prepared):
        """Persist validated evidence inside the caller's publish or recovery transaction."""
        require(self.db.in_transaction, "verified evidence requires a transaction")
        for pid, evidence, pages in prepared:
            prior = self.db.execute(
                "SELECT evidence FROM verified_packages WHERE round_id=? AND package_id=?", (rid, pid)
            ).fetchone()
            if prior:
                previous = load(prior[0])
                require(all(previous.get(field) == evidence[field] for field in ("archive_sha256", "archive_bytes")),
                        "registered package content changed")
            self.db.execute("""INSERT INTO verified_packages VALUES(?,?,?)
                               ON CONFLICT(round_id,package_id) DO UPDATE SET evidence=excluded.evidence""",
                            (rid, pid, obj(evidence)))
            for page in pages:
                work_id, number = key(page)
                if evidence.get("mode") == "server_cache":
                    path = "server-cache:" + pid + "#" + page["filename"]
                else:
                    path = "github-artifact:" + str(evidence["artifacts"][0]["id"]) + "#" + page["filename"]
                changed = self.db.execute("""INSERT INTO verified_pages VALUES(?,?,?,?,?,?)
                    ON CONFLICT(round_id,work_id,page) DO UPDATE SET image_path=excluded.image_path
                    WHERE verified_pages.sha256=excluded.sha256 AND verified_pages.package_id=excluded.package_id""",
                    (rid, work_id, number, page["sha256"], pid, path))
                require(changed.rowcount == 1, "registered page content or package changed")

    def publish(self, rid, aid, session, epoch, prepared=None):
        # Publish resources and claimable tasks in one transaction, including concurrent retries.
        with self.tx():
            self.active(rid)
            prior = self.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?", (rid, aid)).fetchone()
            if prior and prior["status"] in ("ready", "complete", "archived"):
                require(prior["owner"] == session and prior["epoch"] == epoch, "coordinator fenced")
                return prior["status"]
            self.owned_author(rid, aid, session, epoch)
            if prepared is not None:
                self.write_verified_packages(rid, prepared)
                self.event(rid, session, "resource_verified", aid, {"packages": len(prepared)})
            tasks = self.task_rows(rid, aid)
            require(tasks and all(t["status"] == "draft" for t in tasks), "invalid task states")
            for t in tasks:
                s = load(t["scope"])
                expected = scope_keys(s)
                p = self.db.execute("SELECT evidence FROM preflight WHERE task_id=?", (t["id"],)).fetchone()
                require(p is not None, "preflight not verified")
                ev = load(p[0])
                require(ev["status"] == "pass" and ev["static_pages"] == len(expected), "invalid preflight evidence")
                require(all(self.db.execute("SELECT 1 FROM verified_packages WHERE round_id=? AND package_id=?",
                                            (rid, pid)).fetchone() for pid in s["package_ids"]), "package not verified")
                for w, page in expected:
                    v = self.db.execute("SELECT package_id FROM verified_pages WHERE round_id=? AND work_id=? AND page=?",
                                        (rid, w, page)).fetchone()
                    require(v is not None and v[0] in s["package_ids"], "page not verified")
            self.db.execute("UPDATE authors SET status='ready',lease=0 WHERE round_id=? AND author_id=?", (rid, aid))
            self.db.execute("UPDATE tasks SET status='ready' WHERE round_id=? AND author_id=?", (rid, aid))
            self.event(rid, session, "publish", aid, {"tasks": len(tasks)})
            return "ready"

    def detail(self, task):
        t = dict(task)
        t["scope"] = load(t["scope"])
        t["completed"] = [[x[0], x[1]] for x in self.db.execute(
            "SELECT work_id,page FROM outputs WHERE task_id=? ORDER BY work_id,page", (t["id"],))]
        t["remaining"] = sorted([list(x) for x in scope_keys(t["scope"]) - {tuple(x) for x in t["completed"]}])
        return t

    def _pick_task(self, rid, eligible_ids, pages=0, authors=(), max_new_pages=None, *,
                   package_live=None, exclude_session=None):
        query = """SELECT t.id, t.author_id, json_extract(t.scope,'$.package_ids') AS package_ids
                   FROM tasks t JOIN authors a ON a.round_id=t.round_id AND a.author_id=t.author_id
                   WHERE t.round_id=:rid AND a.status='ready' AND t.stage IS NOT 'resource_unavailable' AND
                   (t.status='ready' OR (t.status IN ('claimed','running') AND t.lease<=:now))
                   AND (:eligible IS NULL OR t.id IN (SELECT value FROM json_each(:eligible)))"""
        params = {"rid": rid, "now": self.clock(), "eligible": None if eligible_ids is None else obj(eligible_ids)}
        if exclude_session is not None:
            query += """ AND t.id NOT IN (SELECT task_id FROM worker_batch_slots
                         WHERE round_id=:rid AND session=:session AND task_id IS NOT NULL)"""
            params["session"] = exclude_session
        if max_new_pages is not None:
            query += """ AND json_array_length(t.scope,'$.pages') -
                         (SELECT count(*) FROM outputs o WHERE o.task_id=t.id) <= :max_new_pages"""
            params["max_new_pages"] = max_new_pages
        if pages:
            query += """ AND json_array_length(t.scope,'$.pages') <= :max_task_pages
                         AND (:authors IS NULL OR t.author_id IN (SELECT value FROM json_each(:authors)))
                         ORDER BY abs(json_array_length(t.scope,'$.pages') - :wanted), random()"""
            params.update(max_task_pages=min(BATCH_STANDALONE - 1, BATCH_MAX_PAGES - pages),
                          authors=obj(sorted(authors)) if len(authors) >= BATCH_MAX_AUTHORS else None,
                          wanted=BATCH_TARGET - pages)
        else:
            query += " ORDER BY random()"
        if package_live is None:
            return self.db.execute(query + " LIMIT 1", params).fetchone()
        for candidate in self.db.execute(query, params):
            if all(package_live(pid) for pid in load(candidate["package_ids"])):
                return candidate
        return None

    def _assign_task(self, rid, session, task, *, continuous=False):
        tid = task["id"]
        self.db.execute("UPDATE tasks SET status='claimed',owner=?,epoch=epoch+1,lease=?,stage='claimed',reason=NULL WHERE id=?",
                        (session, self.clock()+LEASE, tid))
        result = self.detail(self.db.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone())
        claim = {"epoch": result["epoch"]}
        if continuous:
            result["inherited_pages"] = claim["inherited_pages"] = len(result["completed"])
        self.event(rid, session, "claim", tid, claim)
        return result

    def _continuous_session(self, rid, session):
        return self.db.execute("""SELECT 1 FROM events WHERE round_id=? AND entity=?
                                  AND action='continuous_session_started' LIMIT 1""", (rid, session)).fetchone()

    def _claim_baseline(self, rid, tid, session, epoch):
        claim = self.db.execute("""SELECT json_extract(detail,'$.inherited_pages') FROM events
                                   WHERE round_id=? AND entity=? AND actor=? AND action='claim'
                                   AND json_extract(detail,'$.epoch')=?""", (rid, tid, session, epoch)).fetchone()
        require(claim is not None and type(claim[0]) is int, "missing claim baseline")
        return claim[0]

    def _recorded_release(self, rid, tid, session, epoch):
        row = self.db.execute("""SELECT detail FROM events WHERE round_id=? AND entity=? AND actor=?
                                 AND action='release' AND json_extract(detail,'$.epoch')=?
                                 ORDER BY seq DESC LIMIT 1""", (rid, tid, session, epoch)).fetchone()
        return load(row[0]) if row else None

    def _continued_slot_state(self, rid, session, slot):
        release = self._recorded_release(rid, slot["task_id"], session, slot["epoch"])
        if release and release.get("continue_session") is True:
            # Use the saved receipt even if the next owner has since changed this task.
            return {**release["progress"], "round_id": rid, "session": session, "slot": slot["slot"],
                    "task_id": slot["task_id"], "epoch": slot["epoch"], "status": "released",
                    "has_active_lease": False, "archive_handled": False, "continue_session": True,
                    "resource_unavailable": release["resource_unavailable"], "review_pages": release["review_pages"],
                    "reason": release["reason"]}

    def _replay_slot_or_require_archive(self, session, slot, previous):
        t = self.db.execute("SELECT * FROM tasks WHERE id=?", (previous["task_id"],)).fetchone()
        require(t["owner"] == session and t["epoch"] == previous["epoch"], "previous worker session fenced")
        if t["status"] in ("claimed", "running"):
            require(t["lease"] > self.clock(), "lease expired")
        if previous["slot"] == slot:
            return self.detail(t)
        require(t["status"] == "submitted" and previous["archive_handled"],
                "submit and archive previous task before claiming next slot")

    def claim(self, rid, session, eligible_ids=None):
        identity(session)
        with self.tx():
            self.active(rid)
            self.assert_session_open(rid, session)
            require(not self.db.execute("SELECT 1 FROM worker_batch_slots WHERE round_id=? AND session=? LIMIT 1",
                                        (rid, session)).fetchone(), "session already uses batch claims")
            bound = self.db.execute("SELECT task_id FROM worker_bindings WHERE round_id=? AND session=?",
                                    (rid, session)).fetchone()
            if bound:
                t = self.db.execute("SELECT * FROM tasks WHERE id=?", (bound[0],)).fetchone()
                require(t["owner"] == session, "previous worker session fenced")
                if t["status"] in ("claimed", "running"):
                    require(t["lease"] > self.clock(), "lease expired")
                return self.detail(t)
            t = self._pick_task(rid, eligible_ids)
            if t is None:
                return None
            self.db.execute("INSERT INTO worker_bindings VALUES(?,?,?)", (rid, session, t["id"]))
            return self._assign_task(rid, session, t)

    def claim_batch(self, rid, session, slot, eligible_ids, max_new_pages=None):
        """One lease at a time. (round, session, slot) is the idempotency key."""
        identity(session)
        require(type(slot) is int and 1 <= slot <= BATCH_MAX_PAGES + 1, "invalid batch slot")
        if max_new_pages is not None:
            require(slot > 1 and type(max_new_pages) is int and 0 <= max_new_pages <= BATCH_MAX_PAGES,
                    "max-new-pages requires a follow-up slot and a value from 0 to 40")
        with self.tx():
            self.active(rid)
            self.assert_session_open(rid, session)
            require(not self._continuous_session(rid, session), "session already uses continuous claims")
            require(not self.db.execute("SELECT 1 FROM worker_bindings WHERE round_id=? AND session=?",
                                        (rid, session)).fetchone(), "session already uses single-task claims")
            history = list(self.db.execute(
                """SELECT s.*, t.author_id FROM worker_batch_slots s LEFT JOIN tasks t ON t.id=s.task_id
                   WHERE s.round_id=? AND s.session=? AND s.slot<=? ORDER BY s.slot""", (rid, session, slot)))
            pages = sum(row["pages"] for row in history)
            authors = {row["author_id"] for row in history if row["task_id"] is not None}
            batch = {"slot": slot, "pages": pages, "authors": len(authors)}
            previous = history[-1] if history else None
            if previous and previous["stop_reason"]:
                require(previous["slot"] == slot, "batch already closed")
                return {"status": "batch_complete" if pages else "empty", "reason": previous["stop_reason"], "batch": batch}
            if previous:
                replay = self._replay_slot_or_require_archive(session, slot, previous)
                if replay is not None:
                    return {**replay, "batch": batch}
            require(slot == len(history) + 1, "batch slots must be consecutive")

            if history and history[0]["pages"] >= BATCH_STANDALONE:
                reason = "standalone"
            elif pages >= BATCH_TARGET:
                reason = "target_reached"
            elif max_new_pages == 0:
                reason = "session_capacity"
            else:
                task = self._pick_task(rid, eligible_ids, pages, authors, max_new_pages)
                if task is not None:
                    result = self._assign_task(rid, session, task)
                    size = len(result["scope"]["pages"])
                    self.db.execute("""INSERT INTO worker_batch_slots(round_id,session,slot,task_id,epoch,pages)
                                       VALUES(?,?,?,?,?,?)""", (rid, session, slot, result["id"], result["epoch"], size))
                    authors.add(task["author_id"])
                    return {**result, "batch": {"slot": slot, "pages": pages + size, "authors": len(authors)}}
                if max_new_pages is not None:
                    reason = "no_fit_within_capacity"
                else:
                    reason = "no_fit" if pages else "empty"
            self.db.execute("""INSERT INTO worker_batch_slots(round_id,session,slot,pages,stop_reason)
                               VALUES(?,?,?,0,?)""", (rid, session, slot, reason))
            return {"status": "batch_complete" if pages else "empty", "reason": reason, "batch": batch}

    def claim_next(self, rid, session, slot, eligible_ids=None, *, package_live=None):
        """Claim or replay one slot of a continuous session. Use the existing slot and archive ledger."""
        identity(session)
        require(type(slot) is int and slot >= 1, "invalid continuous slot")
        require(eligible_ids is not None or package_live is not None, "resource eligibility required")
        with self.tx():
            self.active(rid)
            self.assert_session_open(rid, session)
            require(not self.db.execute("SELECT 1 FROM worker_bindings WHERE round_id=? AND session=?",
                                        (rid, session)).fetchone(), "session already uses single-task claims")
            latest = self.db.execute("""SELECT * FROM worker_batch_slots WHERE round_id=? AND session=?
                                        ORDER BY slot DESC LIMIT 1""", (rid, session)).fetchone()
            if latest is None:
                require(slot == 1, "batch slots must be consecutive")
                self.event(rid, session, "continuous_session_started", session)
            else:
                require(self._continuous_session(rid, session), "session already uses bounded batch claims")
                require(slot <= latest["slot"] + 1, "batch slots must be consecutive")
                previous = latest
                if slot < latest["slot"]:
                    previous = self.db.execute("""SELECT * FROM worker_batch_slots
                                                  WHERE round_id=? AND session=? AND slot=?""",
                                               (rid, session, slot)).fetchone()
                if previous["stop_reason"]:
                    require(previous["slot"] == slot, "batch already closed")
                    return {"status": "empty" if slot == 1 else "batch_complete",
                            "reason": previous["stop_reason"], "slot": slot}
                released = self._continued_slot_state(rid, session, previous)
                if released is None:
                    replay = self._replay_slot_or_require_archive(session, slot, previous)
                    if replay is not None:
                        baseline = self._claim_baseline(rid, replay["id"], session, replay["epoch"])
                        return {**replay, "slot": slot, "inherited_pages": baseline}
                elif previous["slot"] == slot:
                    return released

            task = self._pick_task(rid, eligible_ids, package_live=package_live, exclude_session=session)
            if task is None:
                self.db.execute("""INSERT INTO worker_batch_slots(round_id,session,slot,pages,stop_reason)
                                   VALUES(?,?,?,0,'no_claimable_task')""", (rid, session, slot))
                return {"status": "empty" if slot == 1 else "batch_complete", "reason": "no_claimable_task", "slot": slot}
            result = self._assign_task(rid, session, task, continuous=True)
            self.db.execute("""INSERT INTO worker_batch_slots(round_id,session,slot,task_id,epoch,pages)
                               VALUES(?,?,?,?,?,?)""",
                            (rid, session, slot, result["id"], result["epoch"], len(result["scope"]["pages"])))
            return {**result, "slot": slot}

    def mark_batch_archived(self, rid, session, tid, epoch):
        """Record either successful archive outcome in the caller's archive transaction."""
        self.db.execute("""UPDATE worker_batch_slots SET archive_handled=1
                           WHERE round_id=? AND session=? AND task_id=? AND epoch=?""", (rid, session, tid, epoch))

    def session_state(self, rid, session):
        """Read the latest assignment, progress and ownership in one SQLite snapshot."""
        identity(session)
        self.active(rid)
        row = self.db.execute("""
            WITH bindings AS (
                SELECT slot, task_id, epoch, archive_handled, stop_reason FROM worker_batch_slots
                WHERE round_id=:rid AND session=:session
                UNION ALL
                SELECT 1, b.task_id,
                       (SELECT json_extract(detail,'$.epoch') FROM events
                        WHERE round_id=b.round_id AND actor=b.session AND entity=b.task_id AND action='claim'
                        ORDER BY seq DESC LIMIT 1), NULL, NULL
                FROM worker_bindings b WHERE b.round_id=:rid AND b.session=:session
            )
            SELECT b.*, t.epoch AS task_epoch, t.owner, t.status AS task_status, t.stage, t.lease,
                   json_array_length(t.scope,'$.pages') AS pages,
                   (SELECT count(*) FROM outputs o WHERE o.task_id=t.id) AS saved_pages
            FROM bindings b LEFT JOIN tasks t ON t.id=b.task_id ORDER BY b.slot DESC LIMIT 1
        """, {"rid": rid, "session": session}).fetchone()
        result = {"round_id": rid, "session": session, "has_active_lease": False}
        if row is None:
            return {**result, "status": "not_started"}
        result["slot"] = row["slot"]
        if row["stop_reason"]:
            return {**result, "status": "empty" if row["slot"] == 1 else "batch_complete",
                    "reason": row["stop_reason"]}

        epoch = row["epoch"]
        result.update(task_id=row["task_id"], epoch=epoch)
        released = self._continued_slot_state(rid, session, row)
        if released is not None:
            if self._retirement(rid, session):
                return {**released, "status": "retired", "continue_session": False}
            return released
        if row["task_epoch"] != epoch or row["owner"] not in (None, session):
            return {**result, "status": "fenced"}
        result.update(task_status=row["task_status"],
                      stage=row["stage"], saved_pages=row["saved_pages"],
                      remaining_pages=row["pages"] - row["saved_pages"],
                      archive_handled=None if row["archive_handled"] is None else bool(row["archive_handled"]))
        if row["owner"] is None:
            status = "released"
        elif row["task_status"] == "submitted":
            status = "submitted"
        else:
            result["lease_until"] = row["lease"]
            result["has_active_lease"] = row["task_status"] in ("claimed", "running") and row["lease"] > self.clock()
            status = "active_lease" if result["has_active_lease"] else "expired"
        return {**result, "status": status}

    def owned_task(self, rid, tid, session, epoch):
        self.active(rid)
        t = self.db.execute("SELECT * FROM tasks WHERE id=? AND round_id=?", (tid, rid)).fetchone()
        require(t is not None and t["owner"] == session and t["epoch"] == epoch
                and t["status"] in ("claimed","running") and t["lease"] > self.clock(), "worker fenced")
        return t

    def heartbeat(self, rid, tid, session, epoch, stage="working"):
        with self.tx():
            self.owned_task(rid, tid, session, epoch)
            self.db.execute("UPDATE tasks SET status='running',lease=?,stage=? WHERE id=?",
                            (self.clock()+LEASE, stage, tid))
            self.event(rid, session, "heartbeat", tid, {"stage": stage})

    def release(self, rid, tid, session, epoch, reason, unavailable=False, review_pages=(), *, continue_session=False):
        require(isinstance(reason, str) and reason.strip(), "reason required")
        page_list = page_pairs(review_pages)
        require(not (unavailable and page_list), "resource failure and page review are separate dispositions")
        disposition = "review_required" if page_list else "released"
        receipt = {"status": disposition, "task_id": tid, "epoch": epoch,
                   "resource_unavailable": unavailable, "review_pages": page_list}
        if continue_session:
            receipt["continue_session"] = True
        detail = {**receipt, "reason": reason}
        with self.tx():
            self.active(rid)
            self.assert_session_open(rid, session)
            previous = self._recorded_release(rid, tid, session, epoch)
            if previous:
                previous.pop("progress", None)
                require(previous == detail, "release replay conflicts with recorded disposition")
                return receipt
            t = self.owned_task(rid, tid, session, epoch)
            if continue_session:
                require(self._continuous_session(rid, session), "continued release requires a claim-next session")
            if page_list:
                verified = self.db.execute(
                    """SELECT 1 FROM events WHERE round_id=? AND entity=? AND actor=?
                       AND action='worker_resource_verified' AND json_extract(detail,'$.epoch')=? LIMIT 1""",
                    (rid, tid, session, epoch)
                ).fetchone()
                require(verified, "independent resource verification required before page review")
                pending = self.detail(t)["remaining"]
                require(all(p in pending for p in page_list), "review pages must be outstanding in this task")
            status = "review_required" if page_list else "ready"
            stage = "resource_unavailable" if unavailable else disposition
            if continue_session:
                saved = self.db.execute("SELECT count(*) FROM outputs WHERE task_id=?", (tid,)).fetchone()[0]
                detail["progress"] = {"task_status": status, "stage": stage, "saved_pages": saved,
                                      "remaining_pages": len(load(t["scope"])["pages"]) - saved,
                                      "inherited_pages": self._claim_baseline(rid, tid, session, epoch)}
            self.db.execute("UPDATE tasks SET status=?,owner=NULL,lease=0,stage=?,reason=? WHERE id=?",
                            (status, stage, reason, tid))
            self.event(rid, session, "release", tid, detail)
            return receipt

    def hold_released_for_review(self, rid, tid, expected_coordinator, epoch, expected_release_seq,
                                 expected_saved, review_pages, reason):
        """Operator migration: attach a review to a verified, still-unclaimed historical release."""
        identity(expected_coordinator)
        saved = page_pairs(expected_saved)
        pages = page_pairs(review_pages)
        require(pages and isinstance(reason, str) and reason.strip(), "review pages and reason required")
        with self.tx():
            self.active(rid)
            t = self.db.execute(
                """SELECT t.*,a.owner AS coordinator FROM tasks t JOIN authors a
                   ON a.round_id=t.round_id AND a.author_id=t.author_id WHERE t.round_id=? AND t.id=?""",
                (rid, tid)
            ).fetchone()
            require(t and t["coordinator"] == expected_coordinator, "author coordinator session required")
            require(t["epoch"] == epoch and t["owner"] is None and t["lease"] == 0,
                    "release epoch changed or task is owned")
            old = self.db.execute(
                """SELECT seq,actor,detail FROM events WHERE round_id=? AND entity=? AND action='release'
                   ORDER BY seq DESC LIMIT 1""", (rid, tid)
            ).fetchone()
            require(old and old["seq"] == expected_release_seq, "latest release receipt changed")
            source = load(old["detail"])
            require(source.get("epoch", epoch) == epoch and not source.get("resource_unavailable")
                    and not source.get("review_pages"), "source is not an ordinary release")
            verified = self.db.execute(
                """SELECT 1 FROM events WHERE round_id=? AND entity=? AND actor=?
                   AND action='worker_resource_verified' AND json_extract(detail,'$.epoch')=? AND seq<? LIMIT 1""",
                (rid, tid, old["actor"], epoch, expected_release_seq)
            ).fetchone()
            require(verified, "source worker did not verify resources in this epoch before release")
            task = self.detail(t)
            require(task["completed"] == saved, "saved page set changed")
            require(all(p in task["remaining"] for p in pages), "review pages must be outstanding in this task")
            receipt = {"status": "review_required", "task_id": tid, "epoch": epoch, "review_pages": pages,
                       "reason": reason, "source_release_seq": expected_release_seq, "source_worker": old["actor"],
                       "expected_saved": saved, "coordinator": expected_coordinator}
            if t["status"] == "review_required":
                prior = self.db.execute(
                    """SELECT detail FROM events WHERE round_id=? AND entity=? AND action='review_import'
                       AND json_extract(detail,'$.source_release_seq')=?""", (rid, tid, expected_release_seq)
                ).fetchone()
                require(prior and load(prior[0]) == receipt, "existing review differs from requested import")
                return receipt
            require(t["status"] == "ready" and t["stage"] == "released" and t["reason"] == source.get("reason"),
                    "task is no longer at the recorded ordinary release")
            self.db.execute("UPDATE tasks SET status='review_required',stage='review_required',reason=? WHERE id=?",
                            (reason, tid))
            self.event(rid, "operator", "review_import", tid, receipt)
            return receipt

    def review_queue(self, rid):
        self.active(rid)
        tasks = []
        for row in self.db.execute(
            """SELECT t.*, json_extract(e.detail,'$.review_pages') AS review_pages,
                      json_extract(e.detail,'$.reason') AS review_reason
               FROM tasks t LEFT JOIN events e ON e.entity=t.id AND e.round_id=t.round_id
                    AND e.action IN ('release','review_import') AND json_extract(e.detail,'$.epoch')=t.epoch
                    AND json_array_length(e.detail,'$.review_pages')>0
               WHERE t.round_id=? AND t.status IN ('review_required','review_excluded')
               ORDER BY t.author_id,t.id""", (rid,)
        ):
            require(row["review_pages"], "review page evidence missing")
            review = load(row["review_pages"])
            pending = {tuple(p) for p in self.detail(row)["remaining"]}
            other = sorted(pending - {tuple(p) for p in review})
            tasks.append({"task_id": row["id"], "author_id": row["author_id"], "epoch": row["epoch"],
                          "status": row["status"], "reason": row["review_reason"], "review_pages": review,
                          "resolution_reason": row["reason"] if row["status"] == "review_excluded" else None,
                          "remaining_pages": len(pending), "saved_pages": len(load(row["scope"])["pages"]) - len(pending),
                          "other_pending_pages": [list(p) for p in other]})
        return {"round_id": rid, "tasks": tasks}

    def resolve_review(self, rid, tid, session, epoch, decision, reason):
        identity(session)
        require(decision in ("clear", "exclude"), "invalid review decision")
        require(isinstance(reason, str) and reason.strip(), "review decision reason required")
        result = {"task_id": tid, "epoch": epoch, "decision": decision,
                  "status": "ready" if decision == "clear" else "review_excluded"}
        detail = {**result, "reason": reason}
        with self.tx():
            self.active(rid)
            self.assert_session_open(rid, session)
            row = self.db.execute(
                """SELECT t.status,t.epoch,t.owner,t.lease,a.owner AS coordinator FROM tasks t
                   JOIN authors a ON a.author_id=t.author_id AND a.round_id=t.round_id
                   WHERE t.id=? AND t.round_id=?""", (tid, rid)
            ).fetchone()
            require(row and row["coordinator"] == session, "author coordinator session required")
            require(row["epoch"] == epoch and row["owner"] is None and row["lease"] == 0,
                    "review epoch changed or task is owned")
            previous = self.db.execute(
                """SELECT detail FROM events WHERE round_id=? AND entity=? AND action='review_resolved'
                   AND json_extract(detail,'$.epoch')=? ORDER BY seq DESC LIMIT 1""", (rid, tid, epoch)
            ).fetchone()
            if previous:
                require(load(previous[0]) == detail, "review decision conflicts with recorded disposition")
                return result
            require(row["status"] == "review_required", "task is not awaiting review")
            stage = "review_cleared" if decision == "clear" else "review_excluded"
            self.db.execute("UPDATE tasks SET status=?,stage=?,reason=? WHERE id=?",
                            (result["status"], stage, reason, tid))
            self.event(rid, session, "review_resolved", tid, detail)
            return result

    def save(self, rid, tid, session, epoch, records, complete=False, report=None, *, validate_only=False):
        require(isinstance(records, list), "rows must be a list")
        require(complete or records, "empty checkpoint; use heartbeat to renew a lease")
        if complete:
            require(isinstance(report, str) and report.strip(), "complete submission requires report")
        # Serialize and validate input before obtaining the SQLite write lock.
        prepared = []
        seen = set()
        for bundle in records:
            require(isinstance(bundle, dict) and set(bundle) == set(OUTPUT_NAMES), "three output records required")
            r,n,z = (bundle[name] for name in OUTPUT_NAMES)
            k = key(r)
            require(k == key(n) == key(z) and k not in seen, "duplicate or mismatched output keys")
            seen.add(k)
            require(r.get("schema_version") == "1.2" and r.get("vocabulary_version") == VOCAB,
                    "annotation contract or vocab mismatch")
            require(isinstance(r.get("caption"), str) and r["caption"].strip()
                    and isinstance(r.get("caption_zh"), str) and r["caption_zh"].strip()
                    and isinstance(r.get("characters"), dict) and isinstance(r.get("watermark"), dict),
                    "missing V1.2 required fields")
            require(isinstance(n.get("normalized_tags"), list) and all(isinstance(x, str) for x in n["normalized_tags"]),
                    "invalid normalized tags")
            require(isinstance(z.get("search_tags_zh"), list), "missing Chinese tags")
            require(isinstance(r.get("image_sha256"), str) and HEX.fullmatch(r["image_sha256"]), "invalid image hash")
            for caption in (r["caption"], r["caption_zh"]):
                for ref in re.findall(r"\[([a-zA-Z0-9_]+)\|[^\]]+\]", caption):
                    require(ref in r["characters"] and r["characters"][ref].get("canonical_tag"),
                            "dangling character reference")
            prepared.append((k, r, tuple(obj(bundle[name]) for name in OUTPUT_NAMES)))
        with self.tx():
            self.active(rid)
            t = self.db.execute("SELECT * FROM tasks WHERE id=? AND round_id=?", (tid, rid)).fetchone()
            require(t is not None, "unknown task")
            # Exact retries of a completed transaction remain idempotent.
            if t["status"] == "submitted" and t["owner"] == session and t["epoch"] == epoch:
                if complete:
                    require(t["report"] == report, "submitted report conflict")
                for k, r, values in prepared:
                    old = self.db.execute("SELECT refined,normalized,search_zh FROM outputs WHERE task_id=? AND work_id=? AND page=?",
                                          (tid,*k)).fetchone()
                    require(old is not None and tuple(old) == values, "submitted output conflict")
                return {"status":"validated","already_submitted":True,"completed":self.detail(t)["completed"],
                        "remaining":[]} if validate_only else self.detail(t)
            t = self.owned_task(rid, tid, session, epoch)
            scope = load(t["scope"]); expected = scope_keys(scope)
            added_pages = 0
            for k,r,values in prepared:
                require(k in expected and r.get("author_id") == t["author_id"], "outside task scope")
                v = self.db.execute("SELECT sha256 FROM verified_pages WHERE round_id=? AND work_id=? AND page=?",
                                    (rid,*k)).fetchone()
                require(v is not None and v[0] == r["image_sha256"], "verified image identity mismatch")
                old = self.db.execute("SELECT refined,normalized,search_zh FROM outputs WHERE task_id=? AND work_id=? AND page=?",
                                      (tid,*k)).fetchone()
                if old:
                    require(tuple(old) == values, "checkpoint conflict; no silent overwrite")
                else:
                    if not validate_only:
                        self.db.execute("INSERT INTO outputs VALUES(?,?,?,?,?,?)", (tid,*k,*values))
                    added_pages += 1
            if validate_only:
                actual={(x[0],x[1]) for x in self.db.execute(
                    "SELECT work_id,page FROM outputs WHERE task_id=?", (tid,))} | seen
                require(actual <= expected,"output scope corruption")
                if complete: require(actual == expected,"incomplete task cannot submit")
                return {"status":"validated","completed":[list(k) for k in sorted(actual)],
                        "remaining":[list(k) for k in sorted(expected-actual)]}
            if not complete and added_pages == 0:
                return self.detail(t)
            actual = {(x[0],x[1]) for x in self.db.execute("SELECT work_id,page FROM outputs WHERE task_id=?", (tid,))}
            require(actual <= expected, "output scope corruption")
            if complete:
                require(actual == expected, "incomplete task cannot submit")
                self.db.execute("UPDATE tasks SET status='submitted',lease=0,stage='submitted',report=? WHERE id=?",
                                (report,tid))
                tasks = self.task_rows(rid,t["author_id"])
                if all(x["status"]=="submitted" for x in tasks):
                    full = scope_keys({"pages":[{"work_id":w["work_id"],"page":p}
                             for w in load(self.db.execute("SELECT scope FROM authors WHERE round_id=? AND author_id=?",
                                                           (rid,t["author_id"])).fetchone()[0])["works"]
                             for p in w["page_numbers"]]})
                    got = {(x[0],x[1]) for x in self.db.execute(
                        "SELECT o.work_id,o.page FROM outputs o JOIN tasks t ON o.task_id=t.id WHERE t.round_id=? AND t.author_id=?",
                        (rid,t["author_id"]))}
                    require(full == got, "whole-author coverage mismatch")
                    self.db.execute("UPDATE authors SET status='complete' WHERE round_id=? AND author_id=?",(rid,t["author_id"]))
                    self.event(rid,session,"author_complete",t["author_id"],{"pages":len(full)})
            else:
                self.db.execute("UPDATE tasks SET status='running',lease=?,stage='checkpoint' WHERE id=?",
                                (self.clock()+LEASE,tid))
            self.event(rid,session,"submit" if complete else "checkpoint",tid,{"pages":len(actual)})
            return self.detail(self.db.execute("SELECT * FROM tasks WHERE id=?",(tid,)).fetchone())

    def status(self):
        rid = self.active_id()
        if rid is None:
            return {"version":VERSION,"status":"idle","retained_authors":self.db.execute("SELECT count(*) FROM retained").fetchone()[0]}
        counts = {}
        for table in ("authors","tasks"):
            counts[table] = {r[0]:r[1] for r in self.db.execute(
                f"SELECT status,count(*) FROM {table} WHERE round_id=? GROUP BY status",(rid,))}
        counts["saved_pages"] = self.db.execute(
            "SELECT count(*) FROM outputs o JOIN tasks t ON o.task_id=t.id WHERE t.round_id=?",(rid,)).fetchone()[0]
        counts["complete_author_pages"] = self.db.execute(
            """SELECT count(*) FROM outputs o JOIN tasks t ON o.task_id=t.id
               JOIN authors a ON a.round_id=t.round_id AND a.author_id=t.author_id
               WHERE t.round_id=? AND a.status IN ('complete','archived')""",(rid,)).fetchone()[0]
        return {"version":VERSION,"round_id":rid,**counts}

    def export_author(self, rid, aid):
        a=self.db.execute("SELECT * FROM authors WHERE round_id=? AND author_id=?",(rid,aid)).fetchone()
        require(a is not None and a["status"] in ("complete","archived"),"author not complete")
        tasks=self.task_rows(rid,aid)
        require(tasks and all(t["status"] == "submitted" and t["report"] for t in tasks),
                "author contains unsubmitted tasks or missing reports")
        records=list(self.db.execute(
            """SELECT o.* FROM outputs o JOIN tasks t ON o.task_id=t.id
               WHERE t.round_id=? AND t.author_id=? ORDER BY o.work_id,o.page""",(rid,aid)))
        expected={(w["work_id"],p) for w in load(a["scope"])["works"] for p in w["page_numbers"]}
        require(len(records)==len(expected) and {(r["work_id"],r["page"]) for r in records}==expected,
                "author export coverage mismatch")
        return {name+".jsonl":"".join(row[name]+"\n" for row in records) for name in OUTPUT_NAMES} | {
            "checkpoint.json":obj({"completed_pages":len(records),"remaining_pages":0,"complete_author":True})+"\n",
            "report.md":"\n\n".join(t["report"] for t in tasks)+"\n"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,default=DB)
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("bootstrap");sub.add_parser("status")
    retire = sub.add_parser("retire-sessions", help="operator retirement of explicitly named round sessions")
    retire.add_argument("--round", required=True)
    retire.add_argument("--worker", action="append", default=[])
    retire.add_argument("--coordinator", action="append", default=[])
    a=p.parse_args()
    c=Core(a.db)
    try:
        if a.action == "retire-sessions":
            result = c.retire_sessions(a.round, a.worker, a.coordinator)
        else:
            result=c.bootstrap() if a.action=="bootstrap" else c.status()
        print(obj(result))
    finally:
        c.close()

if __name__=="__main__":
    try:
        main()
    except (ProtocolError,sqlite3.Error,ValueError) as e:
        print(obj({"status":"error","error":str(e)}),file=sys.stderr)
        sys.exit(1)
