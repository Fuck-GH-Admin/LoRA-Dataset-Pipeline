# Worker result — task-batch-20261205-1821-b978-14069924

## Result

- Author: betock＠DL同人発売中 (14069924)
- Work: 87915756 — ここ学校だよ…？
- Scope: 2 static pages; page keys `87915756:0` and `87915756:1`
- Status: complete; ready for Coordinator acceptance
- Worker: `worker-gpt6-20261205-1796474431297-14069924`

## Resource and integrity checks

- Coordinator preflight Artifact: run `47509642315`, artifact `15928765304`; task-specific preflight status `pass`, 2 static pages and 2 raw rows. Both PixAI v1 and Camie v2 records are `ok`.
- Package Artifact: run `47509642324`, artifact `15928735844`; outer ZIP CRC passed.
- Pinned package: `14069924-729e67ee602a-0001`; reconstructed archive size 7,192,235 bytes and SHA-256 `92318ec21670d23971b0d1e58fa4eabedd86e7d3b33dbb3b41c9edfe4d8ceddb`, matching the fixed Manifest.
- Inner ZIP CRC passed; exactly two image members were present and matched the two Manifest page paths. Both images decoded successfully. Extracted image SHA-256 values match the raw input records:
  - Page 0: `6188cff4f3ebb3848589675b73de05d109a6c984c161f2a3ba8e32fb0cc4c9ea`
  - Page 1: `bc4cdafe4d1724cf304679dc53d728aba422f35f0451bf2a2ac1bbf35f042157`
- The pages have nearly the same pose and composition but distinct image hashes and slight tonal/rendering differences. Both were opened and reviewed independently; neither was deduplicated or omitted.

## Visual annotation

Both pages depict two original schoolgirls in white long-sleeved collared shirts, blue bow ties and grey pleated skirts. The light-blonde girl sits in front, blushing with her mouth slightly open; the ash-grey-haired girl leans close from behind and hugs her around the waist. The rear girl smiles and looks toward the front girl. The background is a simple pale blue field.

The source Pixiv title, description and tags were read before visual review. The source description mentions an after-school classroom, but the actual images contain no visible classroom elements; the captions therefore describe the visible pale-blue background rather than inventing a classroom setting.

Primary focus is `character`: the two girls and their embrace dominate the frame. The original Pixiv tag `オリジナル` supports original characters, but no named character identity is evidenced. The `characters` dictionaries remain empty and `character_identity_status` is `original`; no names or character placeholders were invented.

## Candidate reconciliation

- Kept the supported two-girl, yuri, back-hug, school-uniform, clothing, hair, eye-colour, expression, sitting, framing and background candidates.
- Added `grey_skirt` from direct visual review; the skirts are charcoal/grey rather than black.
- Consolidated redundant candidates: `multiple_girls` into `2girls`, `hug` into `hug_from_behind`, and generic bow candidates into `blue_bowtie`.
- Rejected unsupported model suggestions including `hand_under_clothes`, `groping`, `sweat`, `sweatdrop`, `holding_another's_wrist`, `looking_at_viewer` and the incorrect hair/eye/skirt alternatives.
- Selected `rating:g` after direct inspection: both girls are fully clothed and there is no nudity or explicit sexual contact. Camie's sensitivity score was retained as model evidence, not treated as a visual fact.
- No large watermark is visible on either page. Small signatures/logos are not inferred; both watermark objects are `present:false`.

## Offline vocabulary validation

- Pinned vocabulary: `danbooru-vocab-2026-12-03-v1`
- Shared verified vocabulary Artifact: run `47521410790`, artifact `15933661461`
- Compressed asset SHA-256: `8ba9d9c0e93cc6ef142ac06508dbcfbf0e5cd608291b8ec2a655cc73fabd1fac`
- Uncompressed SQLite SHA-256: `8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2`; SQLite `integrity_check` returned `ok`.
- All 28 retained tags resolved as exact, non-deprecated entries; 0 aliases were needed, 0 unresolved tags remain.
- `high_school_girl` is an exact, non-deprecated baseline entry with post_count 0. It is retained because the original Pixiv metadata explicitly identifies a high-school girl; this low-frequency status is recorded rather than hidden.

## Coverage and final checks

- Expected page keys: 2
- Completed page keys: 2
- Missing / duplicate page keys: 0 / 0
- Image hashes and decoding: pass
- English and Chinese captions: present for both pages
- Character references: no placeholders; empty dictionaries are intentional
- Vocabulary names/categories and watermark objects: pass
- Unresolved items: none

No coarse model was rerun, no Quark Action was triggered, and no resource was independently re-fetched. All results are based on the Coordinator-prepared Artifacts and the pinned Manifest.
