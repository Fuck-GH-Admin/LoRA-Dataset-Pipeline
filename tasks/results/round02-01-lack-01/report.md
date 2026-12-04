# Round 02 Worker Result — round02-01-lack-01

## Submission

- **Status:** Worker result submitted; awaiting Coordinator acceptance
- **Author scope:** lack (Pixiv author ID 83739)
- **Package:** `83739-29e440ff228c-0001`
- **Pages:** 5/5 complete
- **Source run:** `pixiv-dual-20261203`
- **Result directory:** `tasks/results/round02-01-lack-01/`

## Coverage and counts

| Work ID | Focus | Visually identified characters | Candidate tags | Normalized tags | Rating |
|---|---|---|---:|---:|---|
| 50982731 | character | 白魔女 | 42 | 41 | rating:g |
| 62273807 | character | 织田信长 | 35 | 33 | rating:g |
| 76640335 | balanced | 富冈义勇、胡蝶忍、炼狱杏寿郎、甘露寺蜜璃、不死川实弥、悲鸣屿行冥、时透无一郎、伊黑小芭内、宇髄天元、镝丸 | 38 | 27 | rating:g |
| 88841202 | character | 绫波零 | 27 | 25 | rating:s |
| 101230765 | character | 菲谢尔、奥兹 | 38 | 35 | rating:s |

- Selected Danbooru candidates: **180**
- Normalized tags: **161**
- Exact offline-vocabulary matches: **180/180**; no active aliases, ambiguous mappings or unmatched selected tags
- Canonical character tags: **14** across 15 character records (one original character has no canonical character tag)
- Copyright tags: 5; artist tags: 5; meta tags: 5
- Ratings: rating:g 3, rating:s 2
- Unresolved vocabulary candidates retained for audit only: 4; not included in normalized training tags
- Visually uncertain candidates retained for review: 4
- Watermarks: 0; R18/R18G classifications: 0

## Visual review and editorial decisions

1. **50982731 — original white witch.** The central witch is the sole primary subject in a fantasy food-stall lane. The Pixiv `眼帯` source tag is preserved as source metadata but not promoted to a visual tag: the eye is obscured by hair and no separate patch/strap is visible. Background creatures are described conservatively.
2. **62273807 — Oda Nobunaga / FGO Craft Essence.** The source caption explicitly identifies the `第六天魔王` Craft Essence. The weapon is a katana, not a gun or polearm. The footer credit is treated as in-image copyright text, not a watermark. Chacha is mentioned in the source caption but does not appear in the image.
3. **76640335 — nine Hashira group portrait.** The group is kept as balanced focus. All nine Hashira and Kaburamaru are individually mapped; lower-confidence candidates for Genya, Kanao, Tanjirou, Inosuke, Kanae and Senjuro are rejected because they are not visible.
4. **88841202 — long-haired Rei Ayanami.** The specific `Evangelion: 3.0+1.0 Thrice Upon a Time` tag is retained. Deprecated/unmapped `light_blue_hair` and `stars` candidates are replaced with active `blue_hair` and `light_particles` tags. No underwater, tongue-out, explosion or Angel tags are accepted.
5. **101230765 — Fischl with Oz.** The raven-like companion is retained as Oz. Bow and eyepatch candidates remain visually uncertain and are not forced into training tags. The image is rated sensitive, not R18/R18G; unsupported underwear/body-part labels are rejected.

## Validation

- Coordinator Package Artifact recovered using the main-branch recovery script.
- Outer Artifact ZIP CRC and inner package ZIP CRC passed.
- Package report, Manifest volume list, archive size and SHA-256 matched.
- Full package contains 9 image members; all 9 were extracted by the recovery script. The 5 assigned pages were separately decoded and visually reviewed.
- Pinned vocabulary: `danbooru-vocab-2026-12-03-v1`; Zstandard test and SQLite integrity check passed.
- All 180 selected tags resolve exactly against the pinned offline vocabulary.
- `normalized_tags` contains categories 0/1/5 only; category 3 copyright and category 4 character tags remain separate.
- Tag implications were consulted to remove redundant parent tags; implications were not blindly expanded.
- Both existing rough-model outputs were used as candidate evidence only. No coarse model was rerun and no additional model was introduced.

## Operational compliance

No Quark Action was triggered, no FIFO request was made, no new package retrieval was initiated, no shared infrastructure was modified, and no task outside the declared scope was processed. Original source images remain in the Package Artifact; this result commits annotation data and verification records only.

## Files

- `task.json` — scope, source artifacts and submission summary
- `package-validation.json` — Package Artifact recovery and image verification
- `vocab-validation.json` — pinned vocabulary checks and category counts
- `checkpoint.json` — resumable per-page progress record
- `pages/*.json` — five complete page-level refinement records
- `refined.jsonl` — full page records
- `normalized.jsonl` — normalized tags and identity/copyright separation
- `search_zh.jsonl` — independent Chinese search labels and captions
- `audit.jsonl` — candidate dispositions, vocabulary audit, rating and watermark decisions
- `report.md` — this report
