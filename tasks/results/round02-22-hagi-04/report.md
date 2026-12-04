# Round 02 Worker report — round02-22-hagi-04

**Status:** Submitted for Coordinator review  
**Worker session:** `worker-round02-22-hagi-04-gpt62-20261204-1044`  
**Branch:** `main`  
**Output directory:** `tasks/results/round02-22-hagi-04/`

## 1. Scope and execution

- Author: 萩森じあ@2/22コミティア (author ID `2199289`)
- Package: `2199289-1bf8821d2dce-0001`
- Exact scope: 5 works / 5 static pages — `129838384:0`, `131773449:0`, `133551781:0`, `133949197:0`, `134932188:0`
- All five pages were visually opened and reviewed against the original Pixiv metadata and both existing coarse-tag model outputs.
- Reused the Coordinator-prepared Package Artifact and the shared Round 02 input/vocabulary artifacts. **No Quark Action, FIFO request, additional package retrieval, coarse-model rerun, or new model invocation was made.**

## 2. Package and input integrity

| Evidence | Result |
|---|---|
| Coordinator Package Artifact | `15827969231`, SHA-256 `93a9da636e2f3ab8775ec0e69870d94e7cb3b9f53aaa4ab62b12b7ea490b64bb` |
| Inner archive | `package-0001.zip`, 118,240,469 bytes; SHA-256 matches Manifest `784b6f434a5423470fba76e0dfcc721d8822eb5722b1e25c3f8ea1e25c04bcf5` |
| Package archive checks | Outer ZIP CRC pass; inner ZIP CRC pass; 30/30 Manifest paths present |
| Image verification | 30/30 package images match source raw SHA-256 and decode successfully |
| Scoped pages | 5/5 target page hashes match raw input and decode successfully |
| Offline vocabulary | `danbooru-vocab-2026-12-03-v1`; SQLite SHA-256 `8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2`; `PRAGMA integrity_check = ok`; query and search smoke tests pass |

The recovery record is saved in `recovery.json`. It records the artifact, Manifest/archive hashes, three verified volume checksums, page-path coverage, and image hash/decode results.

## 3. Page-by-page visual refinement

| Work | Source artwork | Visual result and important corrections | Character decision |
|---|---|---|---|
| [129838384](https://www.pixiv.net/en/artworks/129838384) | 世界が青くなったら | Two blue-haired people in profile, pale floral shirts, small blue/white/pink flowers, white background. Rejected Camie’s `thorns_(arknights)`, `seele_vollerei`, and `arknights`; PixAI’s `original` remains unconfirmed. | **Unresolved** — neither figure is named in the source; no IP or original-character claim is guessed. |
| [131773449](https://www.pixiv.net/en/artworks/131773449) | 青春翔駆 | Original schoolgirl in sailor-style uniform, blue sky, clouds, seagull, floating books/pages, bottle and droplets. Rejected `mizuno_ami` and `sailor_mercury`; generic sailor clothing is not character evidence. | **Original** — supported by Pixiv `オリジナル` / `創作` tags and MV context. |
| [133551781](https://www.pixiv.net/en/artworks/133551781) | sui | Blue-haired girl portrait, blue flower, white shirt and neck ribbon, water droplets/bubbles. Rejected unsupported `houseki_no_kuni`, `vocaloid`, and `project_sekai` copyright candidates, plus false tear/androgyny labels. | **Original** — supported by Pixiv source tags. |
| [133949197](https://www.pixiv.net/en/artworks/133949197) | パンジー | White-haired girl crouching among pansies, flower wreath, braid, white dress and grass. Rejected `furina_(genshin_impact)` / `genshin_impact`, high-heels, full-body and hair-ring errors. | **Original** — supported by Pixiv source tags and flower illustration context. |
| [134932188](https://www.pixiv.net/en/artworks/134932188) | 三分間ミステリー | Blue-haired girl holding an open book, penguin, butterflies, key, loose pages and floating objects. Rejected `hakama`, `hakama_skirt`, `japanese_clothes`, and unsupported desk labels. | **Original** — supported by Pixiv source tags and book-illustration context. |

## 4. Tagging and normalization

- `refined.jsonl` preserves the Pixiv title, caption, original Japanese tags, source link, image SHA, visual caption, character review, model review, watermark review, and safety review.
- `normalized.jsonl` contains the canonical Danbooru-style training tags and a candidate-level vocabulary audit.
- Category 3/4 work and character identity tags are kept in the separate identity/copyright audit; they are not mixed into ordinary `normalized_tags`.
- The `book_cover` alias resolves to canonical `cover_page`.
- Zero-post-count candidates `water_splash` and `geometric_shapes` remain in captions/audit only, not training tags. `white_footwear` is `deprecated_unmapped` and is excluded.
- Chinese search tags and captions are in `search_zh.jsonl`; they remain separate from English training tags.

### Counts

| Work ID | Normalized tags | Audited candidates | Identity |
|---|---:|---:|---|
| 129838384 | 19 | 25 | unresolved |
| 131773449 | 30 | 33 | original |
| 133551781 | 21 | 31 | original |
| 133949197 | 22 | 33 | original |
| 134932188 | 29 | 36 | original |
| **Total** | **121** | **158** | 4 original / 1 unresolved |

## 5. Quality and safety checks

- Visual review: 5/5 pages complete.
- Source SHA matching: 5/5 scoped pages; package-wide: 30/30.
- Both existing models available: PixAI v1 5/5; Camie v2 5/5.
- Watermarks: none detected on the five reviewed pages.
- Source R18/R18G flags: none; all five reviewed as general content.
- Normalized tags: vocabulary-verified, no category 3/4 tags, no deprecated-unmapped tags, and no zero-post-count tags.
- Character identity: zero confirmed named IP characters; one book-cover work remains unresolved rather than guessed.
- Pages with rejected model identity candidates: 3/5. These were recorded with explicit reasons.

## 6. Remaining limitations

1. The two figures in work `129838384` are unnamed in the available Pixiv source. Their identities and copyright group remain unresolved; the model’s unrelated IP candidates were rejected.
2. The offline vocabulary snapshot does not include Danbooru Wiki body text. Resolution is based on the pinned SQLite vocabulary, aliases, categories, deprecation state, and post counts.
3. High-confidence and materially disputed model candidates were individually reviewed. Remaining low-score raw model outputs are preserved in the shared source `raw.jsonl`; this report does not claim every low-score candidate was independently adjudicated.

## 7. Submitted files

- `task.json`
- `recovery.json`
- `checkpoint.json`
- `refined.jsonl`
- `normalized.jsonl`
- `search_zh.jsonl`
- `report.md`

**All 5 scoped pages are complete. No further worker-side work is pending; awaiting Coordinator acceptance.**
