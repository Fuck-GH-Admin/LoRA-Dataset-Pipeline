# Shared Task Registry

These small JSON files coordinate all Coordinator and Worker sessions. They are shared through GitHub and updated with optimistic concurrency control: every update must use the latest file SHA. On a stale-SHA/409 conflict, re-fetch, re-check, and retry; never overwrite another session's update.

## Files

- `active-scope-index.json`: Coordinator-only reservations for queued/claimed/running/blocked tasks. This is the cross-Coordinator conflict gate.
- `retrieval-queue.json`: FIFO gate for Quark Package retrieval. Default `capacity=1`; Coordinator may raise it only when runner/network capacity has been verified.
- `package-cache.json`: verified short-lived GitHub Artifact references, keyed by Package ID and pinned to the Manifest archive SHA-256.

## Rules

- Coordinators create a task record in `tasks/claims/<task_id>.json` with `status=draft`, reserve its conflict keys in `active-scope-index.json` using the latest SHA, then change the task record to `status=queued`. Workers must ignore draft tasks.
- Multiple Coordinators are safe only when every one uses the same active-scope index and compare-and-swap update procedure. If CAS cannot be used, only one Coordinator may allocate at a time.
- Workers claim a queued task by changing that same task JSON from `queued` to `claimed`, filling `worker_session_id`, `worker_declaration`, `claimed_at`, and lease in one update using the current file SHA. Only one competing Worker can win. A stale-SHA conflict means another Worker won; re-read and claim a different queued task.
- The Coordinator releases an active-scope reservation only after it verifies completion, or explicitly releases/cancels the task. Blocked tasks keep their reservation.
- Retrieval requests are appended to `retrieval-queue.json` with a CAS update; waiting requests include `started_at: null`, which is filled when promoted to active. When `active.length < capacity`, any Worker/Coordinator checking the queue may CAS-promote the lowest-ticket waiting request into active; only the Worker named by that active request may retrieve. After successful retrieval and SHA verification, record the Artifact reference in the task result and `package-cache.json` (using CAS), then remove the active request using the latest SHA.
- Expired leases are review signals, not automatic permission to steal a task or retrieval slot.

See `docs/TASK_REGISTRY_SPEC_V1.md` for the complete protocol.
