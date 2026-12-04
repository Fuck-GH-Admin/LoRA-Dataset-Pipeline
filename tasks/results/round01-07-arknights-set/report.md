# Round 01 visual refinement report — round01-07-arknights-set

**Status: submitted for Coordinator acceptance.**  
Worker: `worker-round01-07-arknights-set`  
Author: 風水 (999809)  
Scope: one complete author scope in the published Round 01 Manifest — one work, 18 static pages, one Package, one volume.

## 1. Delivery summary

- 18/18 original pages retrieved, extracted, visually inspected and refined.
- 18/18 page keys match the claimed scope and fixed Manifest.
- 18/18 image sizes and SHA-256 values match the existing raw model records.
- PixAI v1: 18/18 `ok`; Camie v2: 18/18 `ok`. No model rerun and no additional model.
- All 18 pages are ordinary, non-R-18/R-18G material by source metadata and visual inspection.
- 18 refined V1.2 records, 18 deterministic normalized records and 18 Chinese search records.
- 11 unique confirmed named Arknights characters across 20 confirmed page-level character instances.
- Two pages retain explicit unresolved identity records: page 9 (SilverAsh is only a hypothesis) and page 11 (cropped figure at right; Doctor is only a model candidate).
- Artist signatures are present but non-obstructive on 7 pages.
- All selected ordinary tags and confirmed character/copyright tags resolve against the pinned offline vocabulary. Character (category 4) and copyright (category 3) tags are audited separately and excluded from `normalized_tags`.

## 2. Actual retrieval and byte-level evidence

| Item | Evidence |
|---|---|
| FIFO request | `r-round01-07-arknights-set-5`, ticket 5 |
| Request commit | `cf80f589ce691c96ec839038ff2d984c0ae1b9f7` |
| Action run | [47280179331](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/actions/runs/47280179331) |
| Artifact | 15814679908, 4,584,740 bytes |
| Artifact SHA-256 | `6440c65c27bfe57c4f58d24bb8bc6fb0d352a3585e5466d327799eab65a0ffd1` |
| Package archive | 4,576,821 bytes, one volume |
| Manifest archive SHA-256 | `98becfe80e44b40c554de4055eb86b3fd77605f6eb0b272dd48d33c51363795d` |
| ZIP CRC | Outer Artifact and inner image ZIP both pass |
| Page path/size/SHA | 18/18 exact matches against Manifest and raw JSONL |
| Cache | [Package cache](../../registry/package-cache.json), entry verified and available until 2026-12-05T06:19:16Z |

The Worker obtained the own FIFO active permit, created exactly one immutable retrieval request, verified the resulting Artifact and archive, wrote the shared cache entry and released ticket 5. Ticket 6 was promoted next; no queue bypass occurred.

## 3. Input provenance and source interpretation

Source work: **アークナイツ2021年まとめ** (Pixiv work 95851125). Its original work-level tags include Arknights, Pallas, Angelina, Blemishine, Młynar, Mudrock, Surtr and Specter. The original caption says the artist began playing Arknights around February 2021 and was waiting for Młynar's implementation.

These are work-level hints, not page-level labels. Each page was inspected independently. For example, page 6 and 7 show Młynar even though his name is not in the original Pixiv Tags; the source caption, visual design and model candidates jointly support him. Page 8's Mint, page 15's Blue Poison and page 16's Saga are also retained only where their actual page-specific designs support them.

## 4. Character identity decisions

| Pages | Confirmed page-level identities | Decision |
|---|---|---|
| 0 | Pallas | Both model candidates, original work context and horns/rose design agree |
| 1, 10, 13 | Angelina | Repeated design; page 1 is two views of one girl, not two characters |
| 2, 17 | Specter | Nun/veil design and red eyes; page 17's shark motif further supports Specter |
| 3, 14 | Surtr | Red hair, horns, purple eyes and dark outfit; page 14 includes a sword |
| 4, 5 | Blemishine and Whislash | Two distinct horse-eared characters; page 5 explicitly maps the carried and carrying figures |
| 6, 7 | Młynar | The same named male character in portrait and manga panel |
| 8 | Mint | Cat ears, silver hair, blue eyes, staff and book |
| 9 | unresolved | SilverAsh is a visual hypothesis only; no canonical character tag is emitted |
| 11 | Mudrock; cropped second figure unresolved | Mudrock is confirmed; Doctor is not assigned to a cropped, unidentifiable torso |
| 12 | Mudrock and Blemishine | Mudrock's armored and unarmored depictions are one identity; Blemishine repeats on the right |
| 15 | Blue Poison | Pink hair, blue eyes and hooded outfit; Elite II candidate is not a separate identity |
| 16 | Saga | Five panels show the same chibi character eating; Katou Danzou is rejected |

