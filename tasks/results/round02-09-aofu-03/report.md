# Round 02 Worker Result — round02-09-aofu-03

## Execution summary

- **Worker session:** `worker-round02-09-aofu-03-gpt62-20261204-1028z`
- **Author scope:** `635526` / 碧風羽
- **Package:** `635526-64473ea3d0e8-0001`
- **Pages completed:** 5 / 5 (page 0 for each assigned work)
- **Primary focus:** character for all five pages
- **Status:** ready for Coordinator acceptance

This worker used the Coordinator-prepared Package Artifact, the shared Round 02 input artifact, and the pinned offline Danbooru vocabulary. All five recovered image pages were opened and visually reviewed against the original Pixiv metadata and both already-computed rough-tag predictions.

No Quark Action was triggered, no FIFO slot was requested, no coarse-tag model was rerun, and no third model was introduced.

## Resource and integrity verification

| Resource | Identifier | Verification |
|---|---|---|
| Package Artifact | `15828535967` / run `47309112576` | outer artifact SHA-256 and size matched; archive SHA-256 matched manifest; ZIP CRC passed; 24 expected image members recovered |
| Shared input | `15765180092` / run `47182603845` | SHA-256 and ZIP CRC passed; preflight passed; 109 metadata works and 130 static pages available; both existing model outputs present for all 130 pages |
| Danbooru vocabulary | `15763043373` / run `47183481598` | asset checksum, decompression, SQLite integrity check and query check passed; version `danbooru-vocab-2026-12-03-v1` |

The five assigned recovered images were decoded and their byte-level SHA-256 values were checked against the pinned raw input metadata. The page-level result records retain the image hash where it was carried into the export; the final Miku row retains an explicit `image_sha256_verified: true` marker rather than a guessed hash literal.

## Per-page visual decisions

| Work ID | Pixiv title | Identity decision | Visual refinement |
|---:|---|---|---|
| 100077417 | 恋のゆくえ | Original, unnamed character | Silver-gray-haired girl, sailor-collar uniform, pink neck ribbon, pleated skirt, clasped hands and pastel abstract strokes |
| 100339531 | ハーバリウムホーン | Original, unnamed character | White-haired girl with curled ram horns; flower-filled transparent herbarium vessel, floral choker, pendant and dark night setting |
| 100464130 | アイスリボン | Original, unnamed character | Short-haired girl framed by transparent ice/liquid ribbons, crystals, droplets and small bubbles; not an underwater scene |
| 100516440 | サマープリズム | Original, unnamed character | Blonde girl in shallow water, blue sky, floating gems and wind-lifted white dress; source tag and visible detail support a panty-shot classification |
| 100906106 | Rewind 時のむこう | Confirmed Hatsune Miku | Aqua twin-tails and eyes, headset, detached sleeves, gears, roses, 01 arm marking and zettai-ryouiki |

### Model disagreement and false-positive handling

- **100077417:** rejected unsupported `virtual_youtuber`, `akamatsu_kaede`, `nijisanji`, `blonde_hair` and `pink_eyes). The source is tagged original; the visible hair is silver-gray and the eyes violet.
- **100464130:** rejected high-confidence `honkai_impact_3rd` / `honkai_(series)` and the `seele_vollerei` character guess. The source is tagged original, and the actual image does not establish that identity. Also rejected `underwater`: transparent ice/liquid decoration is not an underwater setting.
- **100516440:** rejected `no_panties`, `blue_hair`, and the unsupported `liver_city`, `mignon`, and `riichu` candidates. The Pixiv `パンチラ` tag and visible pale underwear edge support `pantyshot` / `white_panties`.
- **100906106:** both existing models and the source metadata agree on Hatsune Miku. The character name and copyright/event tags are kept in the separate identity record, not mixed into training `normalized_tags`.

## Vocabulary normalization

- Final ordinary training tags: **141** across five pages (24, 30, 27, 28 and 32 respectively).
- Every entry in `normalized_tags` resolves to an active Danbooru category 0 tag in the pinned snapshot.
- Character category 4 and copyright category 3 tags are retained in the separate `characters`, `character_tags`, `tag_groups.identity`, and `danbooru_tags` audit fields; they are not flattened into `normalized_tags`.
- Active aliases were recorded, including `clasped_hands → own_hands_clasped`, `ram_horns → sheep_horns`, and `gemstone → gem`.
- `silver_hair` is `deprecated_unmapped` in the pinned vocabulary; the visible hair is represented with active `grey_hair`.
- The Pixiv event qualifiers `mikuexpoR+` and `hatsune_miku_16th_anniversary` have no exact entry in this vocabulary snapshot. They remain preserved in the source tags and are listed as unresolved; the broader exact `hatsune_miku_expo` tag is retained as source-context copyright metadata.
- Chinese search/display tags remain in `search_zh.jsonl`; they are not mixed into English Danbooru training tags.
- Caption identity placeholders are used only for confirmed Hatsune Miku (`[c1|A girl]` / `[c1|一名少女]`). Unnamed original characters are not assigned fabricated names or placeholders.

## Watermark/signature review

Four pages contain small artist signatures; none materially obstructs the illustration. The Miku page has no visible signature. These findings are recorded in each page's `watermark` field and are not converted into training tags.

## Output files

- `task.json`
- `refined.jsonl` — full visual refinement, English Caption, Chinese Caption, identity and watermark decisions
- `normalized.jsonl` — canonical Danbooru tags, vocabulary resolution, alias/deprecation/rejection audit and identity separation
- `search_zh.jsonl` — separate Chinese search/display fields
- `checkpoint.json` — five completed page keys and artifact verification state
- `report.md` — this report

## Final validation

- Exactly five unique assigned page keys are present in all three JSONL outputs.
- Work IDs, filenames, source metadata and page order match the task scope.
- Every normalized ordinary tag is an active category 0 entry in the pinned vocabulary.
- Character and copyright identity tags remain separate from training tags.
- Original-character captions have no invented character names; the confirmed Miku caption placeholders resolve to `c1`.
- English Caption, Chinese Caption and Chinese search fields are present for every page.
- Unresolved vocabulary candidates are explicitly recorded rather than silently dropped.
- All five pages passed actual-image review and source-hash comparison.

**Coordinator action requested:** review the submitted result directory and accept or return specific corrections. This worker does not merge, alter shared infrastructure, or start additional tasks.
