# Task Queue and Claims

`tasks/claims/<task_id>.json` is both the Coordinator's task assignment and the Worker's claim record.

## Coordinator

1. Create a task record from `../templates/claim.template.json` with `status=draft`, complete goal/scope/inputs/conflict keys, and no Worker identity.
2. Reserve all conflict keys in `../registry/active-scope-index.json` using the latest GitHub file SHA (CAS). Re-read and re-check after any SHA conflict.
3. Only after reservation succeeds, change the task record to `status=queued`. Workers ignore draft records.
4. Multiple Coordinators may publish tasks only through the same active-scope index. See `../../docs/RESOURCE_FIRST_COORDINATION_V1_2.md`.

## Worker

1. All Workers use the single shared prompt: `../../prompts/WORKER_SESSION_PROMPT.md`.
2. Find a queued task whose reservation exists in the active-scope index and whose `scope.author_ids` contains exactly one author.
3. In one update, change `queued` to `claimed` and fill `worker_session_id`, `worker_declaration`, `claimed_at`, lease, event and matching status tag.
4. Use the current task file SHA. A SHA conflict means another Worker may have won; re-read and choose another task. Never claim a cross-author task.
5. This atomic update is both the task claim and the Worker's declaration of its goal.

## States

`draft` -> `queued` -> `claimed` -> `running` -> `submitted` -> `completed`; after 3h without a valid Worker heartbeat/checkpoint/result commit, Coordinator marks the session `failed` (incomplete), preserves checkpoint/results, releases its owned lock, and may explicitly requeue as `ready_to_resume`.

Retrieval may pass through `waiting_retrieval` and `retrieving`. A task may become `blocked` or `failed`. Only the Coordinator releases the scope reservation and task lock after acceptance, cancellation or explicit reassignment.

## Validation

- Task JSON Schema: `../schemas/claim.schema.json`
- Active scope index: `../registry/active-scope-index.json`
- Atomic task locks: `../claim-locks/<task_id>.json`
- FIFO retrieval queue: `../registry/retrieval-queue.json`
- Complete protocol: `../../docs/RESOURCE_FIRST_COORDINATION_V1_2.md`

Do not create a task-specific Worker prompt. Do not create a task branch for ordinary retrieval/refinement work.


## Heartbeat and timeout

Worker heartbeat interval: at most 30 minutes. Each heartbeat appends `event=heartbeat`, updates `last_activity_at`, and sets `lease_expires_at=last_activity_at+3h`. Coordinator only marks a session `failed` after 3 full hours without any valid heartbeat/checkpoint/result commit and after checking GitHub commit history. Preserve partial outputs and checkpoint; explicitly transition to `ready_to_resume` before reassignment.
