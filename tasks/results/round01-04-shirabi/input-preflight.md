# Round 01 Task 04 — Worker input preflight (not final visual results)

- Worker: `worker-round01-04-shirabi`; claim commit `afb463d96f7fd672feea3989d52db810beb51488`
- Scope: しらび (216403), Package `216403-5f59f1f68a7c-0001`, 8 works, 24 static pages, one volume. No other author or scope.
- Baseline: `f44cb5bdfe4c294317205fb4591259dcc9191274`; full Manifest SHA pinned in Round 01 plan `1b0278c673440d25b2c760b9c4f89acf6f271f89706bd4b9a10fea934db5fef5` (coordinator preflight validated full manifest; Worker independently validated shared subset and whole input Artifact hash).
- Input run 47182603845, artifact 15765180092, downloaded via GitHub connector, actual file 514666 bytes; SHA-256 `be2c1eb020cfd9cca6da3ca63883b75e550925837ea1b6e0c29048c41625fd55` matches plan, outer ZIP CRC passed.
- Extracted only tasks/round01-04-shirabi/; 8 original Pixiv JSON, exact package-manifest JSONL subset, raw.jsonl, preflight.json. Read original titles, tags, descriptions before images. Source work ratings: no R-18/R-18G in original tags; source_age_rating null on all 24 raw records. Both models have 24/24 status ok; 24 unique (work_id,page,path) keys exactly match subset Manifest. Model sensitive scores are not final judgments; actual page review still required.
- Package archive expected size 18,800,214 bytes, SHA-256 `785406e84bb8c666a03b347fe7388dacbb055c4d9eacdb4f2c69c3df45f4de31`; one volume of same size and hash. Not yet retrieved by this Worker.

| Work ID | Pages | Source subject/context (not confirmed page identities) |
|---|---:|---|
| 58195544 | 1 | FGO summer festival Craft Essence |
| 60227745 | 3 | FGO Santa/reindeer illustrations |
| 61321475 | 1 | Fate / Tohsaka Rin |
| 76881744 | 8 | 86 light novel art, vols 5–7 and extras |
| 86306929 | 1 | Original illustration |
| 87812019 | 1 | Original Valentine's illustration |
| 88096398 | 1 | Witch on the Holy Night / Kuonji Alice |
| 89115945 | 8 | 86 anime countdown art |

## Offline vocabulary

Run 47183481598, Artifact 15763043373, downloaded 92,813,928 bytes. ZIP actual SHA-256 `d1ff6a63889902af87b3bf4b3b2df49eaf67d86fa83b5699a41773b46e2e665c`, CRC passed. Extracted zstd SHA `8ba9d9c0e93cc6ef142ac06508dbcfbf0e5cd608291b8ec2a655cc73fabd1fac`; decompressed SQLite SHA `8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2`. Both match manifest. Executed staged query.py check, status ok, version danbooru-vocab-2026-12-03-v1; 1,875,800 tags, Wiki pages omitted. Executed actual offline name candidate lookup on 66 distinct raw character/copyright and contextual terms; this is name preparation only, not visual identity confirmation. No new inference.

## FIFO checkpoint

No verified cache entry for own Package. CAS append commit `551be25015ec728f8bc4463536e8db08bb4347cc` assigned ticket 4 request `r-round01-04-shirabi-4`. Claim status waiting_retrieval commit `3f71dcdabd58657f3d3c9e8058a75d506eb74f52`. At last observation ticket 2 active, ticket 3 ahead; ticket 2 actual Action run 47273322277 in_progress. No own request file created, no own retrieval Action started. No image pages visually reviewed, no refined labels or final caption output. Do not count this preflight as completed or submitted. On resume verify own claim and FIFO request; only the active owner triggers the immutable request. Then verify actual downloaded archive, source image hashes and page paths, perform pagewise V1.2 annotation, and submit results. No branch creation, shared infrastructure change, or coarse inference repeated.
