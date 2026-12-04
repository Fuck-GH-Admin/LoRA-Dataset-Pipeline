# Round 01 — LAM 完整作者批次（Worker 实际验收）

Task: `round01-02-lam`; Worker: `worker-round01-02-lam`. 仅覆盖作者 17429 的 8 作品、8 静态页、1 Package。

## 实际取回与固定输入

- Claim: 57926faf5c605aad1cfe383c2437bc6be73d76bb。
- 共享输入 Artifact 15765180092 / Run 47182603845，SHA-256、CRC、scope 和 raw 8/8 双模型状态通过；不重新扫描或推理。
- FIFO ticket 2，CAS 发生并发冲突后重读成功，实际 [Run 47273322277](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/actions/runs/47273322277) export job 144841088604 success。下载 Artifact 15812147259（6,724,655 bytes，SHA-256 07ad028fee9b51aa4ad5bd981b8d2488187af7061dddbaba763fe887119086f7，过期 2026-12-05T05:26:39Z）。1 卷、ZIP 双层 CRC、归档 SHA、8/8 文件路径与原图 SHA 全部通过。缓存登记、释放许可及提升 ticket 3 均已提交。详细见 recovery.json。
- 词表固定 danbooru-vocab-2026-12-03-v1，实际查询 SQLite，压缩包与解压文件 SHA-256 一致，integrity_check ok。词表快照 Wiki 正文省略。

## 覆盖与结果

- works: 8
- expected_pages: 8
- observed_pages: 8
- normalized_pages: 8
- caption_en_pages: 8
- caption_zh_pages: 8
- search_zh_pages: 8
- raw_camie_v2_ok: 8
- raw_pixai_v1_ok: 8
- blocked_pages: 0
- source_rating_excluded: 0
- confirmed_identity: 1
- original_unnamed: 5
- unresolved_identity: 2
- tag_candidates: 208
- normalized_visual_tags: 198
- unresolved_tag_occurrences: 7
- unique_queried_tags_in_output_audit: 142

8 张均真实逐页观察；主次、图形构图与配色由 GPT 直接决定。5 张无名原创，1 张确认同人角色，2 张身份未决（其中一张为原创项目）。确认角色和所属作品与普通标签分离。未决与已废弃词不进入普通训练标签，具体替代词和自然语言保留。原始源分级全部未标 R18/R18G；粗标 sensitive 信号不自动等同原始分级，逐页中性描述。没有新增模型。

## 全量展示（不足十张，展示全部八张）

### 93921194_p0 — MIRA

