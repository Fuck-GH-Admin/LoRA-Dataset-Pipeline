# Worker visual-refinement submission

- Task: `b-20261206-k8m2qv-pkg-2-27306609-1`
- Round: `round-20261206-0906-k8m2qv`
- Worker: `worker-mxc0064d-o48juks994m` (epoch 1; author claim epoch 1)
- Author: 犀将 (27306609)
- Coverage: 15/15 pages; 14 works; no remaining pages.
- Primary focus: scenery=6, balanced=7, character=2.
- Large visible watermarks: 12/15. Large circular stamps are recorded by location; original pixels are preserved. Cover text that is part of the illustration is not a watermark.
- Identity: unnamed original figures supported by the Pixiv original tag; no invented names or unverified Danbooru character identities.
- Unresolved vocabulary candidate occurrences: 11. These are recorded separately and excluded from normalized training tags.

## Evidence and method

The Coordinator-published preflight and package Artifacts were retrieved by ID. Outer archive size, SHA-256 and CRC, scoped Manifest, recovered archive size/SHA-256/CRC, volume evidence, safe image paths, all 15 image decodes and image SHA-256 were checked. The locked Danbooru SQLite snapshot was recovered from the published vocabulary Artifact and its compressed and SQLite SHA-256 and database integrity were checked. The recovery entrypoint and required helper source were obtained from the fixed repository commit and run locally. The Worker read the original metadata, inspected each actual page, and compared existing PixAI v1 and Camie v2 predictions. No model was rerun and no source image was modified. All accepted tags were checked against the fixed offline vocabulary. Captions are independently written in English and Chinese; Chinese search tags are separate. The two variants of work 99320006 were inspected separately and distinguish the cover text. Outputs were accumulated through the protocol with checkpoint sizes 4, 9, 14, 15, without discarding previous rows. The final state is submitted, not completed; Coordinator acceptance is still required.

## Files

- refined.jsonl — visual refinement, metadata and evidence
- normalized.jsonl — canonical English tags and vocabulary match/unresolved evidence
- search_zh.jsonl — independent Chinese retrieval records
- checkpoint.json — full page-key coverage and fixed resource evidence

The annotation is a visual assessment, not a legal conclusion about permission to train. Explicit visible prohibition notices are not removed or altered.
