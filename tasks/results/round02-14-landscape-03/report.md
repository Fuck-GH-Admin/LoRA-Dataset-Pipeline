# Worker report — round02-14-landscape-03

## Result

- **Scope completed:** 5/5 static pages across 5 complete works.
- **Primary focus:** scenery on all five pages; the small figures remain secondary.
- **Worker session:** `worker-round02-14-landscape-03-gpt62-20261204-1825`
- **Status intended for Coordinator review:** `submitted`
- **Output directory:** `tasks/results/round02-14-landscape-03/`

## Exact scope

| Work ID | Page | Pixiv title | Main visual subject |
|---:|---:|---|---|
| 96195498 | 0 | 映る世界 | Full moon, torii, luminous goldfish and water-like night sky |
| 96195881 | 0 | 裏と表 | Swirling split sky, glowing feathers, circular rift and rubble |
| 96384133 | 0 | 二月 | Two luminous moons, starry sky, goldfish and distant torii |
| 96384585 | 0 | 天体 | Ringed celestial form, orbital paths, goldfish and floating debris |
| 97015089 | 0 | 迷い込んだ先 | Dense illuminated cityscape, steel catwalk and floating goldfish |

## Resource and provenance checks

### Coordinator-prepared Package Artifact

- Package: `3199975-d7fa3a766df0-0001`
- Artifact: `15829585554` (run `47311023217`)
- Outer Artifact size: 22973902 bytes
- Outer Artifact SHA-256: `66027a9e99e12bc2ae7e628e604bb4a12ef937b4f116ca48d2ce9dd942877a7b`
- Recovered archive: `package-0001.zip`
- Archive size: 22952695 bytes
- Archive SHA-256, matching the pinned Manifest: `d1ad66aacb565342fef2694c8c5ff373397cb7a199b5c8beb40841844d3a1f59`
- Recovery script: `scripts/recover_quark_package_artifact.py`
- Fixed Manifest extraction from `metadata/package-manifest.jsonl`: 34 works / 36 pages
- Final recovery result: **36/36 image members**, 36 expected pages, ZIP CRC passed, archive size and SHA-256 passed, page paths passed, and images extracted.

### Shared input Artifact

- Artifact: `15765180092` (run `47182603845`)
- SHA-256: `be2c1eb020cfd9cca6da3ca63883b75e550925837ea1b6e0c29048c41625fd55`
- Preflight: `pass`
- Shared input inventory: 109 works / 130 static pages
- Existing successful predictions: PixAI 130/130; Camie 130/130
- Raw shards verified: 11; R18 source hits: 0
- The five in-scope raw records and five source metadata JSON files were read from the existing artifact. No coarse model was rerun.

### Danbooru vocabulary Artifact

- Artifact: `15763043373` (run `47183481598`)
- Version: `danbooru-vocab-2026-12-03-v1`
- Outer ZIP SHA-256: `d1ff6a63889902af87b3bf4b3b2df49eaf67d86fa83b5699a41773b46e2e665c`
- Compressed SQLite asset SHA-256: `8ba9d9c0e93cc6ef142ac06508dbcfbf0e5cd608291b8ec2a655cc73fabd1fac`
- Decompressed SQLite SHA-256: `8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2`
- `zstd -t`: passed; SQLite `PRAGMA integrity_check`: `ok`; repository `query.py check`: `ok`
- All emitted tags resolved to exact canonical entries in this pinned vocabulary. The `original` category-3 tag is retained as copyright context and excluded from `normalized_tags`.

## Visual review and corrections

1. **96195498 — 映る世界:** the full moon, torii, goldfish and swirling blue water-like sky dominate. The back-facing long-haired figure and animal ears are secondary. A faint text overlay is visible on selected fish. The model-only `touhou` / `imaizumi_kagerou` identity guess is unresolved and was not promoted.
2. **96195881 — 裏と表:** the split pale/dark sky, circular rift, feather-like luminous forms and broken debris dominate. The figure on the branch is tiny. The orange streaks were retained as `feathers`/glowing forms rather than misclassified as `fire`; no gender tag was emitted. A small torii-like form is partly obscured at lower left.
3. **96384133 — 二月:** the two luminous moon forms, starry sky and goldfish dominate; the person and distant torii are secondary. PixAI and Camie disagree on the figure's gender, and Camie proposes an unsupported Arknights/Touhou identity; all such identity guesses remain unresolved.
4. **96384585 — 天体:** the large ringed celestial form, curved orbital paths, goldfish and floating debris dominate. The small figure on the torii is secondary. The Pixiv term `天体` has no direct `celestial_body` entry in this vocabulary, so the visible idea is represented by exact `planet`, `space`, and `in_orbit` tags. `flying_fish` was rejected because the depicted fish are ornamental goldfish, not a biological flying-fish species. A repeated translucent artist-name watermark is present but does not obscure the scene.
5. **97015089 — 迷い込んだ先:** the cityscape, illuminated buildings, steel catwalk and floating goldfish are the focus. The long-haired back-facing girl is secondary. Repeated translucent artist-name text is visible. Camie's `pixel_art` and `zounose` artist guess and both models' Touhou guesses were rejected as unsupported.

## Vocabulary and uncertainty audit

- All emitted ordinary tags are category 0 and exact matches; `original` is category 3 and isolated in `copyright` / `copyright_tags`.
- `night_sky` is `deprecated_unmapped`; use `sky`, `night`, and `starry_sky` instead.
- `celestial_body` is `unmatched`; use `planet`, `space`, and `in_orbit` where visually supported.
- `flying_fish` is a valid vocabulary term but semantically wrong for the goldfish depicted here.
- No named character identity was sufficiently confirmed. `characters` remains empty, `character_identity_status` is `unresolved`, and no caption contains an identity placeholder.
- Pixiv popularity tags such as `オリジナル1000users入り` remain in `source_pixiv_tags` only; they are not training semantics.

## Per-page image integrity

| Work ID | Dimensions | Bytes | SHA-256 matches raw input | Decode |
|---:|---:|---:|---|---|
| 96195498 | 693×1040 | 279,291 | yes | ok |
| 96195881 | 693×1040 | 259,533 | yes | ok |
| 96384133 | 693×1040 | 291,961 | yes | ok |
| 96384585 | 693×1040 | 1,084,147 | yes | ok |
| 97015089 | 693×1040 | 377,938 | yes | ok |

## Acceptance checks

- Exact page-key set: 5/5, no missing or duplicate keys.
- One refined record, one normalized record and one Chinese search record per page.
- All normalized tags are vocabulary-confirmed category 0; no category-3 copyright or category-4 character tag is mixed into the normalized sequence.
- Full candidate decisions, tag groups, watermark findings, source Pixiv metadata and image hashes are retained.
- Both existing coarse predictions were inspected; neither model was rerun.
- No Quark Action, FIFO request, retrieval request or shared infrastructure change was performed.
- No source image, raw JSON, metadata or other Worker result was modified.

## Files

- `refined.jsonl`
- `normalized.jsonl`
- `search_zh.jsonl`
- `task.json`
- `checkpoint.json`
- `report.md`
