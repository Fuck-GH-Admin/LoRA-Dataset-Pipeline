# Worker V1.5 submission — b-20261206-w2326-6c91e-p-1-18030901-1

- Round: round-20261206-0906-k8m2qv
- Worker: worker-20261206-2330-74c9e1b25f8d46ab; worker_epoch=1; author_claim_epoch=1
- Author: stick_jitb (18030901)
- Scope: work 85774811, pages 0 and 1, one complete work; 2/2 actual images visually reviewed.
- Input: pinned base abb266fc6acb230b25084e1cf3dc233939f2fd3b; source run pixiv-dual-20261203; V1.2 annotation contract.
- Checkpoint commit: a703ceb4348d20fd8e79fb38a5ee6a310fc4d8d8.

## Resource verification

Coordinator-published preflight Artifact 15980505346 and ordinary Package Artifact 15980097764 were downloaded without triggering Quark or another coordinator request. Both outer size, SHA-256 and ZIP CRC matched the author claim. The task-scoped manifest and raw rows were extracted. The pinned recover_quark_package_artifact.py was copied verbatim from the GitHub connector and executed with the required unchanged helper definitions from quark_package_export.py (direct container GitHub network unavailable). Archive SHA-256, size, volume record, CRC, member paths and image count passed. Both JPEGs were decoded at original dimensions and matched their raw per-image SHA-256 and byte sizes. Source Pixiv title, tags and empty description were reviewed before observing both real images.

The shared vocabulary Artifact 15949459080 was reused at the exact pinned version danbooru-vocab-2026-12-03-v1. Outer SHA, CRC, compressed and decompressed SQLite SHA/size matched; the official local query.py check and resolve succeeded. Canonical tags and categories were verified against that database. Character and associated copyright identities are separated from normalized general training tags; resolution/meta evidence is separately retained.

## Visual refinement

- Page 0 (3632×2972): foreground trio, hand-holding and winking, matching blue witch costumes, three separately identified rabbit companions, and luminous town beneath a starry sky. 67 ordered general tags; six confirmed fictional-character entries.
- Page 1 (4195×3404): three separate full-body figures with same costume motif, distinct individual poses, footwear and ornamental white/striped/snowflake/floral background. 70 ordered general tags; three confirmed fictional-character entries. No rabbit entities or night scene copied from page 0.

All caption references map explicitly to the per-page character dictionary. Both English and Chinese captions describe actual visual composition, and Chinese search tags remain separate. Neither page has an obvious large watermark. Chinese translations of Wild Geese and Anko are left null rather than invented; their identities and English canonical tags were verified. No unresolved retained Danbooru candidates, no additional inference models, and no raw image modification.

## Validation

2/2 unique page keys in each JSONL, no remaining pages; per-page image SHA matches raw source; bilingual caption references verified; character categories 4 and copyright category 3 kept out of normalized general tags. Complete cumulative checkpoint preserved. Final status submitted, awaiting Coordinator acceptance (not marked completed).
