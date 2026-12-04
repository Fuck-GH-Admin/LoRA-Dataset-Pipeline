# Atomic Worker Claim Locks

`tasks/claim-locks/<task_id>.json` is the unique per-task lock. The file path itself is the atomic mutex.

## Acquire

1. Worker verifies the current-round pointer is ready_for_workers and the task belongs to that active plan. Worker reads the current claim and verifies it is `queued` or `ready_to_resume`, has no active `worker_session_id`, has exactly one `scope.author_ids` entry, and has an active scope reservation.
2. Worker attempts to create the lock file using GitHub's create-file operation **without a SHA**:
   `tasks/claim-locks/<task_id>.json`.
3. The lock file contains `schema_version`, `task_id`, `owner_session_id`, `created_at`, `claim_sha_before_lock`, and exact page-key scope.
4. A successful create is the only claim-lock acquisition. A competing create of the same path must fail because the file already exists. The loser must not edit the lock, must not append a claim event, and must move to another eligible task.
5. After acquiring the lock, the owner re-fetches the claim and re-checks status, owner and scope. Only if it remains queued/ready_to_resume and unowned may the owner update the claim to claimed using the latest SHA.
6. If claim update conflicts, the owner re-fetches the claim. It may retry only if the lock still names this exact owner and the claim remains eligible and unowned. Otherwise it stops; it must never overwrite another worker's owner.

## Release

- Worker may release its own lock only after it has committed a checkpoint and successfully changed the claim to `ready_to_resume` with worker identity/lease cleared.
- On submission, keep the lock until Coordinator acceptance.
- Coordinator deletes the lock after acceptance/completion, cancellation, or after confirming a stale session and explicitly reassigning/cancelling the task.
- A Worker must never delete a lock owned by another session.
- A stale lock is not auto-stolen by another Worker. Coordinator must inspect it and resolve it.
- A lock is considered stale only after the owning Worker has had no valid heartbeat, checkpoint or result commit for 3 full hours. The Worker must heartbeat at least every 30 minutes; heartbeat updates the claim lease, not the immutable lock file.
- After the 3-hour timeout, Coordinator marks the claim `failed` with `failure_reason=worker_timeout_no_heartbeat_3h`, preserves all checkpoint/result data, clears worker ownership and removes the lock only if its owner matches the expired worker. Coordinator may then explicitly requeue the task as `ready_to_resume`.

## Recovery and safety

- A lock file is a unique create-only resource; never overwrite it with `update_file`.
- If a Worker sees a lock file owned by another session, it skips the task immediately; it does not wait.
- If a lock exists but the claim remains queued due an interrupted acquisition, only Coordinator may reconcile it.
- If a task is `submitted`, `completed`, `cancelled`, or `blocked`, Worker must not acquire it.
- The task lock complements the page-scope index; it does not replace page-key conflict checking.
- A verified create-race smoke test on 2026-12-04 confirmed that two simultaneous create attempts for the same path yielded exactly one success and one HTTP 422 conflict.

Before every result, heartbeat, checkpoint or claim write, verify the current round, reservation, exact scope and lock/claim ownership. Stop all writes after a reset, cancellation or ownership change; never recreate an obsolete task. This is a cooperative protocol, not a remote session kill mechanism.
