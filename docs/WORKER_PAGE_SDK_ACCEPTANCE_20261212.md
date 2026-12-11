# Page SDK deployment acceptance — 2026-12-12 (UTC+8)

Server implementation: d765aa8303660f01b451b83c0e22c48f2330a90b.
Client polling-budget correction: 155960854460791c390e10024532970eca4c704d.
Pinned server blob e71c5f3462348f820459b9031c6d43fb9162b3f1.
Pinned client blob 6a65b99df397e3eadc77a9212efda8feacbc62ce.

- Full offline regression before the client-only polling change: 157 Python tests;
  27 Node test entries passed (coordination protocol runner also reports 27 internal assertions).
  Targeted final client suite: 9/9; targeted server suite: 8/8.
- Deployment staging root /srv/lora-worker-page-stage-20261212, independent synthetic DB,
  original ZIPs, vocabulary and local bare Git. No fixture reports written to production.
  Five distinct concurrent claim identities. The current chat actually inspected all ten
  native images and supplied the bilingual labels. All 10/10 color/shape/background
  checks passed. 5/5 authors archived, 5/5 explicit empty receipts, 0 duplicate claims,
  0 active/expired leases, 0 failed business operations, 30 archived-file hashes passed.
  The 5 fetch, 10 view, 10 report Tunnel jobs all completed with zero exit; all ten
  temporary native outputs were released. Terminal confirmations were issued as a scoped
  batch. This was not five independent real Sol chats.
- The existing GitHub connector fetched the pinned client, the local orchestration
  environment loaded it, and the live Tunnel delivered an actual synthetic native image
  and accepted a real partial report returning next_page. The final bounded-poll client
  also replayed a live staging empty receipt. A five-full-workflow single invocation hit
  the host tool-call limit; recovered the five original completed fetch jobs without
  duplicate claim. Use one model-facing operation per invocation, not five workers in
  one invocation. The new six-poll bound returns original pending Job identity.
- Read-only production preflight: 5,828 candidate raw rows, zero missing registered
  originals, zero SHA mismatches, zero invalid dual-model statuses, quick_check ok,
  zero live Worker/Coordinator leases at the check.
- 50 pages / 25 tasks / 5 end checks: expected normal shell-job count changes from
  155 to 130 (16.1% fewer). In live staging, 5 within-task metadata fetches were omitted
  for ten pages. This is a verified control-plane reduction, not a measured model
  throughput or token-use gain. The 6,231-byte client is now loaded through a short
  immutable source bootstrap instead of repeated generation. Additional GitHub read
  per invocation and actual model observation remain.
- No schema migration, Coordinator changes, production label edits, new MCP/daemon,
  automatic session spawning or change to the Artifact path. Existing lease timeout
  and expired-task takeover semantics remain.
