"""Optional, replayable Worker composites. Keep individual CLI operations available.

Only the original Worker primitives mutate business state. No network or image
decode is performed inside an outer SQLite transaction.
"""
from __future__ import annotations

import sqlite3
import time
import uuid

import worker_v2_cli as worker
import worker_cache_chat as chat
from coordination_v2 import ProtocolError, LEASE, require


class Operation:
    """Persist an attempt start and a compact outcome; never store inputs or captions."""
    def __init__(self, c, rid, session, name, context, compact=False):
        self.c, self.rid, self.session = c, rid, session
        self.name, self.context = name, context
        self.id = uuid.uuid4().hex
        self.steps = []
        self.warnings = []
        self.compact = compact

    def state(self):
        with self.c.snapshot():
            return self.c.session_state(self.rid, self.session)

    def event(self, action, detail):
        # Audit failure must not turn an already committed business step into a retry.
        try:
            with self.c.tx():
                self.c.active(self.rid)
                self.c.event(self.rid, self.session, action, self.session,
                             {"operation_id": self.id, "operation": self.name,
                              "context": self.context, **detail})
        except (sqlite3.Error, ProtocolError) as exc:
            self.warnings.append({"audit_event": action, "error_type": type(exc).__name__})

    def step(self, name, fn, summarize=None):
        start = time.perf_counter()
        try:
            result = fn()
        except Exception as exc:
            self.steps.append({"step": name, "status": "error", "error_type": type(exc).__name__,
                               "ms": round((time.perf_counter()-start)*1000, 3)})
            raise
        receipt = {"step": name, "status": "ok", "ms": round((time.perf_counter()-start)*1000, 3)}
        if summarize:
            receipt["receipt"] = summarize(result)
        self.steps.append(receipt)
        return result

    def run(self, fn):
        self.c.active(self.rid)
        self.c.assert_session_open(self.rid, self.session)
        before = self.state()
        start = time.perf_counter()
        self.event("worker_operation_started", {"before": audit_state(before)})
        error = None
        result = None
        try:
            result = fn(self)
        except Exception as exc:
            error = exc
        try:
            after = self.state()
        except (sqlite3.Error, ProtocolError) as exc:
            after = None
            self.warnings.append({"audit_event": "session_state", "error_type": type(exc).__name__})
        outcome = {"operation_id": self.id, "operation": self.name,
                   "status": "partial_error" if error else "ok",
                   "elapsed_ms": round((time.perf_counter()-start)*1000, 3),
                   "before": before, "after": after, "steps": self.steps}
        if error:
            outcome["error_type"] = type(error).__name__
        self.event("worker_operation_finished",
                   {**{k: v for k, v in outcome.items() if k not in ("operation_id", "operation", "before", "after", "steps")},
                    "before": audit_state(before), "after": audit_state(after),
                    "steps": [{**step, **({"receipt": audit_state(step["receipt"])} if "receipt" in step else {})}
                              for step in self.steps]})
        response = {**outcome, "result": result, "audit_warnings": self.warnings,
                    "continuation": continuation(after)}
        if error:
            # Diagnostic text is returned only to the caller, not persisted in audit.
            response["error"] = str(error)[:1000]
        if self.compact:
            # Keep durable cursor and actual task inputs; omit duplicate diagnostic envelopes.
            response.pop("before",None)
            response.pop("steps",None)
        return response


def audit_state(result):
    if result is None:
        return None
    fields = ("id", "round_id", "session", "task_id", "author_id", "epoch", "slot", "status",
              "task_status", "stage", "has_active_lease", "lease_until", "archive_handled",
              "saved_pages", "remaining_pages", "completed", "remaining", "inherited_pages",
              "continue_session", "commit", "pages", "job_id", "verification_method", "scope_pages")
    out = {k: result[k] for k in fields if k in result}
    if result.get("reason") in ("no_claimable_task", "session_capacity", "target_reached", "standalone"):
        out["reason"] = result["reason"]
    return out


def summary(result):
    fields = ("id", "task_id", "author_id", "epoch", "slot", "status", "reason", "stage",
              "inherited_pages", "continue_session", "commit", "pages", "job_id",
              "verification_method", "scope_pages")
    return {k: result[k] for k in fields if k in result}


def progress(result):
    return {**summary(result), "completed": len(result["completed"]), "remaining": len(result["remaining"])}


