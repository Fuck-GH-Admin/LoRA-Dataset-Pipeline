# Worker refinement report — 倖月蛍 (25664322)

- Task: `round-20261205-1821-vg7k7m-a02`
- Round: `round-20261205-1821-vg7k7m`
- Worker: `worker-20261205-p77nmhyx`
- Coverage: **7/7 works, 7/7 static pages**
- Source coarse run: `pixiv-dual-20261203`
- Vocabulary: `danbooru-vocab-2026-12-03-v1`

## Resource verification

- Preflight Artifact: `15928206650` (run `47509559210`), preflight status `pass`.
- Package Artifact: `{PACKAGE_ARTIFACT_ID}` (run `{PACKAGE_RUN_ID}`), package `{PACKAGE_ID}`.
- Outer Artifact SHA-256: `{PACKAGE_ARTIFACT_SHA}`.
- Recovered ZIP: `{PACKAGE_SIZE}` bytes, SHA-256 `{PACKAGE_SHA}`; outer ZIP and inner ZIP CRC checks passed.
- Manifest pages: 7; archive image members: 7; all 7 images decoded; all 7 page SHA-256 values match the preflight records.
- Fixed vocabulary cache Artifact `15933661461` (run `47521410790`) was verified; the compressed asset SHA-256 and uncompressed SQLite SHA-256 matched `vocab/manifest.json`, and SQLite integrity/version check passed.

## Refinement summary

| Work ID | Original title | Page | Main subject | Character identity | Watermark |
|---:|---|---:|---|---|---|
| 63564181 | 証は此処に。 | 0 | character | Emiya Shirou, Matou Sakura, Tohsaka Rin | no |
| 63673652 | ﾏﾊﾄﾏ! | 0 | character | Helena Blavatsky | no |
| 63920782 | 施しの英雄 | 0 | character | Karna | no |
| 64400639 | 「両儀式」 | 0 | character | Ryougi Shiki | no |
| 65670526 | 神様がくれた時間は零れる | 0 | character | Karen Hojo | no |
| 65848366 | ロイヤルブランド | 0 | character | Emiya Kiritsugu (Assassin), Fujimaru Ritsuka (male) | no |
| 67311382 | 凶れ── | 0 | character | Asagami Fujino | no |

## Important corrections and quality decisions

- Preserved the three-person composition in work 63564181; the foreground man remains Emiya Shirou per the original Pixiv tag, while the competing Senji Muramasa model candidate was rejected. Sakura and Rin remain separately mapped.
- Work 63673652 is a single Helena Blavatsky image; the small hovering object was not assigned an invented character identity.
- Work 64400639 is tagged as Ryougi Shiki, not Void Shiki; the red sheath is described in captions because `red_scabbard` is absent from the fixed snapshot.
- Work 65848366 retains both Emiya Kiritsugu (Assassin) and male Fujimaru Ritsuka; the false third-character Kotomine Kirei candidate was removed.
- Work 67311382 retains Asagami Fujino and Kara no Kyoukai; unrelated Camie character/copyright candidates were rejected.
- All pages contain small artist signatures only. No page has a visually disruptive large watermark; `watermark` is `{ "present": false, "note": null }` on all seven pages.
- Chinese search tags are separate from English training tags; character and copyright tags are stored separately from `normalized_tags`.

## Remaining unresolved item

- Work 64400639, page 0: `red_scabbard` is not present in the pinned vocabulary. The visual detail is retained in English/Chinese captions and represented with the valid `sheath` and `sheathed` tags. No unsupported term was inserted into normalized training tags.

## Final checks

- Exact page-key coverage: 7 expected / 7 output / 0 duplicate / 0 missing.
- Every output image SHA-256 matches the input manifest.
- Every final Danbooru tag is an exact or active-alias canonical tag in the pinned vocabulary; all general tags are category 0, character tags category 4, copyright tags category 3.
- Every character reference in both captions resolves to the page-local `characters` dictionary.
- No source image was modified; no coarse tagging model was rerun.
