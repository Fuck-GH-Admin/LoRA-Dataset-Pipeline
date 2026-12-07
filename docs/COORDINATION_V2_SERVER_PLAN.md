# V2.0 — server-local transactional coordination (development, not dispatchable yet)

## Scope and migration

V1.5 is closed at cb511a371cf71afa5362a1fbc3b5a77663b7e515. 17 complete authors / 97 pages are retained, verified against the original manifest and all three result files. No old lease, draft or partial task is imported. Independent visual quality acceptance remains outstanding. New ordinary static work excludes retained authors, R18/R18G and Ugoira; a mixed author must not be reported as a fully completed ordinary author if any required work was omitted.

The existing private server is the only added state host. Use the existing Bash-MCP-Tunnel; no new public port, service, token or central task distributor. Root project directory: /srv/lora-dataset-pipeline (mode 0700). Source snapshot, raw tagging run, original manifest and vocabulary are pinned. The SQLite vocabulary is verified by both compressed and uncompressed SHA-256 and integrity_check.

## State plane

scripts/coordination_v2.py implements a local SQLite/WAL protocol with a single active round, author reservations, immutable task scopes, separate coordinator and worker leases/epochs, idempotent reservation and claim, three-output page checkpoints, and author-level completion. Each mutating operation uses one brief BEGIN IMMEDIATE transaction; no network, package downloads or decoding inside the transaction. Worker claims only ready tasks or expired worker leases; no catalog scan by Workers. One session binds to one task. An expired worker cannot write after takeover. A task may contain about 60 pages without splitting a work; only the exact complete-author union can be exported. Partial tasks remain checkpoints, never retained submissions.

GitHub main is no longer the live state machine. The server writes final complete-author results in batched fast-forward commits and maintains the retained-author ledger. Archive must be retry-safe by immutable author/round identity and exact content digest; incomplete authors cannot appear in that ledger. The existing original data, dual-model rough tags and vocabulary contract remain unchanged.

## Resource and data plane to integrate before activation

1. Coordinator calls the deterministic reserve/preflight entrypoint; the server uses the pinned local source, exact original page keys, original metadata and both model records. Preflight only passes if all required ordinary static pages are present. Preflight checks ratings and actual dual-model statuses. Exclude a mixed ineligible author rather than silently omitting pages.
2. Reuse existing Quark GitHub Actions and immutable request IDs. Server submits a batch request only after preflight. Prefer one immutable retrieval request commit per batch, with bounded retry and serialized GitHub-only archival/dispatch writes; SQLite tasks and worker checkpoints do not share that lock. Correlate run IDs to exact immutable request commits; no duplicate Action on ambiguous dispatch. Keep existing manifest volume verification, no global download FIFO.
3. Trusted server verifier downloads Artifact bytes with gh, checks actual artifact SHA/size, existing recovery scripts, volume/archive SHA and CRC, exact page coverage, actual image decoding and raw image hashes. Work outside DB transactions; commit preflight/package/page evidence only after real checks. Only the verifier may insert evidence; Coordinator calls publish after all author scopes pass. Failed or incomplete resources cannot enter the queue. Resource paths are private, scoped and disposable after archival; no full 300 GB mirror. Disk-pressure checks must leave reserve space.
4. Worker obtains metadata/rough tags for its task and exact actual image bytes (GitHub artifact when transferable; server verified image access otherwise). A native MCP image may be a bounded-size preview; original bytes are preserved and full-resolution crops/tiles must be available if needed. The Worker must inspect the image, not infer a visual result from tags. Use server-local fixed Danbooru vocabulary via scripts/vocab/query.py for batch lookup; no per-worker release transfer.
5. Worker saves incremental three-record bundles for pages through the deterministic API; no GitHub state updates. Server validates scope, same work/page identities, verified image hash, contract and vocabulary; check actual normalized tag categories/aliases and role refs before production. Submission requires all task pages. Archive only full authors, and persist the archive commit/digest; retain artifacts or local verified resources until safe to reclaim.

## Readiness boundary

The current branch is the transactional core, not a production V2 release. Only bootstrap and status are exposed by its CLI. The trusted resource verifier, bounded image transfer, fixed-vocab validation, dispatch/archival integration and authenticated client commands must be wired and tested before enabling mutating production CLI commands. There is deliberately no active V2 round and no live Coordinator/Worker launch. The synthetic test injects fake evidence only in a temporary DB and does not demonstrate actual image tagging. A single real resource-to-result end-to-end test is required before 25 Workers are launched.

Run tests: python3 tests/test_coordination_v2.py