def continuation(state):
    """Derive the next executable step from the durable server cursor."""
    if state is None:
        return {"action":"inspect_session"}
    status=state["status"]
    identity={k:state[k] for k in ("round_id","session","slot","task_id","epoch") if k in state}
    if state.get("reason")=="no_claimable_task" and status in ("empty","batch_complete"):
        return {**identity,"action":"stop","reason":"no_claimable_task"}
    if status=="not_started":
        return {**identity,"action":"prepare_next","slot":1}
    if (status=="submitted" and state.get("archive_handled")) or (
            status=="released" and state.get("continue_session")):
        return {**identity,"action":"prepare_next","slot":state["slot"]+1}
    if status=="submitted":
        return {**identity,"action":"finish_submitted"}
    if status=="active_lease":
        return {**identity,"action":"resume_task"}
    return {**identity,"action":"interrupted","reason":status}


def resume_session(op, source, include_inputs=True):
    state=op.state()
    cursor=continuation(state)
    action=cursor["action"]
    if action=="prepare_next":
        return claim_prepare(op,cursor["slot"],source,include_inputs)
    if action=="resume_task":
        return prepare(op,cursor["task_id"],cursor["epoch"],include_inputs=include_inputs)
    if action=="finish_submitted":
        return finish_current(op,cursor["task_id"],cursor["epoch"],submitted=True)
    if action=="stop":
        return {"status":state["status"],"claim":{"status":state["status"],"reason":"no_claimable_task",
                "slot":state["slot"]},"next_action":"stop"}
    return {"status":"interrupted","reason":cursor.get("reason","unknown"),"next_action":"inspect_session"}


def assert_latest(c, rid, session, slot):
    # Existing claim-next allows historical replay. Composites must not prepare a stale slot.
    with c.snapshot():
        c.active(rid)
        c.assert_session_open(rid, session)
        row = c.db.execute("""SELECT slot FROM worker_batch_slots WHERE round_id=? AND session=?
                              ORDER BY slot DESC LIMIT 1""", (rid, session)).fetchone()
    require(slot == 1 if row is None else row["slot"] <= slot <= row["slot"] + 1,
            "use latest slot or its immediate successor; query session-state")


def claim_prepare(op, slot, source, include_inputs=True):
    c, rid, session = op.c, op.rid, op.session
    assert_latest(c, rid, session, slot)
    claim = op.step("claim_next", lambda: worker.claim_next(c, rid, session, slot, source != "artifact",
                             include_artifacts=source != "server-cache"), summary)
    if "id" not in claim:
        return {"status": claim["status"], "claim": claim, "next_action": "stop" if
                claim.get("reason") == "no_claimable_task" else "inspect_session"}
    return prepare(op, claim["id"], claim["epoch"], include_inputs=include_inputs, claim=claim)


def prepare(op, tid, epoch, *, include_inputs=True, claim=None):
    c, rid, session = op.c, op.rid, op.session
    args = c, rid, tid, session, epoch
    resumed = op.step("resume", lambda: worker.resume(*args, keys_only=True), progress)
    if resumed["status"] == "submitted":
        return {"status": "submitted", "resume": resumed,
                "claim": summary(claim or resumed), "next_action": "archive"}
    # Validate scope and delivery source with the original plan function.
    plan = op.step("plan", lambda: worker.plan(*args))
    data = op.step("inputs", lambda: worker.inputs(*args)) if include_inputs else None
    cache_only = bool(plan["packages"]) and all(x["mode"] == "server_cache" for x in plan["packages"])
    already_verified = worker.has_verification(*args)
    verification = None
    if already_verified:
        verification = {"status": "resource_verified", "task_id": tid, "epoch": epoch,
                        "reused": True}
    elif cache_only:
        verification = op.step("verify_cache", lambda: chat.verify_lease(*args), summary)
    def advance(expected, stage):
        # Read, fence and transition together: do not regress a concurrently advanced stage.
        with c.tx():
            c.assert_session_open(rid, session)
            current = c.owned_task(rid, tid, session, epoch)
            if current["stage"] != expected:
                return {"status": "unchanged", "stage": current["stage"]}
            c.db.execute("UPDATE tasks SET status='running',lease=?,stage=? WHERE id=?",
                         (c.clock()+LEASE, stage, tid))
            c.event(rid, session, "heartbeat", tid, {"stage": stage})
            return {"status": "running", "stage": stage}
    if verification is not None:
        op.step("visual_heartbeat", lambda: advance("resource_verified", "visual_refinement"), summary)
    else:
        # Client must retrieve and independently verify Artifact/mixed resources.
        op.step("download_heartbeat", lambda: advance("claimed", "resource_download"), summary)
    # Return fresh keys and stage, not the pre-verification claim snapshot.
    resumed = op.step("progress", lambda: worker.resume(*args, keys_only=True), progress)
    return {"status": "prepared" if verification is not None else "needs_client_verification",
            "claim": summary(claim or resumed), "resume": resumed, "plan": plan, "inputs": data,
            "verification": verification, "next_action": ("observe_remaining" if resumed["remaining"] else "finish_current")
                            if verification is not None else "verify_client"}


