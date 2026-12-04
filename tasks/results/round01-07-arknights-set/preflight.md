# Round 01 Worker input preflight — round01-07-arknights-set

**Status: waiting_retrieval; preliminary evidence only, not submitted or accepted.**
Worker: `worker-round01-07-arknights-set`. Claim commit `d4997fb5fcdb4db1d00994ad36e91d054defed0f`.

## Scope and input provenance

- Author 風水 (999809), one work 95851125 (アークナイツ2021年まとめ), p0–p17; one Package `999809-bcce4321e027-0001`, one volume, 4,576,821 archive bytes.
- Scope reservation matches all 19 conflict keys. Baseline `f44cb5bdfe4c294317205fb4591259dcc9191274`; full Manifest pinned SHA-256 `1b0278c673440d25b2c760b9c4f89acf6f271f89706bd4b9a10fea934db5fef5` (Coordinator's fixed full-manifest evidence, not independently downloaded by this Worker).
- Actual shared input download: run 47182603845, Artifact 15765180092; SHA-256 `be2c1eb020cfd9cca6da3ca63883b75e550925837ea1b6e0c29048c41625fd55` matched plan and ZIP CRC passed in Worker workspace.
- Extracted task-specific manifest JSONL SHA-256 `221a795b1bea5490a62af7ef61ab356e11bc89c6955aedd159305ebe91bdb1d7`; raw.jsonl SHA-256 `512fce9d1bba7451ec0c8c77b8e55ceb525c910d225d94cd9803a56f9f804293`; source work JSON SHA-256 `9685821c92e50bdb2a12b144082f7efe63941c86c378fce9b144c91e0f83f479`.
- Actual deterministic checks: 18 unique raw keys exactly equal 18 Manifest (work_id,page) keys; 18/18 filename, source_relpath, author_id and source run match. PixAI v1 18 ok; Camie v2 18 ok; no missing rows, no model inference repeated.
- Source JSON Tags: アークナイツ, パラス(アークナイツ), アンジェリーナ(アークナイツ), ブレミシャイン(アークナイツ), ムリナール(アークナイツ), マドロック(アークナイツ), スルト(アークナイツ), スペクター(アークナイツ). No R-18 or R-18G tags; all 18 raw source_age_rating values null. Source classification alone is not visual suitability confirmation.
- Expected archive SHA-256 `98becfe80e44b40c554de4055eb86b3fd77605f6eb0b272dd48d33c51363795d`; volume 001 has the same SHA and size. Actual archive bytes NOT retrieved or checked.

## Offline vocabulary actual validation

- Run 47183481598, Artifact 15763043373 downloaded in this workspace; SHA-256 `d1ff6a63889902af87b3bf4b3b2df49eaf67d86fa83b5699a41773b46e2e665c` matches plan.
- Compressed database SHA-256 `8ba9d9c0e93cc6ef142ac06508dbcfbf0e5cd608291b8ec2a655cc73fabd1fac`; decompressed SQLite SHA-256 `8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2` both verified. Staged query.py check returned status ok, version danbooru-vocab-2026-12-03-v1, schema 1; Wiki body coverage zero.
- Used the staged query.py resolve_one (active aliases enabled) for the union of all distinct regular and extra candidates in general, character, copyright, meta, style, artist and year, excluding rating. 1243 unique candidates: 1205 exact, 13 active_alias, 10 deprecated_unmapped, 15 unmatched. These are candidate lookup results only, **not** accepted training labels.
- Unmatched: 15 native year_* labels (none are accepted training labels in this preliminary pass).
- Deprecated unmapped: black_footwear, black_headwear, habit, hashtag-only_commentary, looking_away, multicolored_background, naruto, on_grass, uniform, white_footwear.
- Active aliases: byleth_(male)_(fire_emblem) → male_byleth_(fire_emblem); formal → formal_clothes; fu_hua_(herrscher_of_sentience) → herrscher_of_sentience; ishiyumi → kato_takuji; kashu_(hizake) → hizake_mozu; no_headwear → missing_headwear; okota_mikan → iyokan_momiji; pokemon_bw → pokemon_black_and_white; sanya_(kuzuha) → sanya_(nijisanji); symbol-only_commentary → untranslatable_commentary; ueauwa → 501_(ueauwa); utawarerumono → utawarerumono_(series); xayah → xayah_(league).
- Reproducibility: load raw.jsonl and union the keys from each model's seven categories and corresponding extra_candidates, then call query.resolve_one(db, candidate, True) for each distinct sorted candidate. The deterministic lookup counts, rather than any illustrative list, are the evidence for this candidate-level preflight.

## Page-level identity candidate triage (NOT visual confirmation)

All following threshold-retained character names resolve exact category 4. arknights resolves exact category 3. Names below are shorthand for the model's native labels; other copyright candidates are not asserted to occur. This table is an aid for later visual observation, not a character dictionary or final tags.

| Page | Camie retained | PixAI retained | Inspect after recovery |
|---|---|---|---|
| 0 | Pallas | Pallas | 1girl vs 1boy/person-carry predictions |
| 1 | Angelina | Angelina | multiple views / same-character instances |
| 2 | Specter | Specter | actual attire / necklace / expression |
| 3 | Surtr | Surtr | source eligibility and outdoor composition |
| 4 | Blemishine, Whislash | Blemishine, Whislash | separate positions, clothing and visible relationships |
| 5 | Whislash, Blemishine, Nearl | Whislash, Blemishine | determine which characters are actually visible |
| 6 | Mlynar | Mlynar, Blemishine, Nearl, Whislash | possible extra identities, inspect panel/inset/foreground |
| 7 | none | Mlynar | single-model identity hypothesis |
| 8 | Mint, Natsuiro Matsuri | none | Mint hypothesis and cross-copyright confusion |
| 9 | none | none | no threshold-retained character identity; inspect original without assigning a guessed name |
| 10 | Angelina, Laffey | Angelina | cross-copyright confusion |
| 11 | none | Mudrock, Doctor | inspect actual comic panels; distinguish armored figure |
| 12 | Mudrock, Blemishine, Mudrock (Elite II), Nearl | Mudrock, Blemishine, Mudrock (Elite II) | distinguish variants, don't create extra character simply for alternate outfit |
| 13 | Angelina | Angelina | inspect pose and props |
| 14 | Surtr | Surtr | inspect pose, clothing, weapon |
| 15 | Blue Poison, Blue Poison (Elite II) | Blue Poison | determine which variant is visible |
| 16 | Saga, Katou Danzou | Saga | inspect same-character views and reject cross-copyright confusion only with evidence |
| 17 | Specter, Kuzuha | Specter | inspect visible features and identity |

## FIFO and resume

Cache miss. Ticket 5, request `r-round01-07-arknights-set-5`, queue commit `6963dba8f965e4e44172f04b57549894cd2566fb`; claim waiting commit `4e4939178cd91b7ad6f44739cd21244dd809c383`. Most recent observed active was ticket 2 (LAM), ahead of waiting tickets 3 and 4 and this task's ticket 5. No retrieval request file created; no workflow launched; no slot bypassed. Retain the original queue ticket and scope reservation.

When this task's own request is active, update claim to retrieving, create the immutable retrieval request from the active identity fields, query the resulting push commit's actual run, and use the shared recovery script with the fixed task Manifest. Verify original bytes, volume records, CRC, 18 member paths and per-page raw SHA-256. Only then inspect actual page suitability and perform V1.2 bilingual visual correction and final vocabulary audit. Do not create semantic outputs from this preflight. Actual images observed 0/18; final normalized records 0/18; original-image eligibility not yet visually confirmed; no final submission.
