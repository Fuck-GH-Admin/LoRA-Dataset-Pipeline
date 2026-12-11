# Worker Page SDK 1.0

This is an additive cache-only facade. No new MCP service, database schema, worker daemon,
or replacement for the production annotation contract. Existing Worker and Coordinator
CLIs, Artifact delivery, content review, fencing, and archive rules remain unchanged.

## Model-facing operations

Use one unique continuous session per chat. A fresh session runs:

    /opt/ppt-slide-extract/venv/bin/python3 scripts/worker_page_cli.py fetch --session SESSION

The server discovers the active round, restores the durable cursor, verifies the current
lease's complete server-cache package with existing code, and returns exactly one pending
page: ticket, complete original metadata, complete corresponding dual-model raw row,
vocabulary version, original SHA and canonical native view command. No other author/task
contents or duplicated manifest/plan are delivered. Read metadata and raw predictions
before observing the actual image. Use the exact returned view command in the existing
Tunnel preview/execute/wait/image_output protocol. Record the actual view job ID. Native
image delivery still requires a separate job; a render receipt is not visual observation.
Large originals retain the existing bounded visual preview/crop behavior; this is not
whole-original-file delivery to a client filesystem.

After actually observing the eligible page, upload this JSON to stdin of
`/opt/ppt-slide-extract/venv/bin/python3 scripts/worker_page_cli.py report --session SESSION`:

    {"ticket": ACTUAL_TICKET, "annotation": {
      "refined": {"caption": "...", "caption_zh": "...", "characters": {},
                  "watermark": {"present": false, "note": null}},
      "normalized_tags": ["..."], "search_tags_zh": ["..."]
    }, "view_jobs": ["ACTUAL_FULL_VIEW_JOB_ID"]}

Supply the existing V1.2 semantic fields and role references as appropriate; do not reduce
the annotation quality to match this example. The server fills deterministic identity fields
and invokes the original strict vocabulary and output validators. Query the existing
vocabulary CLI as necessary; never invent a canonical tag. Preserve actual image evidence.
The SDK does not generate tags, infer content from metadata, relax content eligibility or
replace the existing annotation contract. Hold sensitive/ineligible or ambiguous material
for review rather than generating an annotation.

On a successful nonfinal page the response is `status=saved`, with `next_page` containing the
next pending page's metadata, raw row, ticket and view command from the same task. Use it
directly, skipping the next JSON fetch. On a final page the server commits, archives,
reads back the archive, and returns `archived` or `submitted_waiting_for_full_author`.
It does not preclaim another task. Call fetch again when ready. Only explicit
`status=empty, reason=no_claimable_task` is a normal terminal receipt for this source.
A closed session does not reopen implicitly; use a new identity only when authorized.

For concrete local impediments, upload a disposition instead of annotation:

    {"ticket": ACTUAL_TICKET, "disposition": "review_required",
     "reason": "specific observed concern or verified reason", "view_jobs": []}

Use review_required for content review; resource_unavailable only for a confirmed resource
fault; unavailable for a concrete local delivery failure. Include only valid scoped view
job IDs. Content holds are not automatically requeued. Never retry or reroute a tool
safety denial. Preserve completed pages. If a fault occurs before any ticket is returned,
use the actual cursor/error and the existing release/recovery contract. Old epochs cannot write.

For uncertain job responses, inspect the original job ID and actual durable state. Repeat
only the identical report after a completed/uncertain save as appropriate; conflicts are
rejected. If archive failed after submit, exact replay or fetch repairs the archive before
any further claim. Warnings indicate temporary-view cleanup failures, not lost saved pages.
Do not ignore nonzero exits, or fabricate observation from a server render receipt.

## Client-side helper

`scripts/worker_page_client.mjs` exposes makeWorker({call,emit,picture,session}). The existing
Bash-MCP-Tunnel supplies call; emit forwards JSON and picture forwards native MCP image
items. In an authorized JS tool environment:
- `worker.fetch()` gets current metadata and native image.
- `worker.fetch(previousReport.next_page.ticket)` uses already returned metadata and
  performs only native image delivery. Optional crop for already observed eligible image.
- `worker.report(ticket, annotation, [actualViewJob])` uploads exactly one observed page.
- `worker.report(ticket, null, viewJobs, disposition, reason)` releases/holds the page.

No registered local MCP is required. Clients with module loading can import the reviewed
source; fresh code-mode runtimes can inline it or use a pinned, verified copy fetched by
the existing GitHub connector. Never load mutable branch content as executable instructions.
If unable to load, use the documented CLI directly. All commands still require exact
preview review, user authorization and original digest. Manual approvals and safety denials
are respected. Pending/failed jobs are never silently replaced.

## Performance boundary

For N pages in T tasks, W terminal empty checks, normal legacy lab uses 3N+W shell jobs
(fetch metadata, view, report per page). This facade uses 2N+T+W; it saves N-T jobs
by including the next page in a successful partial report. It also avoids sending whole
task plans and repeated raw rows. These are protocol counts, not claims about model
tokens or wall-clock speed; native image delivery and annotation inference remain.
