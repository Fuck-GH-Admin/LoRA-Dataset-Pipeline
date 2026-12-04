# Round 02 Worker Report — round02-03-shirabi-01

**Status:** checkpoint 01 — pages 0–4 durable; pages 5–7 remain pending.

## Scope
- Author: しらび (216403)
- Work: `76881744` — `86-エイティシックス-`
- Exact page keys: `76881744:p0` through `76881744:p7` (8 pages)
- Assigned package: `216403-5f59f1f68a7c-0001`

## Verified inputs
- Shared input Artifact `15765180092`; SHA-256 verified; preflight pass.
- Shared Package Artifact `15828152987`; outer ZIP SHA-256 verified. The recovery entrypoint validated the pinned package-manifest entry, archive size/SHA, ZIP CRC, 24 image members and 24 expected pages.
- All 8 assigned page files independently matched their raw-input SHA-256 and decoded successfully.
- Pinned Danbooru vocabulary `danbooru-vocab-2026-12-03-v1`; compressed asset and SQLite hashes verified; SQLite integrity check and query smoke tests passed.
- Reused existing PixAI and Camie predictions; no coarse model rerun or additional model.

## Durable page results (0–4)
| Page | Visual reading | Correction |
|---:|---|---|
| 0 | Shin and Lena outdoors | Refined clothing, interaction and landscape; no watermark. |
| 1 | Multi-panel 86 cover collage | Only two large portraits named; small panels left unnamed (`partial`). |
| 2 | Volume 6 cover with Shin and Lena | Rejected Camie's `fujimaru_ritsuka_(male)` false positive. |
| 3 | Volume 7 cover: Lena in red dress dancing with Shin | Added red dress, long gloves, dancing and hand-holding. |
| 4 | Six-character winter group around a snowman | Rejected Fate/Zero and false `shinei_nouzen`; mapped Lena, Anju, Theo, Raiden, Frederica and Kurena. |

## Source-tag and watermark handling
Pixiv work-level tags are preserved but not blindly copied into page-level training tags. `オリジナル30000users入り` is a Pixiv popularity/category tag here, not evidence that the depicted 86 characters are original characters. Artist attribution is fixed to しらび from source metadata; model artist alternatives were rejected. No watermark was detected; visible title, publisher and 86 logo elements are part of the original cover/layout.

## Resume point
Pages 0–4 are committed. Resume at `76881744:p5`; pages 5–7 remain pending. Do not redownload, rerun coarse tagging or modify shared inputs.