Whislash's identity and family relationship to Blemishine were cross-checked against the Arknights operator file: [Whislash file](https://arknights.wiki.gg/wiki/Whislash/File), [Blemishine story](https://arknights.wiki.gg/wiki/Blemishine/Story). Mint's feline traits and book/staff design were checked against the [Mint operator page](https://arknights.wiki.gg/wiki/Mint). Blue Poison's character reference was cross-checked against the [Blue Poison gallery](https://arknights.wiki.gg/wiki/Blue_Poison/Gallery). These external references support identity disambiguation; the actual tags and captions remain grounded in the supplied page images.

## 5. False positives and main corrections

- Page 0: rejected `1boy` and `carrying`; only one girl is visible.
- Page 1: `multiple_views` means two panels of the same Angelina, not two girls.
- Page 4: accepted `aunt_and_niece` after identifying Blemishine and Whislash; rejected model `blood` prediction.
- Page 5: retained the two visible identities and princess-carry action; rejected Nearl as an extra third character.
- Page 6: kept Młynar as the main character; did not propagate Blemishine/Nearl/Whislash predictions from faint decorative doodles.
- Page 8: retained Mint; rejected Natsuiro Matsuri. Arrow-like marks around her head are not arrows embedded in the character.
- Page 9: rejected conflicting cross-franchise copyright guesses as facts; left SilverAsh unresolved.
- Page 10: rejected Laffey; visual design and context support Angelina.
- Page 11: rejected Fate/Grand Order copyright guesses; Doctor remains unresolved because only a cropped torso is visible.
- Page 12: merged Mudrock and Mudrock Elite II predictions into one character identity; rejected Nearl as an extra third person.
- Page 15: Blue Poison Elite II is not treated as a separate character.
- Page 16: rejected Katou Danzou; the repeated dog-eared girl is Saga.
- Page 17: rejected Kuzuha and the Camie `original` copyright guess; shark-themed design and both model candidates support Specter.

## 6. Offline vocabulary and data contract

- Vocabulary: `danbooru-vocab-2026-12-03-v1`
- SQLite SHA-256: `8c4021043d275345a1fb63ee8d5f3656b47c04f4d731cf54dcb60e126cab84a2`
- Public Wiki body coverage: omitted (zero). No tag definitions were invented.
- All selected general tags resolve exactly as category 0. Confirmed character names resolve as category 4; `arknights` resolves as category 3.
- `normalized_tags` contains only ordinary visual tags. Character and copyright identities remain in `characters` and `danbooru_tags`, never flattened into the ordinary tag sequence.
- The two unresolved identity candidates are audited but excluded from `normalized_tags`.
- Chinese search tags and Chinese captions are separate from English training tags.
- Captions use explicit `[c1|...]` / `[c2|...]` references only where a character identity is confirmed. No unresolved page uses a placeholder.

## 7. Review samples (11 of 18 pages)

### Page 0

**English:** A [c1|horned girl with long dark-brown hair] wears a dark fitted top, a pale layered skirt, black gloves and dark thigh-high stockings. A red rose sits beside one horn; she smiles with her mouth slightly open and extends one gloved hand while a few petals drift around her against a clean white background. A small doodled speech mark sits near the edge.

**中文：** 一名[c1|头生弯角、留着长棕发的少女]穿着深色上衣、浅色层叠短裙、黑手套和深色过膝袜。红玫瑰别在角旁；她微张嘴微笑，向前伸出戴手套的手，周围飘着少量花瓣，背景简洁留白。画面边缘还有一个小涂鸦符号。

**Characters:** pallas_(arknights)

### Page 1

**English:** Two side-by-side close-up panels show [c1|the same fox-eared girl with brown twin tails, red eyes and a red hairband]. She wears a dark jacket and gloves; in the left panel she lifts both hands near her cheeks with her eyes gently closed, while in the right she smiles toward the viewer. The pale gray background keeps the expression study uncluttered.

**中文：** 两个并排的近景画格描绘[c1|同一名棕色双马尾、红眼、戴红色发带的狐耳少女]。她穿深色夹克和手套；左格闭眼把双手举到脸颊旁，右格则朝向观者微笑。浅灰背景让表情对照保持简洁。

**Characters:** angelina_(arknights)

### Page 4

**English:** Two blonde, horse-eared women lean close together in an affectionate pose: [c1|the woman on the left] wears a pale fur-trimmed cape over a light outfit, while [c2|the woman on the right] has a dark bow, a darker fitted outfit and gloves. Their faces turn toward one another, with a faint blush and a minimal light background.

**中文：** 两名金发马耳女性亲密地靠近彼此：[c1|左侧人物]穿着浅色服装和带毛领的披肩；[c2|右侧人物]戴着深色蝴蝶结，身穿较深色的合身服装并戴手套。两人面向对方，脸颊略带红晕，背景简洁明亮。

**Characters:** blemishine_(arknights); whislash_(arknights)

### Page 5

**English:** A loose monochrome sketch shows [c2|the long-haired woman on the right] lifting [c1|the blonde, horse-eared woman on the left] in a princess carry. The carried woman wears a small cap and a darker outfit, while the carrier has a long cape with a fluffy collar and flowing hair; their legs and horse-like tails overlap in the simple, lightly sketched composition.

**中文：** 一张松散的黑白草图描绘[c2|右侧长发女性]以公主抱姿势抱起[c1|左侧金发马耳女性]。被抱者戴着小帽、穿深色服装；抱人者披着带蓬松毛领的长披风，长发垂落。两人的腿部和马尾交叠，构图简洁，线条保留草稿感。

**Characters:** whislash_(arknights); blemishine_(arknights)

### Page 6

**English:** [c1|A blond, horse-eared man] is shown from the chest up against a white background. Long bangs cover one eye, and he wears a dark jacket over a collared shirt and tie; his expression is reserved. Loose yellow sketch marks and small chibi-like face doodles float around him, including a few hand-drawn speech squiggles.

**中文：** 一名[c1|金发、马耳男性]以胸像形式出现在白色背景前。长刘海遮住一只眼睛，他穿着深色夹克、翻领衬衫和领带，神情克制。周围散布松散的黄色线稿、小型Q版脸部涂鸦和手绘状对白曲线。

**Characters:** mlynar_(arknights)

### Page 8

**English:** A small chibi [c1|silver-haired cat-eared girl] stands on a blank white field, holding a bound book in one hand and a long staff with a pointed ornament in the other. Her black-and-teal coat, pale dress, blue eyes and ribbon accents are rendered in loose, minimal linework, with a few small arrow-like marks around her head.

**中文：** 一名[c1|银灰长发、猫耳的Q版少女]站在留白背景前，一只手拿着系带书本，另一只手握着带尖饰的长法杖。她穿着黑绿配色外套和浅色裙装，蓝眼睛与发带细节以简略线条呈现，头部周围还有几处箭头状小笔触。

**Characters:** mint_(arknights)

### Page 9

**English:** A male figure is drawn in a tilted, full-body pose against a mostly white background. Pale hair spills around a dark face covering; a heavy black jacket with a broad fur-trimmed collar, fitted trousers and a shoulder bag create a layered silhouette. He holds a short knife, while red and dark accent shapes cut through the muted composition. The specific character identity cannot be confirmed from this page alone.

**中文：** 一名男性角色以倾斜的全身姿态出现在大面积留白前。浅色头发从深色面部遮挡物周围散落；宽大的黑色毛领外套、合身长裤和肩包形成层叠轮廓。他手持短刀，红色与深色块面打破整体低饱和画面。仅凭本页无法确认具体角色身份。

**Characters:** unresolved (silverash_(arknights))

### Page 11

**English:** A two-panel chibi comic shows [c1|a horned, heavily armored figure] with a closed helmet in the upper panel, then [c1|the same character in a smaller front-facing form] holding a stack of square materials in the lower panel. A cropped person in a dark coat appears at the right edge beside a speech bubble; small yellow flower doodles and Japanese dialogue decorate the white background. The cropped figure's identity is not visually confirmable.

**中文：** 两格Q版漫画中，上格是[c1|一名戴封闭头盔、头生角的重甲角色]；下格则以[c1|同一角色的较小正面形象]出现，抱着一叠方形材料。右侧边缘露出另一名穿深色外套人物的局部，并伴有对白气泡；白色背景上点缀黄色小花涂鸦和日文对白。右侧被裁切人物身份无法仅凭画面确认。

**Characters:** mudrock_(arknights); unresolved (doctor_(arknights))

### Page 12

**English:** A two-panel height-comparison sketch places [c1|a horned, heavily armored figure] on the left beside [c2|a small blonde, horse-eared girl] on the right in the upper panel. In the lower panel, [c1|the same character] appears in a pale-haired, red-eyed unarmored form, while [c2|the same girl] stands at the right; handwritten height notes sit beside them. The left-side depictions show one character in two forms, not separate people.

**中文：** 两格身高对照草图中，上格左侧是[c1|一名头生角、身穿重甲的人物]，右侧站着[c2|一名金发马耳少女]。下格左侧的[c1|同一人物]换成浅发红眼、未穿重甲的形态，右侧仍是[c2|同一名少女]；旁边写有手绘身高标注。左侧两种形态属于同一角色。

**Characters:** mudrock_(arknights); blemishine_(arknights)

### Page 16

**English:** A wide five-panel chibi strip repeats [c1|the same dark-haired, dog-eared girl] as she eats with chopsticks. Her yellow eyes and small red forehead mark remain consistent across the panels; she wears a purple robe, smiles with an open mouth in several frames, and moves food toward her mouth in a playful sequence. Several bowls and dishes line the counter, with small golden sparkles on the white background.

**中文：** 一条横向五格Q版漫画反复描绘[c1|同一名黑发、狗耳少女]用筷子吃东西。她的黄色眼睛和额头小红印在各格中保持一致，身穿紫色和服式长袍，几格里张嘴微笑，连续把食物送向嘴边。柜台上摆着多个碗碟，白色背景周围点缀金色闪光。

**Characters:** saga_(arknights)

### Page 17

**English:** A [c1|silver-haired girl] leans toward the viewer with bright red eyes and a wide grin that reveals sharp teeth. Both hands are raised beside her face in a claw-like pose, showing dark-painted nails and black sleeves with straps. A small dark shark doodle floats in the clear blue background near the upper corner, reinforcing her shark-themed character design.

**中文：** 一名[c1|银灰长发少女]向观者靠近，亮红色眼睛和咧开的笑容露出尖锐牙齿。她把双手举在脸旁作出爪状姿势，深色指甲和带绑带的黑色袖子十分醒目。清蓝背景上方有一只小型深色鲨鱼涂鸦，呼应角色的鲨鱼主题。

**Characters:** specter_(arknights)

## 8. Output files

- `preflight.md`: fixed input, model and initial vocabulary preflight.
- `vocab-preflight.json`: deterministic lookup summary for 1,243 raw candidate terms.
- `refined.jsonl`: complete V1.2 visual review records, 18 rows.
- `normalized.jsonl`: 18 page-level vocabulary and character audits.
- `search_zh.jsonl`: 18 Chinese captions and retrieval-tag records.
- `task.json`: exact scope, input and retrieval evidence, coverage and validation summary.

## 9. Limitations for Coordinator review

1. Page 9's specific character remains unresolved; SilverAsh is a candidate, not a training fact.
2. Page 11's cropped right-side person remains unresolved; Doctor is a model candidate only.
3. The fixed public vocabulary snapshot omits Wiki bodies, so no tag definitions were used.
4. The recovery wrapper from current main was mirrored into the local work area and run with the deterministic helper subset required by that wrapper; shared repository infrastructure was not modified.
5. This is a single-work author scope exactly as published by the Coordinator; no work or page outside the claim was added.
