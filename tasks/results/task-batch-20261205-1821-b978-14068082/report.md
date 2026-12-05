# Worker result report

- Task: `task-batch-20261205-1821-b978-14068082`
- Round: `round-20261205-1821-vg7k7m`
- Author: 儚音 (`14068082`)
- Worker session: `worker-gpt6-20261205-1235z-b978-14068082`
- Status: ready for Coordinator review
- Scope completed: 2 works / 2 pages

## Page results

| Work ID | Page key | Confirmed identity | Primary focus | Large watermark |
|---|---|---|---|---|
| 79053224 | `79053224:0` | Kagura Nana (`kagura_nana`) | character | No |
| 94481734 | `94481734:0` | Ghost Belle & Haunted Mansion (`ghost_belle_&_haunted_mansion`) | character | No |

## Curation decisions

- **79053224:** Retained the source-supported Kagura Nana identity and `indie_virtual_youtuber` copyright grouping. Rejected the unsupported `nijisanji` and `original` candidates. High-confidence pantyhose/thighband predictions were rejected because the relevant legwear is not visible clearly enough in the image crop.
- **94481734:** Mapped the Japanese source name `屋敷わらし` to the active English Danbooru Character tag `ghost_belle_&_haunted_mansion`; retained `yu-gi-oh!` as the copyright tag. Rejected the false-positive Rozen Maiden / Idolmaster predictions and the unsupported `kanda_done` artist prediction. Replaced deprecated-unmapped `black_footwear` with active `black_shoes`.
- Both pages have explicit character dictionaries and `[key|natural-language-reference]` caption mappings. Chinese search tags and captions remain separate from English training tags.
- Neither page contains a large appearance-obscuring watermark. Small signatures or logos are not inferred where none are visible.

## Resource and validation evidence

- Preflight Artifact `15928765304` (run `47509642315`): downloaded; CRC and preflight report passed; both PixAI v1 and Camie v2 raw rows are present for both pages.
- Package Artifact `15928785606` (run `47509642324`): downloaded; outer ZIP CRC passed; package Manifest and verified-volume set matched; reconstructed archive SHA-256 `afe45c9c8cddd7be6898208f93dfb3643023086b9faa384317f0734e2949411f`; inner ZIP CRC passed; exactly two expected page files found.
- Image decode: `79053224_p0.jpg` decoded as JPEG 3480×3508, SHA-256 `285eb546e77561f01468f5c9c5b6886acc35976cf6967f5a45613fb68858db06`; `94481734_p0.jpg` decoded as JPEG 2480×3508, SHA-256 `d0b990f8134a93ad2c6266280d78d8d61931129569295b948a32f2bd38593271`.
- Pinned vocabulary Artifact `15932654915` (run `47521386256`): artifact digest and compressed asset SHA-256 verified; decompressed SQLite SHA-256 `8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2`; SQLite integrity check and vocabulary `check` command passed for `danbooru-vocab-2026-12-03-v1`.
- All final tags resolve to active exact vocabulary entries. Character and copyright categories were checked separately. No final deprecated-unmapped tags or unresolved candidates remain.
- Refined, normalized, and Chinese-search outputs each contain exactly the two assigned page keys with no duplicates or omissions. Character placeholders resolve to the corresponding per-image dictionary keys.

## Output files

- `task.json`
- `refined.jsonl`
- `normalized.jsonl`
- `search_zh.jsonl`
- `checkpoint.json`
- `report.md`

No Quark Action, FIFO request, or additional package retrieval was initiated by this Worker.
