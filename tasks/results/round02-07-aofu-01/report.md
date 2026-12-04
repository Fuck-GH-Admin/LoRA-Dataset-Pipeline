# Round 02 Worker Report — round02-07-aofu-01

## 1. Scope and disposition

- **Author:** 碧風羽 (635526)
- **Package:** `635526-64473ea3d0e8-0001`
- **Works:** `71056106`, `79288120`, `86825657`, `95446418`
- **Exact page keys:** `71056106:0`, `71056106:1`, `79288120:0`, `86825657:0`, `95446418:0`
- **Completed:** 5/5 pages. No scope expansion.

The work was performed from the Coordinator-prepared Package Artifact and shared input/vocabulary Artifacts. No Quark Action was triggered, no FIFO slot was requested, no retrieval was initiated, no coarse-tagging model was rerun, and no new tagging model was introduced.

## 2. Artifact and source integrity

| Resource | Artifact / run | SHA-256 or pinned identity | Result |
|---|---|---|---|
| Round 02 shared inputs | 15765180092 / 47182603845 | `be2c1eb020cfd9cca6da3ca63883b75e550925837ea1b6e0c29048c41625fd55` | ZIP CRC passed |
| Danbooru vocabulary | 15763043373 / 47183481598 | `d1ff6a63889902af87b3bf4b3b2df49eaf67d86fa83b5699a41773b46e2e665c` | ZIP CRC and Zstandard decode passed |
| Decompressed SQLite | `danbooru-vocab-2026-12-03-v1` | `8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2` | SQLite integrity and query checks passed |
| Package Artifact | 15828535967 / 47309112576 | `455c0affa4de18f5f12403e65d3d17aa6221ef0c82e46e9857bcb4f12666f36b` | Downloaded and verified |
| Recovered Package archive | `package-0001.zip` | `4be68399cefdcf318746997bcc15ab310c5ebcf6b094f73c4ad57a0b5df5cee8` | 37,298,536 bytes; CRC passed |

The recovered archive contains 24 image members, matching the pinned package manifest page count. The selected package record was compared with the matching record in the full main-branch `metadata/package-manifest.jsonl` and matched the Round 02 input subset. All five in-scope images decoded successfully and their SHA-256 values matched the corresponding coarse-tag records.

The main-branch recovery wrapper `scripts/recover_quark_package_artifact.py` was executed locally. Its imported helper functions were mirrored from the corresponding main-branch `scripts/quark_package_export.py` source because a local repository checkout was unavailable. The wrapper verified the artifact CRC, package report, manifest archive hash, archive size/hash, expected page paths and extraction. No network retrieval or Quark workflow was used.

## 3. Page-by-page visual decisions

| Page | Focus | Final visual interpretation | Normalized tags |
|---|---|---|---:|
| `71056106:0` | balanced | Wide night seascape; cyan bioluminescence, waves and wet shore are co-primary with the small central girl. | 30 |
| `71056106:1` | character | Companion close-up; retain tear-bright eyes and smile, but not crying or an Idolmaster identity. | 26 |
| `79288120:0` | balanced | Full-figure girl in a flowing yellow-gold, liquid-like dress against a sunset ocean and clouded horizon. Not a swimsuit/bikini. | 34 |
| `86825657:0` | character | Novel illustration: reclining purple-haired princess, Chinese-inspired purple/white dress, roses, butterflies, beetle, dragonfly and small lizard. | 31 |
| `95446418:0` | character | Original cat-eared girl with black hair and curled cat tail, white frilled dress, thigh strap, blue lantern, flowers and water reflection. | 28 |

### Specific correction and ambiguity log

