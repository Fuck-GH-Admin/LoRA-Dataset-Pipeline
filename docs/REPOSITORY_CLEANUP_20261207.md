# 2026-12-07 repository cleanup

The server's authenticated GitHub CLI physically removed ten retired branches and twelve obsolete temporary Actions Artifacts (653,385,381 bytes). These deletions were previously unavailable through the connector. Before deleting, exact branch heads, absence of open PRs, closed V1.5 round and the retained ledger were checked.

Nine old branches pointed at 46d2c38f61badb7a78c846378dfb3fd516965400, an ancestor of main: feat/quark-package-export-action, feat/resource-first-worker-dispatch-v1-2, fix/hagi-volume-artifact-transfer, fix/retry-specific-quark-volume, results/ask-gpt-refine-v1.2-20261204, results/ray-gpt-refine-20261203, test/full-author-ask-v1.2-20261204, test/full-author-posuka-20261204, test/full-author-ray-20261204. The tenth, fix/coordination-v15-recovery, pointed at b930900aec149ded07b0b7cbd965bf01890ae4ff. Its unique V1.5 QA history is preserved by archive/v1.5-recovery-20261206 (a tag, not an active branch).

Deleted Artifact IDs: 15689816147, 15763043373, 15763440949, 15764671038, 15765180092, 15843305850, 15849504196, 15849599335, 15922023240, 15932654915, 15933661461, 15949459080.

After deletion the remote retained three branches: main, feat/coordination-v2-server, test/coordination-v2-e2e-20261207-31273015. Pilot Artifact 16049460780, the pinned Danbooru release asset 825709006, Actions run histories/logs, and all 17 complete authors / 97 pages were preserved. No raw files or Git history were rewritten. The V2 development branch is not merged into main.
