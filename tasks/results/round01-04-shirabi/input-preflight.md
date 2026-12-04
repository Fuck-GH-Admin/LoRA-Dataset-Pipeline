# Round 01 Task 04 — Worker input preflight and retrieval checkpoints

- Worker: `worker-round01-04-shirabi`; claim commit `afb463d96f7fd672feea3989d52db810beb51488`
- Scope: しらび (216403), Package `216403-5f59f1f68a7c-0001`, 8 works, 24 static pages, one volume. No other author or scope.
- Baseline: `f44cb5bdfe4c294317205fb4591259dcc9191274`; full Manifest SHA pinned in Round 01 plan `1b0278c673440d25b2c760b9c4f89acf6f271f89706bd4b9a10fea934db5fef5` (Coordinator preflight validated full Manifest; Worker independently validated shared subset and whole input Artifact hash).
- Input run 47182603845, Artifact 15765180092, downloaded via GitHub connector, actual file 514,666 bytes; SHA-256 `be2c1eb020cfd9cca6da3ca63883b75e550925837ea1b6e0c29048c41625fd55` matches plan, outer ZIP CRC passed.
- Extracted only `tasks/round01-04-shirabi/`: 8 original Pixiv JSON, exact package-manifest JSONL subset, raw.jsonl, preflight.json. Read original titles, tags and descriptions before image review. Source work ratings: no R-18/R-18G in original tags; `source_age_rating` is null on all 24 raw records. Both models have 24/24 status ok; 24 unique (work_id,page,path) keys exactly match subset Manifest. Model sensitive scores are not final judgments; actual page review still required.
- Local raw subset SHA-256: `a306d549a31c0639a2c6e09d7abc00fb46dd8507de45ec4851d085eefa2371e7`; Manifest subset SHA-256: `f09c079695974f2e3ff9a8a36a030f59842c7d5299c6ecae0a6a9de7a5dca873`; preflight JSON SHA-256: `3b8da3a17998b55389f457bba5d3ae7fa3d635702e7f167c9b673f81289bcf48`.
- Package archive expected size 18,800,214 bytes, SHA-256 `785406e84bb8c666a03b347fe7388dacbb055c4d9eacdb4f2c69c3df45f4de31`; one volume of same size and hash. Package is not yet recovered.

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

Run 47183481598, Artifact 15763043373, downloaded 92,813,928 bytes. ZIP actual SHA-256 `d1ff6a63889902af87b3bf4b3b2df49eaf67d86fa83b5699a41773b46e2e665c`, CRC passed. Extracted zstd SHA `8ba9d9c0e93cc6ef142ac06508dbcfbf0e5cd608291b8ec2a655cc73fabd1fac`; decompressed SQLite SHA `8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2`. Both match manifest. Executed staged `query.py check`, status ok, version `danbooru-vocab-2026-12-03-v1`; 1,875,800 tags, Wiki pages omitted.
- Executed real offline `resolve` over 467 unique character/copyright candidates from both models' main and extra candidate pools across all 24 pages: 461 exact, 5 active aliases, 1 deprecated-unmapped. This is vocabulary-name preparation only, not visual identity confirmation. A matching category-4 name does not prove the depicted character. Do not copy candidates into final labels without checking the page image.

## FIFO retrieval history

- No valid cache entry existed for this Package.
- Ticket 4 request `r-round01-04-shirabi-4` was promoted to active and immutable request file `tasks/retrieval-requests/r-round01-04-shirabi-4.json` was created in commit `3b03b3da70c75ff8f3da27a4836e1d4271e463c0`.
- Actual main Action Run 47279765360: plan and tests passed; real export failed. The export job attempted Quark browse at directory_step=1 three times; each returned exit=1, code=1007, diagnostic=unclassified. Artifact upload was skipped. Authorization cleanup completed. No Artifact and no original image was received. This is a real retrieval failure, not a successful download.
- Failure was recorded in claim event; ticket 4 was released by queue commit `85014460530b92ab526141345493590688015cbe`.
- A new request `r-round01-04-shirabi-10`, ticket 10, was appended to the FIFO tail. Claim returned to `waiting_retrieval`; no retry Action started without active permission. At last observation ticket 5 was active and tickets 6–9 preceded own ticket 10.
- The failed immutable request file is retained unchanged. Do not reuse it; retry must create a new immutable request only after ticket 10 is promoted to active.

## Current work boundary

- Fixed input Artifact and offline vocabulary are verified.
- Raw source tags and model candidates are prepared; no coarse inference was rerun.
- No original page has yet been visually reviewed. No refined tags, character identities, captions or normalized training labels have been written.
- Do not count this preflight as completed or submitted. Resume the same task and ticket 10; once active, retrieve and verify the actual archive, then inspect all 24 images individually and produce V1.2 results.
- No other author, Package or task is in scope. No branch creation, shared infrastructure change, or raw source mutation.

## Page-level identity candidate watchlist (not conclusions)

The following are model candidate conflicts to inspect after actual image recovery. They are not accepted identities or final labels. Character candidates below resolve to category 4 in the pinned vocabulary, but vocabulary presence and model scores do not establish that a character appears in a page.

- `58195544_p0`: original Pixiv tags mention Artoria Pendragon; Camie strongly proposes Artoria/Saber, while PixAI strongly proposes Scathach, Cu Chulainn, Sakata Kintoki, Fou and female Fujimaru. Resolve against the image; do not carry every high score forward.
- `60227745_p0..p2`: original tags identify Jeanne d'Arc Alter Santa Lily and both Gudako/Gudao. Model predictions vary by page and gender; verify each page separately, especially p2 where both Fujimaru genders appear in PixAI candidates.
- `76881744_p0..p4,p6`: the source identifies the 86 series and lists Vladilena Millizé / Shinei Nouzen. Camie often proposes both, with p4 suggesting the full main cast. Verify visible characters per page; never spread the work-level tags across every page.
- `76881744_p5`: Camie proposes `jill_stingray`, with no corresponding PixAI character candidate and weak source identity evidence. Treat as a likely false-positive candidate until visually checked.
- `76881744_p7`: both models propose Sora Ginko alongside Vladilena, while both also propose copyright `ryuuou_no_oshigoto!` alongside `86_-eightysix-`. Resolve the actual page and any embedded collage/layout; do not assume all are present.
- `89115945_p1,p4`: Camie proposes Tamada Tamaki / Gran (Granblue Fantasy), while PixAI has no character candidates on those pages. These cross-IP predictions need visual rejection or confirmation.
- `89115945_p6`: Camie proposes Shinei Nouzen; PixAI has no character candidate. Check the actual page before assigning identity.
- `86306929_p0` and `87812019_p0`: neither model proposes a character identity. Original tags are original-art / appearance context; do not invent named identities.
- `61321475_p0` and `88096398_p0`: both models agree on Tohsaka Rin and Kuonji Alice respectively, and source tags support those names; still confirm the visible page before setting confirmed identity.

This watchlist is a pre-review aid only. No image has been observed yet in this task, so none of these candidates has been confirmed or rejected by the Worker.