- `71056106:0` and `71056106:1`: Camie v2's Idolmaster Cinderella Girls / Shibuya Rin attribution has no visual or source support. Page 0 keeps scenery/ocean/bioluminescence prominent; page 1 is separately weighted as a character close-up. Page 1 has visible tears but a smile, so `tears` is retained and `crying` rejected.
- `79288120:0`: The dress is a gold-yellow flowing dress with liquid-like folds. Camie's swimsuit, bikini, boots, black-hair, closed-eyes and Fate/Love Live/Matou Sakura candidates are contradicted by the image. The vocabulary has zero-post entries for `golden_dress`, `flowing_clothes`, `transparent_clothes` and `off_shoulder_dress`; these details remain in Caption rather than being forced into training tags. Active `yellow_dress` and `liquid_clothes` are used.
- `86825657:0`: Pixiv's `オリジナル` tag was not treated as proof that the depicted character is an original character. The image prints the novel title and credits 宮野美嘉 / 碧風羽. Shogakukan's official eBook page for the exact title identifies the insect-loving princess 玲琳; the official series page gives the full name 李玲琳. The pinned vocabulary has no canonical character or copyright tag for this identity, so it is stored as `partial` character metadata only, with `canonical_tag: null`; no invented tag or caption placeholder is used. The closed eyes and reclining pose do not prove sleep, so `sleeping` is not retained.
- `95446418:0`: The dominant hair color is black; blue-violet areas are highlights, not a separate blue or multicolored hair region. The pale circular backdrop is not confidently identifiable as the moon. The deprecated `garter` candidate is replaced by active `thigh_strap`. Camie's game/VTuber identity candidates and sexualized tags have no evidence in the image.

## 4. R18 / R18G review

All five source metadata records have no R18 or R18G source tag. Manual full-image review found no explicit sexual content or graphic content on any of the five pages. Camie v2 marked all five as sensitive, while PixAI v1 returned S/G ratings; the Camie rating signal was rejected where it conflicted with the actual fully clothed, non-explicit images. This review does not add R18 or R18G labels.

| Page | PixAI rating | Camie rating | Manual result |
|---|---|---|---|
| `71056106:0` | S (0.973) | sensitive (0.849) | non-explicit |
| `71056106:1` | S (0.960) | sensitive (0.778) | non-explicit |
| `79288120:0` | S (0.644) | sensitive (0.739) | non-explicit |
| `86825657:0` | G (0.708) | sensitive (0.586) | non-explicit |
| `95446418:0` | S (0.989) | sensitive (0.913) | non-explicit |

## 5. Vocabulary normalization and unresolved items

- All retained training tags resolve against the pinned offline vocabulary; aliases are normalized to canonical tags.
- Chinese search tags and natural-language Chinese captions remain separate from English Danbooru training tags.
- `noctiluca` has no canonical vocabulary entry; the visible phenomenon is represented by `bioluminescence`, while the more specific term remains in Caption.
- The four zero-post clothing candidates on `79288120:0` remain caption-only.
- `li_linglin` and `mushi_mezuru_himegimi` are not vocabulary tags; the identified novel-character name and series remain metadata-only.
- `garter` is deprecated/unmapped; `thigh_strap` is used instead.
- No online Danbooru lookup or wiki enrichment was used; normalization is limited to the pinned offline vocabulary.

## 6. Output and validation

- `refined.jsonl`: 5 page records with source metadata, image hashes, visual review, identity decisions, English/Chinese captions, tag candidates, grouped tags, vocabulary audit and watermark review.
- `normalized.jsonl`: 5 matching normalized records; canonical training tags only.
- `search_zh.jsonl`: 5 matching Chinese search records.
- `task.json`: task declaration, inputs and artifact-integrity record.
- `checkpoint.json`: completed-page and recovery state.
- JSONL parsing, exact page-key coverage, duplicate-key checks, normalized/refined consistency, search/refined consistency and normalized-tag audit consistency passed.

## 7. Source references

- Shogakukan official eBook page for `蟲愛づる姫君の永遠`: https://ebook.shogakukan.co.jp/detail.php?bc=094068710000d0000000
- Shogakukan official series page identifying 李玲琳: https://ebook.shogakukan.co.jp/detail.php?bc=094071570000d0000000

Awaiting Coordinator acceptance. This Worker has submitted the complete scoped result and has not accepted or merged its own work.
