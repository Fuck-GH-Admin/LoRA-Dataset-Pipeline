# Worker result report

## Submission

- Task: `task-batch-20261205-1821-b978-14082155`
- Round: `round-20261205-1821-vg7k7m`
- Author: `14082155`
- Work/page: `66425117:0`
- Worker: `worker-gpt6-20261205-1241z-14082155-v14`
- Status: complete; ready for Coordinator acceptance

## Scope and source evidence

Exactly one page was in scope: `66425117:0`. The preflight Artifact passed with one metadata record, one raw model row, and both PixAI v1 and Camie v2 statuses `ok`. The original Pixiv title is `フォスフォフィライト`; source tags are `フォスフォフィライト`, `宝石の国`, `宝石の国5000users入り`, and `合金フォス`.

## Artifact and image validation

- Preflight Artifact: ID `15928765304`; outer ZIP CRC passed.
- Package Artifact: ID `15928682567`; outer ZIP CRC passed.
- Package: `14082155-2f5b7fdc0813-0001`; one original volume, 445,987 bytes, SHA-256 `80d7a01a5659c07ecad8a9b7f8c671ef69729851b18125b175d2ec91841a8c32`.
- The volume record exactly matches the manifest and the complete archive size/SHA-256. The recovered ZIP passed CRC validation.
- Manifest expected one image at `ㅤㅤㅤㅤ (14082155)/66425117_p0.jpg`; one image was recovered.
- Image SHA-256 `dfca64affa3854abe383dcbaea387764155c986bd9cbaf1c4d5294967d42397c` matches the raw JSON record; JPEG decode and full pixel load passed at 2357×1767.
- Recovery script blob: `7284e0109426504616c954df7569088a32aeb4fe`; helper functions were sourced from `scripts/quark_package_export.py` blob `55c17987c06e9efc7bb7bfc6be59165a32502beb`.

## Visual refinement

The page is a single Phosphophyllite figure lying on their back, shown in profile. The visible features include aqua crystal hair with star-like highlights, green eyes, a gem uniform, a white shirt, dark shorts and tie, a gold-colored alloy section, a small turquoise gem-like object, a grey background, and a gold-toned ground. The subject is the character, not the background.

Character identity is confirmed as Danbooru character tag `phosphophyllite` (category 4), with `houseki_no_kuni` as the associated copyright tag (category 3). The Pixiv source tag `合金フォス` supports the alloy-form description. The more specific `phosphophyllite_(ll)` variant is not sufficiently established and is not asserted.

The final general-tag list has 31 validated category-0 tags. `highres` is separately retained as category-5 metadata. Character and copyright tags are preserved in `characters` and `danbooru_tags`, not mixed into `normalized_tags`.

## Candidate corrections

- Kept the correct identity, series, gem uniform, solo composition, and pose candidates from the two models.
- Rejected `1other` and `other_focus`: only one visible character is present.
- Rejected `amputee` and `severed_limb`: no clearly detached limb or graphic injury is visible.
- Rejected `green_hair`, `blue_eyes`, `rainbow_eyes`, and the redundant `aqua_eyes` alternative; aqua hair and green eyes are the clearer descriptions.
- Rejected `parted_lips`, `looking_at_viewer`, `glowing_hair`, `glowing`, `cracked_skin`, `crack`, `tears`, `shards`, `bug`, and `dissolving` where the actual page does not support them.
- Retained `on_floor` rather than the duplicate `on_ground`. Conflicting crop candidates `full_body` and `knees_up` were not retained.

## Rating and watermark review

The Pixiv source record has no age-rating field. PixAI predicts `rating:s=0.877372`; Camie predicts `rating_sensitive=0.918187`. These are model signals, not source rating facts. Direct visual review found the figure clothed and no visible nudity, sexual activity, blood, or graphic injury; this page is not tagged R18/R18G. The image has no obvious large watermark; `watermark.present=false`.

## Vocabulary validation

The shared vocabulary artifact was verified against `danbooru-vocab-2026-12-03-v1`: compressed asset SHA-256 and decompressed SQLite SHA-256 matched the pinned manifest; SQLite `integrity_check` returned `ok`. All 34 selected character, copyright, general, and meta tags resolved exactly with their expected categories. No aliases or unmatched final tags were used.

## Output coverage

- `refined.jsonl`: 1 record
- `normalized.jsonl`: 1 record
- `search_zh.jsonl`: 1 record
- `checkpoint.json`: exact page-key coverage; no remaining pages
- `task.json`: task and evidence metadata
- `report.md`: this report

Expected and observed page keys are both exactly `66425117:0`; there are no duplicates or omissions. This Worker submits the task and does not mark it completed.
