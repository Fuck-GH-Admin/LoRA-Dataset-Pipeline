# Worker visual refinement report — b-20261206-f62c9a-pkg-6414412-1

- Round: round-20261206-0906-k8m2qv
- Author: ふぃーる (6414412)
- Worker: worker-20261206-v15-c471e83a-93f2-4b50-b782-1bfaa3718ee7; worker epoch 1; author claim epoch 1
- Protocol module pinned to 0d49f5feb913bdaa16d7b6b734d3dc3d6cf953ca; base commit abb266fc6acb230b25084e1cf3dc233939f2fd3b
- Assigned/completed: 20/20 static pages, 20 distinct works; no duplicate/missing page keys.
- Input source: pixiv-dual-20261203, both original models OK on all 20 rows; no re-inference.
- Vocabulary: danbooru-vocab-2026-12-03-v1; compressed and SQLite SHA-256 checked; integrity_check OK; all selected tags resolved individually in the offline snapshot, and non-general category conflicts excluded from normalized English training tags.

## Artifact evidence

Package Artifact 15980630215 (38,104,888 bytes) and preflight Artifact 15980555341 (252,217 bytes) downloaded from the Coordinator's published author claim. Outer SHA-256 and ZIP CRC verified; scoped manifest and preflight report tied to round manifest SHA-256 1b0278c673440d25b2c760b9c4f89acf6f271f89706bd4b9a10fea934db5fef5. Recovered archive size 38,092,285 bytes, SHA-256 b4391190a51aa92cc1464bb13d5ddd0d4fd56ba9b77009f3b3ed56cb6a944a19, one verified volume, inner ZIP CRC and safe path checks passed. All 20 original images decoded; per-page SHA-256, size and dimensions match raw rows. Used the pinned recovery script and required helper definitions transcribed from the same GitHub commit into the local sandbox because raw GitHub DNS was unavailable; no Quark/FIFO request was initiated. Shared vocabulary Artifact 15949459080, verified SQLite hash 8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2.

## Visual review

Read original Pixiv tags, title and caption for each work, directly viewed all 20 image pages (five-image contact sheets plus individual views where needed), checked independent model candidates, manually wrote English and Chinese captions and tag groups, and applied vocabulary resolution deterministically. Focus counts: {"scenery":9,"balanced":9,"character":2}. One no-human landscape (88797782) corrected false people candidates. 18 unnamed original figures, one confirmed illustrated fictional virtual character (105447304: KAF, canonical character category 4 and copyright category 3; explicit c1 references in both captions), one no-character image. No large extraneous watermark; small artist/copyright notices and intended art-book title typography are not watermarks. 131903675 and 141371150 kept as separate source works with distinct hashes; cover text described for latter. Unsupported franchise guesses discarded. No images modified or removed.

## Normalization and outstanding candidates

- 74542351:0 dark_hair: deprecated_unmapped — Deprecated without an active alias in the fixed vocabulary; visual hair color retained in captions.
- 83564584:0 dark_hair: deprecated_unmapped — Deprecated without an active alias in the fixed vocabulary; visual hair color retained in captions.
- 99213500:0 cumulus_cloud: unmatched — No exact or active-alias match in fixed snapshot; visual detail retained in captions.
- 100166245:0 cumulus_cloud: unmatched — No exact or active-alias match in fixed snapshot; visual detail retained in captions.
- 129487065:0 light_brown_hair: deprecated_unmapped — Deprecated without active alias in fixed snapshot; light hair color retained in captions.
- 139179287:0 wet_sand: exact — Fixed snapshot resolves wet_sand to a copyright-category entry, not the depicted wet beach. Keep sand, wet_ground and visual description instead; exclude the conflicting name.

Unresolved candidates remain in audit and descriptions as appropriate, never in normalized training tags. Corrected the earlier checkpoint audit classification for dark_hair from unmatched to deprecated_unmapped after precise offline lookup, preserving prior page contents and coverage. All accepted normalized tags are unique and verified general category names. English/Chinese captions, character reference keys and image SHA associations checked; coverage verified by the V1.5 protocol. Checkpoints saved after groups of at most five pages: 5, 10, 15, and final 20; connector transaction call-limit/contention errors during claim and stage changes were checked and retried, not treated as an empty queue.
