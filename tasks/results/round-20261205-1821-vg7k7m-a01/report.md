# Worker result report — round-20261205-1821-vg7k7m-a01

## Result

- **Status:** completed; ready for Coordinator acceptance
- **Worker:** `worker-202612051238-5kep6v`
- **Author:** `25662926` (`_`)
- **Scope:** work `78245087`, page `0` only
- **Page key:** `78245087:0`
- **Primary focus:** character
- **Character:** Kagura Nana (`kagura_nana`), confirmed
- **Final normalized general tags:** 62
- **Watermark:** none; the small corner signature is not a watermark under the project rule

## Source and image evidence

- Original Pixiv metadata: `metadata/pixiv_downloads/_ (25662926)/78245087_p.json`
- Pixiv title: `神楽七奈`
- Original tags: `神楽七奈`, `バーチャルYouTuber`, `VTuber`, `女の子`, `魅惑のふともも`, `シャツ`, `かわいい`, `カグラナナ`
- Original caption: `狗妈 做了一个幸福的梦(˶˚ ᗨ ˚˶) / 幸せな夢を見ました。`
- Image: `78245087_p0.png`, 1400 × 1980, RGB PNG
- Image SHA-256: `d1eb81f62a8d54af9a45163e3081b444407d34de593494fa2a416ad925bf89fd`
- The original page was actually decoded and visually inspected. The package contained exactly one in-scope page; no out-of-scope page was annotated.

## Resource verification

- Fixed manifest SHA-256: `1b0278c673440d25b2c760b9c4f89acf6f271f89706bd4b9a10fea934db5fef5`
- Preflight artifact `15928206650`: SHA-256 verified; preflight status PASS; 11 raw shards verified; both PixAI v1 and Camie v2 rows succeeded.
- Package artifact `15928440846`: outer artifact SHA-256 and ZIP CRC passed; recovered package archive SHA-256 and ZIP CRC passed; manifest volume set/size/SHA, page paths and image count matched; actual PNG decode passed.
- Fixed vocabulary artifact `15849504196`: outer SHA-256 passed; release version `danbooru-vocab-2026-12-03-v1`; compressed asset SHA-256 and uncompressed SQLite SHA-256 passed; SQLite integrity check returned `ok`.
- Every final general tag was resolved as an exact active vocabulary entry; `kagura_nana` is exact category 4, `indie_virtual_youtuber` exact category 3, and `highres` category 5.

## Visual decisions

The illustration shows one pale blue-white-haired girl with pink gradient hair ends, a side braid, ahoge, a black bow and bell, closed eyes, a soft smile and blush. She lies on her side on bedding, leaning against a large antlered stuffed animal and touching its face. She wears an oversized white long-sleeved shirt; pink frilled underwear and a white thigh wrap are visible.

- The main subject is the girl, not the plush.
- The character identity is supported by the Pixiv title and Japanese name tags; the Camie character candidate is corroborative only.
- The plush is tagged generically as a stuffed animal with antlers. Its exact species is not asserted.
- The white wrap is retained as `bandages` / `bandaged_leg`.
- The underwear is pink and frilled; `no_pants` and `red_panties` are rejected.
- The hair is pale blue-white with pink gradient ends; `grey_hair` is rejected.
- Horns are rejected because the protrusions belong to the plush and are antlers.
- The small upper-left signature is not a large watermark; `watermark.present=false`.
- Model rating scores indicate sensitive content. Visual assessment is sensitive but non-explicit; the preflight did not identify this work as R18/R18G.

## Output files

- `refined.jsonl`
- `normalized.jsonl`
- `search_zh.jsonl`
- `checkpoint.json`
- `task.json`
- `report.md`

## Unresolved item

The plush's exact species is not established from this image, so no `reindeer` tag is asserted. This does not block the page result.