[Pixiv 原作](https://www.pixiv.net/artworks/93921194) · `93921194_p0.jpg` · identity=unresolved

**英文 Caption:** A frontal, centered portrait of a solemn girl with a silver-gray bob, blunt bangs, two hair buns, glowing red concentric eyes and a small white flower hair ornament. She clasps her black-nailed fingers below her chin, wearing a dark robe with a broad pale blue-gray collar. A golden circular halo, fine radial rays, four-pointed stars and outlined diamonds stand against a black marbled background. Large red Gothic MIRA lettering and white handwritten lettering overlap the lower portrait; dotted shading gives it a graphic print texture.

**中文 Caption:** 肃穆的少女居中正面半身像，银灰色短发、齐刘海、双发髻、红色同心圆眼睛与白色小花发饰。黑色指甲的双手交握于下巴下方，深色袍服配宽阔淡蓝灰领口。黑色大理石纹背景衬托金色圆形光环、放射细线、四角星与菱形线框；巨大的红色哥特体 MIRA 标题及白色手写字叠在画面下部，点阵阴影呈印刷质感。

**英文规范标签:** 1girl, solo, short_hair, grey_hair, blunt_bangs, double_bun, red_eyes, hair_flower, black_nails, own_hands_clasped, black_robe, ringed_eyes, black_background, halo, star_(symbol), diamond_(shape), portrait, looking_at_viewer, symmetry, halftone, text_focus, limited_palette, graphic_design, english_text

**中文检索:** 银灰短发、红眼、双发髻、双手交握、光环、放射线、四角星、黑金红配色、哥特字体、音乐海报、网点

**角色与纠错:** 拒绝 Camie 的 nanami_chiaki、pekoyama_peko 与 Danganronpa 系列猜测。；保留小春六花作为未决候选，而非确认角色；光环、标题和网点是有独立视觉作用的元素。；小春六花在离线词表命中 category 4，但仅确认词条，不等于画面角色已确认。

### 98083210_p0 — 酔いどれ知らず

[Pixiv 原作](https://www.pixiv.net/artworks/98083210) · `98083210_p0.png` · identity=original

**英文 Caption:** A centered girl with dark braided pigtails tied in red, blunt bangs, red cross-shaped clips, ringed red eyes and heavy lashes looks directly outward. A small red mark sits under one eye; she holds a cigarette to one side with long red nails, with smoke curling upward. She wears a black high-neck Chinese-style top with gold piping and geometric decorations, a red jacket resting off her shoulders and a red tassel accessory. A deep red brick wall, large glowing Japanese lettering, haze and halftone shading frame the predominantly red-and-black portrait.

**中文 Caption:** 少女居中直视，深色双粗辫由红绳束起，齐刘海配红色十字发夹、红色环形瞳纹和浓密睫毛，眼下有小红点。一侧抬手以红色长指甲夹着香烟，烟雾向上盘旋。黑色中式高领上衣有金色滚边与几何装饰，红外套落在肩部，另有红色流苏饰物。深红砖墙、发光的大型日文、烟雾和网点阴影构成红黑主调的肖像海报。

**英文规范标签:** 1girl, solo, black_hair, twin_braids, blunt_bangs, red_eyes, hairclip, red_nails, cigarette, holding_cigarette, chinese_clothes, high_collar, off_shoulder, red_jacket, tassel, ringed_eyes, x_hair_ornament, smoking, brick_wall, red_background, smoke, portrait, looking_at_viewer, halftone, red_theme, limited_palette, graphic_design, neon_lights

**中文检索:** 黑发、双辫、红眼、十字发夹、香烟、烟雾、中式服装、金边、红黑配色、砖墙、霓虹文字、网点

**角色与纠错:** 拒绝 Camie 的 danganronpa_(series)、danganronpa:_trigger_happy_havoc；原作标识为 MV 原创角色。；中式服装、烟与文字按可见内容保留，避免用版权或演唱者代替角色。

### 100339250_p0 — QUEEN

[Pixiv 原作](https://www.pixiv.net/artworks/100339250) · `100339250_p0.png` · identity=original

**英文 Caption:** A girl with long black hair blowing outward, a fringe partly covering one eye, red slit-pupil eyes and a wide buckled black choker holds a single red rose at her chest. Her blue bodice and large pale-gray puffed sleeves stand against a vivid blue sky with sweeping pale clouds, while red petals drift around her. Angular dark building silhouettes at the edges imply an upward-looking viewpoint. The red-blue contrast, windswept silhouette and dotted shading create a dynamic graphic portrait.

**中文 Caption:** 黑色长发向两侧飞扬的少女，刘海遮住部分眼睛，红色竖瞳，佩戴宽黑色带扣颈圈，胸前持一枝红玫瑰。蓝色衣身与蓬松浅灰袖子映衬高饱和蓝天及掠过的浅色云层，红花瓣飘散四周。画面两侧倾斜的深色建筑轮廓形成仰视空间；红蓝反差、飞扬轮廓和网点阴影使构图富有动势。

**英文规范标签:** 1girl, solo, long_hair, black_hair, hair_over_one_eye, red_eyes, slit_pupils, choker, holding_flower, rose, red_rose, puffy_sleeves, blue_dress, blue_sky, cloud, petals, building, portrait, from_below, wind, halftone, looking_at_viewer, graphic_design

**中文检索:** 黑色长发、红眼、竖瞳、玫瑰、花瓣、蓝天、云层、建筑仰视、红蓝对比、颈圈、泡泡袖、网点

**角色与纠错:** 拒绝 Camie 的 ib_(ib)、ib_(kouri) 等 IP 误认；没有身份锚点。；保留建筑和天空的空间作用，而非将画面处理成纯色背景。

### 123802206_p0 — 天

[Pixiv 原作](https://www.pixiv.net/artworks/123802206) · `123802206_p0.jpg` · identity=original

**英文 Caption:** A black-haired, red-eyed schoolgirl turns her head to the side while her long straight hair streams to the right. She wears a white sailor uniform with a dark collar, red stripes, a red neckerchief, a dark gold-lettered armband and a red flame-shaped earring. She holds a glossy red hannya mask with gold horns, fangs and a gold hoop in front of the lower part of her face. A flat red field and oversized darker red kanji form a bold asymmetric poster.

**中文 Caption:** 黑发红眼的制服少女侧转头部，黑色长直发向右铺展；白色水手服配深色领、红色条纹、红领巾、带金字的深色袖章和红色火焰形耳饰。她在下半张脸前持红色般若面具，面具有金角、尖牙与金色圆环。平坦红色背景、右侧深红巨型汉字组成鲜明非对称海报。

**英文规范标签:** 1girl, solo, black_hair, long_hair, straight_hair, red_eyes, school_uniform, serafuku, neckerchief, armband, earrings, holding_mask, hannya_mask, red_neckerchief, sailor_collar, red_mask, red_background, profile, looking_at_viewer, simple_background, asymmetry, graphic_design

**中文检索:** 黑长直、红眼、水手服、红领巾、般若面具、金角、袖章、火焰耳饰、红色背景、大字、非对称构图

**角色与纠错:** 面具的角不属于角色身体；排除 character horns、fox_mask、respirator 等混淆。；图中是真正手持般若面具，不是佩戴式口罩。

### 124004565_p0 — 羅

[Pixiv 原作](https://www.pixiv.net/artworks/124004565) · `124004565_p0.jpg` · identity=original

**英文 Caption:** A pale-blond, spiky-haired boy crouches forward, grinning with visible teeth and blue-violet ringed eyes. He has multiple gold ear piercings, a decorative gold hairpin, cross-shaped tape over a cheek bandage, a wrapped forearm, black nails and a heavy gold chain necklace. A black jacket with gold dragon-like ornaments, dark high-neck clothing, ripped black shorts and dark shoes with blue accents form his outfit. He holds a glossy cobalt-blue long-nosed tengu mask with gold fangs. A flat cobalt backdrop and large translucent kanji emphasize the graphic silhouette.

**中文 Caption:** 浅金灰色短刺发的少年向前蹲伏，露齿笑、蓝紫色环纹眼睛，佩戴多重金色耳钉、金色发饰、粗金链，面颊创可贴上有黑色交叉胶带，前臂缠绷带，黑指甲。黑色外套带金色龙形装饰，内搭深色高领，破洞黑短裤及蓝色细节的深色鞋。他手持光泽钴蓝色长鼻天狗面具，面具带金色尖牙。平面钴蓝背景与巨大半透明汉字突出人物轮廓。

**英文规范标签:** 1boy, solo, male_focus, blonde_hair, short_hair, spiked_hair, blue_eyes, grin, earrings, multiple_piercings, hairclip, bandaid_on_face, bandaged_arm, black_nails, chain_necklace, black_jacket, shorts, squatting, holding_mask, tengu_mask, black_shorts, torn_clothes, blue_background, simple_background, looking_at_viewer, graphic_design

**中文检索:** 少年、浅金短发、刺发、蹲姿、露齿笑、耳钉、绷带、金链、天狗面具、蓝色背景、金黑蓝配色、大字

**角色与纠错:** 排除香烟、帽子、鼻部创可贴等误标；面具长鼻指向天狗造型，不将其识别为角色本人的鼻子。

### 139487149_p0 — HAPPY NEW YEAR🐴

[Pixiv 原作](https://www.pixiv.net/artworks/139487149) · `139487149_p0.png` · identity=original

**英文 Caption:** A girl with a short black bob, blunt bangs, gold-dotted accents, pointed animal ears and red eyes sits with her knees raised, biting a carrot with green leaves. She wears black nail polish and a loose red-and-black kimono-like robe with broad patterned sleeves, gold floral details and a large bell at her collar. Small round black mascot-like creatures with golden tufts, red eyes and red bows cluster around the border, interspersed with carrots. White negative space on the left contains 2026 HAPPY NEW YEAR lettering and a small artist signature.

**中文 Caption:** 黑色齐刘海短波波头少女抱膝而坐，头发有金色点缀，尖动物耳、红眼睛，咬着带绿叶的胡萝卜，指甲涂黑。宽大的红黑和服式袍服带花纹宽袖、金色花草装饰，领口有大铃铛。周围聚集小型圆形黑色吉祥物，带金色毛簇、红眼和红蝴蝶结，穿插胡萝卜图案；左侧白色留白有 2026 HAPPY NEW YEAR 字样及小签名。

**英文规范标签:** 1girl, solo, black_hair, bob_cut, blunt_bangs, red_eyes, animal_ears, black_nails, carrot, eating, kimono, wide_sleeves, bell, sitting, knees_up, holding_carrot, neck_bell, floral_print, white_background, negative_space, new_year, asymmetry, graphic_design, creature, bow, english_text, signature, 2026, happy_new_year

**中文检索:** 新年贺卡、2026、动物耳、黑色波波头、红眼、胡萝卜、铃铛、和服、宽袖、吉祥物、留白、红黑金配色、签名

**角色与纠错:** 保留胡萝卜而非橙子、苹果、团子；不强判小吉祥物物种或将其计为其他人物。；角落签名属于非遮挡性作者标记；2026/标题是图形内容。

### 140258568_p0 — 「アークナイツ：エンドフィールド」リリース記念イラスト

[Pixiv 原作](https://www.pixiv.net/artworks/140258568) · `140258568_p0.jpg` · identity=confirmed

**英文 Caption:** [c1|A girl] with very long pink twintails streaked in cyan, jagged black horns marked in pink, pointed ears and multicolored irises smiles slightly. A raised black-and-pink gloved index finger rests near her lips and chin. Her glossy futuristic pink jacket has angular dark upturned lapels and armored accents over a pale silvery pleated top. The white ground is interrupted by a wide acid-yellow horizontal band filled with dotted black contour-like lines. Hot pink, cyan and yellow dominate the crisp graphic portrait, with halftone shading.

**中文 Caption:** [c1|少女]有带青色挑染的极长粉色双马尾、带粉色几何记号的锯齿状黑角、尖耳和多彩虹膜，微微微笑。黑粉手套的食指抬至唇边与下巴附近。亮粉色未来风夹克配尖锐深色翻领和装甲式细节，内搭浅银灰褶皱上衣。白底横贯一条酸黄色宽带，内部是黑色点状等高线式图案；亮粉、青和黄色形成鲜明图形肖像，并有网点阴影。

**英文规范标签:** 1girl, solo, pink_hair, long_hair, twintails, multicolored_hair, streaked_hair, horns, pointy_ears, multicolored_eyes, smile, gloves, finger_to_mouth, pink_jacket, black_horns, index_finger_raised, black_gloves, white_background, yellow_background, portrait, looking_at_viewer, halftone, two-tone_background, graphic_design

**中文检索:** 明日方舟终末地、伊冯、粉色双马尾、青色挑染、黑角、尖耳、多彩虹膜、手套、食指、未来感服装、酸黄色、横向色带、等高线、网点

**角色与纠错:** 角色确认采用原作者直接指名与实际造型，不凭粗标单独判断。；拒绝第二人物、金发等不符画面候选，颜色以粉青黄三色关系为主。

### 150578881_p0 — DemVAMPS

[Pixiv 原作](https://www.pixiv.net/artworks/150578881) · `150578881_p0.png` · identity=unresolved

**英文 Caption:** A long-blond-haired, red-eyed girl with blunt bangs sits leaning back on her hands, wearing a black ribbed high-neck, long-sleeved outfit with small gold fastenings. One bent leg and bare foot project forward in exaggerated foreshortening, producing a striking near-to-far silhouette. Black and deep-red abstract shapes, gold hair and details, dotted shading and white DemVAMPS title lettering form a high-contrast graphic poster.

**中文 Caption:** 金色长发、齐刘海、红眼睛的少女坐着，双手向后支撑，穿黑色罗纹高领长袖服装，前部有小金扣。一条弯曲的腿与赤足以夸张透视向前延伸，形成突出的近大远小轮廓。黑色与深红抽象色块、金发和金色细节、网点阴影及白色 DemVAMPS 标题组成高对比图形海报。

**英文规范标签:** 1girl, solo, blonde_hair, long_hair, blunt_bangs, red_eyes, high_collar, long_sleeves, sitting, black_sweater, ribbed_sweater, turtleneck, arm_support, barefoot, red_background, black_background, foreshortening, perspective, halftone, limited_palette, graphic_design, english_text

**中文检索:** 原创动画、DemVAMPS、金色长发、红眼、齐刘海、黑色高领、坐姿、夸张透视、红黑金配色、网点、标题

**角色与纠错:** 原作者原创项目标签与角色姓名候选分别保留；不伪造未证实的 Danbooru 角色标签。；原始评级为空，粗标有 sensitive 信号；仅采用中性画面描述，不推断性意图或角色年龄。；Lavinia 及 DemVAMPS 固定词表查询未命中；不等于线上不存在。

## 未决项与限制

- MIRA：词表存在 koharu_rikka，但声库与具体图中身份不是同一证据；保留未决。
- DemVAMPS：Lavinia 候选未确认；固定词表未命中，不写伪造角色标签。原图源分级无 R18，保持中性构图描述，保留模型敏感信号供验收。
- 固定词表的弃用词/未命中、有效别名见 vocab-audit.json / reviewed.jsonl，非训练标签。
- 本地容器直接访问 raw GitHub DNS 不可用；已阅读仓库恢复脚本，实际使用 task-local 等价确定性归档验证（ZIP、哈希、页路径、解码），非重复取回或模型层，未修改基础设施。
- 全部图像只留在临时工作区及既有共享 Artifact，未将原图写入 Git。上面原作链接仅作追溯，实际查看的是已恢复原图。

## 交付文件

reviewed.jsonl（完整 V1.2）、normalized.jsonl、search_zh.jsonl、audit.jsonl、vocab-audit.json（真实固定词表查询结果的精简审计）、recovery.json、task.json、visual-review.json（初始直接视觉判断）、checkpoint.json（历史取回检查点）。

本报告由 Worker 提交，最终验收和范围 reservation 释放归 Coordinator。