def ack_jobs(op, tid, epoch, jobs):
    for job in jobs:
        require(isinstance(job, str) and len(job) == 32 and all(x in "0123456789abcdef" for x in job),
                "invalid native view job ID")
    require(len(jobs) == len(set(jobs)) and len(jobs) <= 128, "duplicate or excessive view jobs")
    return [op.step("ack_view", lambda job=job: chat.ack_view(op.c, op.rid, tid, op.session, epoch, job), summary)
            for job in jobs]


def save(op, tid, epoch, payload, *, complete=False, jobs=()):
    require(isinstance(payload, dict), "annotation payload must be an object")
    # Validate job identifiers before saving; actual cleanup remains after a committed save.
    require(len(jobs) <= 128 and len(set(jobs)) == len(jobs)
            and all(isinstance(j, str) and len(j) == 32 and all(x in "0123456789abcdef" for x in j) for j in jobs),
            "invalid native view jobs")
    saved = op.step("submit" if complete else "checkpoint",
                    lambda: worker.checkpoint(op.c, op.rid, tid, op.session, epoch, payload, complete), progress)
    acks = ack_jobs(op, tid, epoch, jobs)
    return {"status": saved["status"], "save": saved, "acks": acks,
            "next_action": "archive" if saved["status"] == "submitted" else "observe_remaining"}


def validate_current_slot(op, tid, epoch):
    c, rid, session = op.c, op.rid, op.session
    with c.snapshot():
        c.active(rid)
        c.assert_session_open(rid, session)
        require(c._continuous_session(rid, session),
                "finish-current requires continuous claim-next session")
        row = c.db.execute("""SELECT slot,task_id,epoch FROM worker_batch_slots
                              WHERE round_id=? AND session=? ORDER BY slot DESC LIMIT 1""",
                           (rid, session)).fetchone()
        require(row is not None and row["task_id"] == tid and row["epoch"] == epoch,
                "current slot/task/epoch mismatch; query session-state")
    return row["slot"]


def finalize_current(op, tid, epoch, payload=None, *, submitted=False, jobs=()):
    c, rid, session = op.c, op.rid, op.session
    require(submitted == (payload is None), "use payload or --submitted, not both")
    if submitted:
        current = op.step("confirm_submission",
                          lambda: worker.resume(c, rid, tid, session, epoch, keys_only=True), progress)
        require(current["status"] == "submitted",
                "--submitted requires an actual completed submission")
        saved = {"status": "submitted", "save": current,
                 "acks": ack_jobs(op, tid, epoch, jobs)}
    else:
        saved = save(op, tid, epoch, payload, complete=True, jobs=jobs)
    archived = op.step("archive", lambda: worker.archive(c, rid, tid, session, epoch), summary)
    require(archived["status"] in ("archived", "submitted_waiting_for_full_author"),
            "archive not confirmed; do not claim another task")
    return saved, archived


def finish_current(op, tid, epoch, payload=None, *, submitted=False, jobs=()):
    """Submit and archive only the current slot; never preclaim the next task."""
    validate_current_slot(op, tid, epoch)
    saved, archived = finalize_current(op, tid, epoch, payload,
                                       submitted=submitted, jobs=jobs)
    return {"status": archived["status"], "previous": saved, "archive": archived,
            "next_action": "claim_next"}


