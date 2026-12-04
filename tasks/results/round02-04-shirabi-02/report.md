# Round 02 Worker result — round02-04-shirabi-02

## Scope and completion

- Worker: `worker-round02-04-shirabi-02-gpt62-20261204-1823`
- Author: しらび (`216403`)
- Work: `89115945` — 86ーエイティシックスー
- Exact scope: pages 0–7 (8 static image pages); no other work, author, or package was processed.
- Status: **submitted**. All 8 pages have independent visual refinement, captions, Chinese search tags and vocabulary audits.

## Resource and integrity verification

- Reused Coordinator Package Artifact `quark-package-216403-5f59f1f68a7c-0001-47309112576` (run `47309112576`, artifact `15828152987`).
- Outer artifact SHA-256: `a8615a45855d9e7f7a6d67541ed3bcc4a593243f46dbd87802d97e8ec291630a`.
- Inner image archive SHA-256: `785406e84bb8c666a03b347fe7388dacbb055c4d9eacdb4f2c69c3df45f4de31`; the pinned Package Manifest archive SHA matches exactly.
- The recovered image ZIP passed CRC validation and contained 24/24 manifest pages. All eight assigned image bytes match the shared-input SHA-256 values and all eight decode successfully.
- Reused shared-input artifact `15765180092` (run `47182603845`) and offline vocabulary artifact `15763043373` (run `47183481598`).
- Offline vocabulary: `danbooru-vocab-2026-12-03-v1`; SQLite integrity, zstd test and query smoke checks passed.
- Existing PixAI v1 and Camie v2 predictions were reused: 8/8 successful for each model. No additional inference or rough-tagging run was performed.
- No Quark Action was triggered and no FIFO retrieval was requested.

## Page-by-page result

| Page | Confirmed character(s) | Distinguishing visual content |
|---:|---|---|
| 0 | Shinei Nouzen + Vladilena Milizé | Two-person horizontal split portrait; scarf, tear, central series logo |
| 1 | Kujo Nico (Sirius) | Dark skin, long braid, undercut, sideways glance |
| 2 | Kaie Taniya (Kirschblüte) | High ponytail, camouflage jacket, pink honeycomb card |
| 3 | Daiya Irma (Black Dog) | Blonde hair, green eyes, black high-neck layer |
| 4 | Haruto Keats (Falke) | Short reddish-brown hair, grin, left-ear earpiece |
| 5 | Vladilena Milizé | Silver-white hair, gray eyes, white gloves, chest medal, shoulder boards |
| 6 | Shinei Nouzen | Black hair, red eyes, white scarf, hand adjusting scarf |
| 7 | Shinei Nouzen + Vladilena Milizé | Back-to-back pair; camouflage and navy uniforms, opposite gaze |

Character identities for the call-sign cards were matched from the visible Personal Name labels to the [A-1 Pictures official 86 work/cast listing](https://a1p.jp/works/eightysix/). Pixiv source tags independently support the main pair on pages 0, 5, 6 and 7. Exact category-4 character tags were resolved in the shared offline vocabulary.

## Coarse-tag corrections and page-level discipline

- Page 0: added Shinei Nouzen alongside Vladilena; rejected the low-confidence Sword Art Online candidate. Kept the split-screen composition rather than collapsing it into a single-person portrait.
- Page 1: rejected Camie's `tamada_tamaki` and `avatar:_the_last_airbender`; the visible call sign/name maps to Kujo Nico.
- Page 2: rejected Camie's `idolmaster_cinderella_girls` and `shingeki_no_kyojin`; the visible call sign/name maps to Kaie Taniya.
- Page 3: rejected Camie's `idolmaster_cinderella_girls` and `idolmaster`; the visible call sign/name maps to Daiya Irma.
- Page 4: rejected Camie's `gran_(granblue_fantasy)`, `granblue_fantasy` and `danganronpa_(series)`; the visible call sign/name maps to Haruto Keats.
- Page 5: retained Vladilena; removed false Fire Emblem and Fullmetal Alchemist copyright candidates, and rejected a low-confidence Shinei extra candidate because he is not visible on this page.
- Page 6: retained Shinei; removed the false Honkai copyright candidate. Replaced the model's `mask_pull` interpretation with `adjusting_scarf`, matching the visible hand action.
- Page 7: retained only Shinei and Vladilena; rejected low-confidence extra candidates for Kurena, Anju, Theoto and Raiden because they are not visible.

## Output and validation

- `refined.jsonl`: 8 complete V1.2 page records, with source image hashes, original Pixiv tags, character identity evidence, bilingual captions, tag groups, selected-tag vocabulary resolutions and watermark checks.
- `normalized.jsonl`: 8 canonical normalized records. Character (category 4) and associated copyright (category 3) tags remain separate from ordinary normalized training tags.
- `search_zh.jsonl`: 8 independent Chinese search/display records.
- `coarse-review.jsonl`: 8 page-level model retention/rejection summaries; full raw model scores remain in the shared input artifact.
- `captions-export.jsonl`: 8 bilingual anonymous and named caption exports.
- `image-verification.json`: all 8 assigned image hashes and decode checks.
- `source-provenance.json`: artifact IDs, run IDs, SHA-256 values and recovery checks.
- `validation.json`: final structural, scope, vocabulary and integrity validation.
- `checkpoint.json`: `cp-002-final`, all 8 pages complete, no remaining pages.

All selected Danbooru tags resolve exactly against the pinned vocabulary. There are no unresolved selected candidates, no duplicate candidates within a page, and no character/copyright identity tags leaked into `normalized_tags`. Text and logos are treated as intentional artwork elements, not watermarks.
