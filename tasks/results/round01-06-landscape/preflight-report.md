# Round 01-06 Landscape — interim preflight report

- Task: `round01-06-landscape`
- Worker: `worker-round01-06-landscape`
- State at report: `waiting_retrieval`
- This is an interim input audit, **not** a visual refinement submission.

## Pinned inputs and integrity

| Input | Evidence | Result |
|---|---|---|
| Shared Round 01 input | Run 47182603845, Artifact 15765180092 | ZIP SHA-256 `be2c1eb020cfd9cca6da3ca63883b75e550925837ea1b6e0c29048c41625fd55` verified |
| Task manifest extract | Shared input ZIP | SHA-256 `8c555932bbb9208bb837f731d798d288c5b5f5968ecfb1a4e0882703007c8925` |
| Task raw predictions | Shared input ZIP | SHA-256 `d6b985a892223f365a5387f41964651c6dd55038b7aa342beaf384da1a2785d8` |
| Danbooru vocabulary | Run 47183481598, Artifact 15763043373 | ZIP SHA-256 `d1ff6a63889902af87b3bf4b3b2df49eaf67d86fa83b5699a41773b46e2e665c` verified |
| Compressed vocabulary DB | Shared vocab Artifact | SHA-256 `8ba9d9c0e93cc6ef142ac06508dbcfbf0e5cd608291b8ec2a655cc73fabd1fac` verified |
| Decompressed SQLite | `danbooru-vocab.sqlite` | SHA-256 `8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2`; SQLite `integrity_check=ok` |

## Scope and raw input coverage

- 34 original Pixiv JSON records, 36 unique `(work_id,page)` rows.
- 36/36 PixAI v1 predictions are `ok`; 36/36 Camie v2 predictions are `ok`.
- Every raw image record contains a SHA-256 and decode status `ok`.
- All 36 source Pixiv JSON records have no explicit `R-18` or `R-18G` tag.
- The raw record `source_age_rating` is null for all 36 pages. Therefore source-side rating metadata is unavailable; the absence of R-18 tags is not a visual safety clearance. Eligibility remains pending observation of the actual original images. Model rating scores are advisory and cannot replace visual review.

## Deterministic Danbooru candidate preflight

Union of existing PixAI v1 and Camie v2 native non-rating candidates plus their stored low-score extra candidates. No model was rerun. Resolution was performed with the repository's `scripts/vocab/query.py` in batches of at most 1,000.

| Resolution | Count |
|---|---:|
| Unique candidate strings | 1,044 |
| Exact active vocabulary match | 1,008 |
| Active alias | 15 |
| Deprecated, no active alias | 7 |
| Unmatched | 14 |
| Ambiguous / resolver error | 0 |

Resolved candidate categories (category is the Danbooru category on the resolved record): general 425, copyright 156, artist 160, character 235, meta 47. Category counts are not mutually exclusive semantic judgments across images; they describe the unique resolved vocabulary candidates.

Deprecated unmapped candidates: `black_footwear`, `black_headwear`, `jet`, `light`, `night_sky`, `pilot_suit`, `uniform`.

Unmatched candidates: `year_2008`, `year_2009`, `year_2011`, `year_2012`, `year_2014`, `year_2015`, `year_2016`, `year_2017`, `year_2018`, `year_2019`, `year_2021`, `year_2022`, `year_2023`, `year_2024`. These are absent from the pinned snapshot; do not silently convert them into accepted tags.

Vocabulary resolution is a mechanical lookup only. A match does not establish that a candidate is true of the depicted page. Pixiv work-level tags are retained as evidence, not copied blindly to every page.

## FIFO retrieval

- Package: `3199975-d7fa3a766df0-0001`
- Manifest archive size: 22,952,695 bytes
- Manifest archive SHA-256: `d1ad66aacb565342fef2694c8c5ff373397cb7a199b5c8beb40841844d3a1f59`
- Request: `r-round01-06-landscape-6`, ticket 6
- Enqueue commit: `3aa0b82bd49a0c296f78108ec7b0a1f5110bc103`
- No matching cache entry existed. FIFO capacity is 1; tickets 3, 4 and 5 preceded this request. No retrieval workflow was launched without the active permit.

## Not yet done

- No original image bytes have been retrieved or visually inspected.
- No page has a V1.2 refined tag set, English/Chinese caption, character identity decision or final normalized output.
- Do not mark this task `submitted` or claim visual coverage until all eligible original pages are observed and archive/page hashes are verified.

## Candidate-distribution warning for the visual pass

The raw candidate distributions already show why the models must not determine focus by themselves:

- Pixiv source Tags include `風景` (landscape) and `背景` (background) on all 34 works.
- PixAI native candidates include `scenery` on 36/36 pages, `sky` on 35/36, `fish` on 31/36 and `goldfish` on 28/36.
- Camie native candidates include `1girl`, `long_hair`, `highres` and `commentary_request` on 36/36 pages, while `scenery` and `sky` appear on 35/36.

This is a strong per-author pattern, not proof that every page has a girl or that every page is scenery-only. In the visual pass, establish the actual dominant subject and spatial hierarchy page by page. Small figures, silhouettes, character ears or tails must not automatically displace architecture, sky, water, goldfish, floating structures or other environmental subjects. Conversely, preserve a genuinely prominent character when the original image supports that reading.

### Query runner reproducibility note

The shared vocabulary ZIP contains the pinned `scripts/vocab/query.py` but not the `build.py` source module (only a compiled cache file). The CLI imports only `APP_ID` and `SCHEMA_VERSION` from that module. I fetched the corresponding main-branch `build.py` and supplied those exact constants locally (`APP_ID=0x44425631`, `SCHEMA_VERSION=1`) to run the shared query implementation unchanged. The SQLite database was checked with Python's built-in `sqlite3` module because the system `sqlite3` shell executable is absent; `PRAGMA integrity_check` returned `ok`.