def finish_next(op, tid, epoch, next_slot, source, payload=None, *, submitted=False, jobs=(), include_inputs=True):
    c, rid, session = op.c, op.rid, op.session
    require(type(next_slot) is int and next_slot >= 2, "next slot must follow current slot")
    with c.snapshot():
        c.active(rid)
        c.assert_session_open(rid, session)
        require(c._continuous_session(rid, session), "finish-next requires continuous claim-next session")
        previous = c.db.execute("""SELECT task_id,epoch FROM worker_batch_slots
                                    WHERE round_id=? AND session=? AND slot=?""",
                                (rid, session, next_slot - 1)).fetchone()
        latest = c.db.execute("""SELECT max(slot) FROM worker_batch_slots WHERE round_id=? AND session=?""",
                              (rid, session)).fetchone()[0]
        require(previous is not None and previous["task_id"] == tid and previous["epoch"] == epoch,
                "previous slot/task/epoch mismatch")
        require(latest in (next_slot-1, next_slot), "stale finish-next; query session-state")
    saved, archived = finalize_current(op, tid, epoch, payload,
                                       submitted=submitted, jobs=jobs)
    nxt = claim_prepare(op, next_slot, source, include_inputs)
    return {"status": nxt["status"], "previous": saved, "archive": archived, "next": nxt,
            "next_action": nxt.get("next_action")}

def add_parsers(sub):
    def common(q):
        q.add_argument("--round", required=True)
        q.add_argument("--session", required=True)
        q.add_argument("--compact",action="store_true",help="omit duplicate operation diagnostics, retain result and continuation")
    def assigned(q):
        common(q)
        q.add_argument("--task", required=True)
        q.add_argument("--epoch", type=int, required=True)
    def sources(q):
        worker.source_option(q)
        q.add_argument("--no-inputs", action="store_true", help="omit raw inputs; read scoped inputs separately")
    q = sub.add_parser("resume-session", help="derive the next action from durable server state; no caller slot required")
    common(q); sources(q)
    q = sub.add_parser("validate-page", help="validate exact output payload without saving or renewing a lease")
    assigned(q); q.add_argument("--submit",action="store_true")
    q = sub.add_parser("prepare-next", help="claim/replay one slot, load keys/plan/inputs, verify cache-only assignment")
    common(q); sources(q); q.add_argument("--slot", type=int, required=True)
    q = sub.add_parser("prepare-task", help="resume/prepare a specifically owned task without another claim")
    assigned(q); q.add_argument("--no-inputs", action="store_true")
    q = sub.add_parser("save-page", help="save new records, optionally submit, then acknowledge native view jobs")
    assigned(q); q.add_argument("--submit", action="store_true")
    q.add_argument("--view-job", action="append", default=[])
    q = sub.add_parser("finish-current", help="submit or confirm submitted and archive only the current task")
    assigned(q)
    q.add_argument("--submitted", action="store_true", help="already submitted; do not read stdin or rewrite records")
    q.add_argument("--view-job", action="append", default=[])
    q = sub.add_parser("finish-next", help="legacy composite: archive current, then claim/prepare next slot")
    assigned(q); sources(q); q.add_argument("--next-slot", type=int, required=True)
    q.add_argument("--submitted", action="store_true", help="already submitted; do not read stdin or rewrite records")
    q.add_argument("--view-job", action="append", default=[])


COMMANDS = ("resume-session", "validate-page", "prepare-next", "prepare-task", "save-page", "finish-current", "finish-next")


def dispatch(c, a):
    context = {k: getattr(a, k) for k in ("task", "epoch", "slot", "next_slot", "source", "submitted", "submit")
               if hasattr(a, k)}
    if hasattr(a, "view_job"):
        context["view_jobs"] = a.view_job
    op = Operation(c, a.round, a.session, a.command, context,compact=getattr(a,"compact",False))
    if a.command == "resume-session":
        return op.run(lambda o: resume_session(o,a.source,not a.no_inputs))
    if a.command == "validate-page":
        return op.run(lambda o: worker.checkpoint(c,a.round,a.task,a.session,a.epoch,
                      worker.read_input(),a.submit,validate_only=True))
    if a.command == "prepare-next":
        return op.run(lambda o: claim_prepare(o, a.slot, a.source, not a.no_inputs))
    if a.command == "prepare-task":
        return op.run(lambda o: prepare(o, a.task, a.epoch, include_inputs=not a.no_inputs))
    if a.command == "save-page":
        return op.run(lambda o: save(o, a.task, a.epoch, worker.read_input(), complete=a.submit, jobs=a.view_job))
    if a.command == "finish-current":
        return op.run(lambda o: finish_current(o, a.task, a.epoch,
                      None if a.submitted else worker.read_input(), submitted=a.submitted,
                      jobs=a.view_job))
    return op.run(lambda o: finish_next(o, a.task, a.epoch, a.next_slot, a.source,
                  None if a.submitted else worker.read_input(), submitted=a.submitted,
                  jobs=a.view_job, include_inputs=not a.no_inputs))
