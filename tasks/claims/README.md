# Task Queue and Claims

Authoritative records: tasks/claims/<task_id>.json. Use the current-round pointer and the Resource-First V1.3 coordination spec. No hard-coded historical rounds.

Coordinator creates draft claims using the template, prepares all inputs, reserves page conflict keys through SHA-CAS, changes claims to queued, and only then publishes the ready_for_workers pointer. Each visual claim contains exactly one author and complete assigned works; Packages are shared read-only inputs.

Worker selects one queued or ready_to_resume task in the active plan. First acquire the unique create-only lock in tasks/claim-locks; re-read the claim and update it with current SHA only if still unowned and eligible. Never overwrite another owner. Check the active round and ownership before every write.

Worker checkpoints at each work or at most five pages, heartbeats at most every 30 minutes, and submits results without releasing scope or lock. A voluntary yield commits progress, changes status to ready_to_resume and releases only the owner's lock. Coordinator verifies three full hours without activity before timeout, preserves partial results, and explicitly reassigns. Worker never enters historical FIFO states.

See ../schemas/claim.schema.json, ../templates/claim.template.json, ../claim-locks/README.md, ../registry/README.md, ../../docs/RESOURCE_FIRST_COORDINATION_V1_2.md.
