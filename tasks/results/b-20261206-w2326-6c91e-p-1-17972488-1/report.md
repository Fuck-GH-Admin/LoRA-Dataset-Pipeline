# Worker V1.5 visual refinement report

- Task: `b-20261206-w2326-6c91e-p-1-17972488-1`
- Round: `round-20261206-0906-k8m2qv`
- Worker: `worker-v15-3d8ed76c-87b9-4d55-a71d-a64eced50a9c`; worker_epoch 1; author_claim_epoch 1.
- Author: OTHERS (17972488); 12 works / 16 pages; 16 real pages visually inspected and annotated; 0 remaining; 15 distinct SHA-256 values.
- Pinned protocol: `fc12617f26285d5a8fe660e7b3dc24bf5718bef8`. All task state and checkpoint writes used the actual V1.5 protocol. Only this task was claimed.

## Verified resources

Preflight Artifact 15980505346, 208105 bytes, SHA-256 `822b0d5ca9303dbbe4936d1d870681a47e3b630c9e206dbac3db41a90010010f`; package Artifact 15980437825, 31877112 bytes, SHA-256 `c0d94b94f303089f6f8b109455caedc3ffdeb7d416cde7e1c3b9ab5cb5b5c548`; reconstructed ZIP 31867502 bytes, SHA-256 `b92e11d6acbbd31236b975ce9ba711882605d007faff19c17b11c0d629edd225`. Outer and inner CRC, manifest, original ZIP, single-volume byte hash/size, safe paths, exact page coverage, image decode and all 16 image SHA-256 values checked. The specified recovery script and helper source were read through the connector, but local DNS prevented fetching the full script directly; equivalent local deterministic checks were performed instead of executing the repository script itself. This is a procedural deviation, not a skipped integrity check.

Offline Danbooru snapshot `danbooru-vocab-2026-12-03-v1`, Artifact 15949459080; compressed and SQLite hashes verified; SQLite SHA-256 `8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2`; integrity and version verified; 1,875,800 terms. Candidate lookup, alias normalization and category checks use the fixed offline snapshot; 223 unique previously saved canonical name/category pairs were rechecked together, then the last page's candidates checked separately.

## Visual and contract checks

Each work's Pixiv metadata and both existing coarse predictions were consulted; each page was visually inspected. Correct candidates retained, unsupported character identities and visual false positives excluded, scenery/character balance adjusted per page. No new tagger or repeated coarse run. All 16 records have independent Chinese and English captions, Chinese retrieval tags, character dictionaries and watermark objects. No confirmed named fictional character required a caption placeholder. Uncertain identities and features remain unresolved rather than guessed. Small signatures do not count as large watermarks. All 16 source image hashes match the decoded inputs, all three JSONL outputs have the same 16 unique page keys, and checkpoint remaining coverage is zero. Canonical tag assignments: 529; distinct canonical vocabulary names (including copyright/meta): 245. Focus distribution: {"balanced":9,"character":4,"mixed":2,"scenery":1}. Large watermark positives: 0.

110983184:0 and 117101832:1 are byte-identical but are independently inspected and retained under distinct page keys. No original files modified. Ambiguities and unresolved vocabulary entries retained in checkpoint/normalized rows.

## Operational notes

Transient GitHub CAS/Code Mode call-limit contention occurred during stage/checkpoint writes; ownership and current state were checked before retries. Checkpointed completed works cumulatively. No Quark retrieval, author-index scan, Coordinator action or second task claim. Final submission requested through g.save(...,true); Coordinator acceptance is separate.
