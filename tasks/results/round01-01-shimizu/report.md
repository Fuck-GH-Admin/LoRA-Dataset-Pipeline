# Round 01 Worker: よー清水（2830609）

- Task: round01-01-shimizu; worker: worker-round01-01-shimizu; base f44cb5bdfe4c294317205fb4591259dcc9191274; schema V1.2.
- Claim commit d06221d847aaa8b4c00a4a8d1a7d3c05f93d90ca; running commit 1843e289fc3fc6286d7778a8fe9bae7b9ffab65e.
- 真实工作区验收：2 Package、2 单卷、5 作品、16/16 静态页；所有外层/内层 ZIP CRC、归档大小与 SHA-256、单卷字节 SHA-256、Manifest 路径、原图尺寸及粗标图像 SHA-256 全部匹配。两模型各16/16 ok；没有新模型或重跑。作者两个目录均覆盖。原始作品无 R18/R18G 标记；逐页观察确认适合本轮普通视觉验收。
- 复用普通 Artifact 15763356444（Run 47181180475）与15763806470（Run 47182830386），不新建取回请求、不占 FIFO。共享输入15765180092与词表15763043373的外层SHA验证通过；压缩词表、SQLite哈希和 query.py check 通过。
- 词表：danbooru-vocab-2026-12-03-v1；候选逐词查询真实 SQLite，保留有效精确词/有效别名，零帖、废弃、未命中候选单列、保留于 Caption。全部英文普通标签不含角色或版权身份字段；中文只用于搜索。

## 质量要点

- 50661961:p0 — scenery：街景与高耸建筑主导，人物提供尺度。拒绝宝可梦、Steelix、Pikachu 和性别推断；不把反光路面等同于正在下雨。
- 58699648:p0 — scenery：室内结构优先，角色次要；画面无佩戴的尖顶巫师帽，不因标题机械加witch_hat；梯子非楼梯。
- 59242266:p0 — scenery：机械队伍及城市为主体；不把飞行器误判为水船，不确认具体枪械、列车或人物身份。
- 66965508:p0 — balanced：环境和近景人物并重；原始作品明确原创，排除 Girls und Panzer；自行车不是水上交通工具。
- 92191526:p0 — mixed：封面排版和景物/角色同为内容；腰封是出版排版而非大水印。与p1为同图不同版式；不确认最终幻想身份。
- 92191526:p1 — mixed：同p0画面但腰封缺失、下部服装更完整；不得机械复制；未确认最终幻想作品归属。
- 92191526:p2 — scenery：巨型机械与废墟景观占主导；远景人物不可消歧，拒绝Pokemon角色；左侧版面黑边保留。
- 92191526:p3 — scenery：主体为冰晶建筑；不认定Granblue Fantasy或人物武器；保留画集白边。
- 92191526:p4 — mixed：按两幅分别理解，不把雪山与鹿拼成一个场景；飞行器非普通单一热气球；未知角色不猜IP。
- 92191526:p5 — mixed：左幅与66965508同画面复用，右幅不同场景；不使用全页1girl/solo计数；右幅身份未知。
- 92191526:p6 — balanced：企鹅与极地建筑、天空共同主导；粗标Madoka/Marisa无充分证据，不写角色名；避免把企鹅群当普通飞鸟。
- 92191526:p7 — scenery：巨树和树屋主导；无明确鸟居或神社、扫帚、可确认东方角色；右下签名非遮挡水印。
- 92191526:p8 — scenery：幻想骸骨非现实血腥内容；构图环境主导，拒绝东方作品和具体角色臆测，不把小剪影强定性别。
- 92191526:p9 — scenery：景观和倒悬结构主导；无法验证Himekaidou Hatate或其他身份；紫色环不确定是否尾巴，删除tail；不由模型评级推断色情。
- 92191526:p10 — mixed：不是单幅海战场景；无军舰、武器、人物或舰队收藏证据；媒介是视觉水彩效果，无法证明真实颜料。
- 92191526:p11 — mixed：页面内容是教程排版与草图迭代，不是全页独立人物图；拒绝Sanae及不适当人体候选，画面无相应证据。

## 逐页双语验收样例（全16页）

### 50661961_p0.png

- EN: A lone figure in a yellow hooded jacket stands with their back to the viewer on a dark, wet street. Densely packed deteriorating buildings, dangling cables, wrecked vehicles, and smoke frame the street; far above, pale monumental towers and suspended fragments emerge through the glare. The yellow jacket provides a small bright focal accent within the vertically layered, gloomy science-fiction city.
- ZH: 一名穿黄色连帽外套的人背对观者站在阴暗潮湿的街道上。密集破败的建筑、垂落的线缆、废旧车辆与烟雾围住街道；远上方，苍白的巨型高楼和悬浮碎片从强光中显现。黄外套只是层层向上延伸的阴郁科幻城市中一处醒目的小色块。
- Danbooru: cityscape, scenery, science_fiction, skyscraper, building, alley, power_lines, street, wet_ground, road, car, smoke, fog, wide_shot, backlighting, perspective, hood_up, hoodie, yellow_hoodie, from_behind, standing, pants, solo, signature
- 中文检索: 城市废墟、科幻贫民窟、高楼、潮湿街道、电线、黄色连帽衫、背影、逆光、纵深
- 身份状态: original

### 58699648_p0.png

- EN: A sunlit timber-framed room rises to a steep vaulted ceiling with blue hanging lamps. A circular window illuminates a loft packed with books, bottles and plants; below are a green door, a table and chairs, hanging cloth and a ladder. A long-haired girl in a blue dress, white apron and brown shoes stands at the right holding a broom, integrated into the warm, richly furnished interior rather than isolated against it.
- ZH: 阳光照进木构房间，高耸的斜顶下悬挂蓝色吊灯。圆窗照亮摆满书籍、瓶罐和植物的阁楼，下方有绿门、桌椅、悬挂布帘与梯子。右侧长发少女穿蓝裙、白围裙与棕鞋，手持扫帚站立，融入温暖而陈设丰富的室内空间。
- Danbooru: indoors, scenery, wooden_floor, wooden_beam, window, round_window, ladder, bookshelf, potted_plant, table, chair, door, hanging_light, sunlight, perspective, 1girl, blonde_hair, long_hair, blue_dress, white_apron, broom, holding_broom, standing, ribbon, pantyhose, brown_shoes, signature
- 中文检索: 木质阁楼、魔法使房间、圆窗、阳光、绿门、吊灯、书架、围裙裙装、扫帚、暖光
- 身份状态: original

### 59242266_p0.png

- EN: A monumental steampunk city is viewed from above a crowded procession. A capped spectator in a white shirt and suspenders sits on a ledge at the lower left; brass-colored walking machines and ranks of small flag-bearing figures advance along the street below. Bridges, towers, dense masonry and numerous airborne craft recede into pale smoke and mist, creating a towering sense of scale.
- ZH: 从高处俯视宏大的蒸汽朋克城市与拥挤的出征队列。左下方戴帽、穿白衬衫和背带的旁观者坐在边沿；黄铜色步行机械与举旗的小人队列沿街前行。桥梁、高塔、密集石砌建筑及大量飞行器隐入浅色烟雾，形成强烈的高度和尺度感。
- Danbooru: cityscape, scenery, steampunk, mecha, robot, parade, aircraft, airship, building, tower, bridge, smoke, flag, crowd, wide_shot, perspective, atmospheric_perspective, hat, sitting, from_behind, suspenders, white_shirt
- 中文检索: 蒸汽朋克、城市、出征仪式、机械步行装甲、飞行器、桥梁、队列、旗帜、背影
- 身份状态: original

### 66965508_p0.png

- EN: A blonde girl in a blue blouse and white skirt stands barefoot in the shallow surf beside a red bicycle with a front basket, raising one hand to her sunflower-decorated straw hat. Foamy waves sweep across the sunlit sand; white seabirds circle and a vast ornate floating city rises among pink-white clouds in the blue sky. The tilted horizon gives the bright seaside scene a lively diagonal flow.
- ZH: 金发少女穿蓝色上衣和白裙，赤脚站在浅浅的浪花中，身旁是带前篮的红色自行车，一手扶住饰有向日葵的草帽。泡沫浪花掠过阳光下的沙滩，白色海鸟飞旋，华丽而巨大的空中城市从蓝天的粉白云层中升起。倾斜的海平线让明亮海景呈现活泼的斜向流动感。
- Danbooru: scenery, beach, ocean, bicycle, 1girl, sky, blue_sky, cloud, waves, sand, seagull, bird, floating_city, castle, dutch_angle, sunlight, day, wide_shot, long_hair, blonde_hair, straw_hat, hat_flower, sunflower, blue_shirt, white_skirt, basket, standing, barefoot, signature
- 中文检索: 海滩、潮水、空中城堡、海鸥、蓝天、自行车、草帽、向日葵、白裙、倾斜构图
- 身份状态: original

### 92191526_p0.jpg

- EN: An illustrated book cover titled FLEXIBLE shows a silver-haired armored figure with orange, black and white winglike attachments raising a gloved hand near a dark bird. Tall overgrown stone columns and waterfalls frame a vast circular mechanical structure high in the sky, with white birds scattered through the air. Large spaced title letters cross the center; a broad promotional band with Japanese text covers the lower part of the illustration.
- ZH: 题为FLEXIBLE的画集封面描绘银发铠甲人物，身后有橙黑白相间的翼状结构，抬起戴手套的手靠近一只深色鸟。长满植物的高大石柱和瀑布围住天空中庞大的环形机械结构，白鸟散布在空中。疏排的大号标题横跨中央，下部覆盖带日文宣传文字的宽腰封。
- Danbooru: cover, cover_page, scenery, science_fiction, fantasy, waterfall, ruins, overgrown, forest, bird, sky, english_text, from_below, white_hair, long_hair, armor, gloves, mechanical_wings, hand_up
- 中文检索: 画集封面、FLEXIBLE、腰封、英文标题、日文宣传文字、瀑布遗迹、飞鸟、银发铠甲人物、巨型环形结构
- 身份状态: unresolved

### 92191526_p1.jpg

- EN: The unbanded FLEXIBLE cover reveals more of the armored, silver-haired figure at the bottom right, including yellow trousers and layered orange, black and white winglike panels. A dark bird hovers close to the raised glove; white birds fly around mossy vertical ruins and falling water. The upward view converges on a huge segmented ring with a luminous center; widely spaced title lettering and a smaller Japanese subtitle sit across the middle.
- ZH: 无腰封的FLEXIBLE封面露出右下银发铠甲人物更多细节，包括黄色裤装和层叠的橙黑白翼状板片。深色鸟在抬起的手套附近飞翔，白鸟掠过青苔覆盖的垂直遗迹和瀑布。仰视构图汇聚到中心发光的巨大分段环形结构，中央保留疏排书名与较小的日文副标题。
- Danbooru: cover, cover_page, scenery, science_fiction, fantasy, waterfall, ruins, overgrown, forest, bird, sky, english_text, from_below, white_hair, long_hair, armor, gloves, mechanical_wings, yellow_pants, hand_up
- 中文检索: 画集封面、FLEXIBLE、无腰封版本、银发铠甲人物、橙黑翼、飞鸟、瀑布、高耸遗迹、环形结构
- 身份状态: unresolved

### 92191526_p2.jpg

- EN: Enormous humanoid mechanical figures stand amid a flooded, overgrown ruined city; their bulky bodies carry dense trees and moss, with small turquoise lights visible through the foliage. Water cascades over stepped stone and roots into a broad pool, while ruined towers and birds recede beneath a dramatic break in the clouds. Two tiny silhouettes on the dark foreground shore emphasize the immense scale of the machines and landscape.
- ZH: 巨型人形机械矗立在被水淹没、植物蔓生的废墟城市里，庞大躯体覆盖密林和苔藓，枝叶间露出青绿色微光。流水从层层石台和根系倾泻入宽阔水面，残破高楼和飞鸟远去，天空云层裂开明亮光隙。近景暗色岸边的两个微小剪影凸显机械与景观的巨大尺度。
- Danbooru: scenery, ruins, robot, mecha, overgrown, waterfall, forest, tree, moss, water, river, skyscraper, cloud, bird, wide_shot, landscape, atmospheric_perspective, backlighting, silhouette, black_border
- 中文检索: 巨型机械、植物覆盖遗迹、瀑布、河水、苔藓、破败高楼、云隙光、远处人物剪影
- 身份状态: unresolved

### 92191526_p3.jpg

- EN: A towering Gothic-like castle is embedded in a mass of jagged translucent ice crystals beneath a deep purple starry sky. Snow-like specks drift across the cold blue lake and pale crystal spires rise from the water. A tiny boat with a seated figure, oar and glowing amber lantern occupies the foreground, giving a warm point of light against the vast icy architecture and violet night.
- ZH: 深紫星空下，一座高耸的哥特式城堡嵌入尖锐半透明的巨大冰晶群。雪状微粒飘过冰蓝湖面，浅色晶柱从水中升起。前景一叶小船载着坐姿人物、船桨和发出琥珀色光芒的灯笼，为辽阔的冰晶建筑与紫色夜景提供暖色光点。
- Danbooru: scenery, ice, crystal, castle, fantasy, boat, water, snow, starry_sky, lantern, tower, landscape, wide_shot, white_border, sitting, oar
- 中文检索: 冰晶城堡、冰湖、星空、雪、船、暖色灯笼、紫蓝光、远景人物、白边
- 身份状态: unresolved

### 92191526_p4.jpg

- EN: Two separate fantasy landscapes share a white book spread. At left, tall needlelike rock formations carry an ornate castle above clouds; white birds pass a small traveler and a large antlered deer on a steep dark ledge. At right, a house-like flying craft hangs under two enormous brown balloons, with a windmill-like propeller attached; a lone traveler watches from a rocky edge above snow-covered mountains. The images contrast a luminous cliff kingdom with a quieter cold alpine vista.
- ZH: 白色画集跨页并列两幅奇幻景观。左幅云海上方针状峭壁托起华丽城堡，白鸟掠过陡斜暗色石沿上的小旅人与一头巨角鹿；右幅房屋状飞行器悬挂在两个巨大棕色气球下，侧面有风车状叶轮，一名旅人在雪山上方的岩缘眺望。两幅画分别呈现明亮的峭壁王国和冷静的高山远景。
- Danbooru: scenery, fantasy, multiple_views, castle, mountain, cloud, sky, bird, deer, airship, balloon, windmill, snow, white_background, white_border, wide_shot, standing, antlers
- 中文检索: 双幅拼版、峭壁城堡、飞鸟、巨鹿、气球飞行屋、风车、雪山、旅人、白色页边
- 身份状态: unresolved

### 92191526_p5.jpg

- EN: A white book spread pairs a vivid seaside illustration with a smaller greenhouse interior. On the left, a blonde girl in a sunflower-decorated straw hat stands beside a red bicycle in shallow waves, with white seabirds and a floating city in the blue sky. On the right, two people sit facing one another near a bright glass wall amid abundant green plants, a wooden floor and potted foliage. The two distinct images contrast open coastal light with shaded indoor greenery.
- ZH: 白色画集跨页把一幅鲜明海滨插画与较小的温室室内画并列。左幅金发少女戴饰有向日葵的草帽，在浅浪中与红色自行车相伴，蓝天中有白色海鸟和空中城市。右幅两人在明亮玻璃墙旁相对而坐，四周是繁茂绿植、木地板和盆栽。两幅独立画面对比开阔海岸光线与室内树影绿意。
- Danbooru: scenery, multiple_views, beach, greenhouse, ocean, sky, cloud, seagull, floating_city, bicycle, window, plant, potted_plant, sunlight, wooden_floor, white_background, white_border, straw_hat, white_skirt, blue_shirt, sitting, table, chair
- 中文检索: 双幅拼版、海边自行车少女、空中城市、温室、绿植、玻璃窗、桌边两人、阳光、画集
- 身份状态: partial

### 92191526_p6.jpg

- EN: A fantastical polar scene shows numerous penguins and fluffy chicks on snow and ice. A warmly dressed blonde figure wearing goggles raises an arm among them, while a bundled smaller figure sits among penguins at the right. A red-and-white ship and a geometric communications structure with large dishes occupy the background; above, penguins fly across purple-blue clouds, stars and luminous auroral bands. Pink and violet light colors the snow.
- ZH: 奇幻极地景观中，众多企鹅与绒毛幼企鹅聚集在冰雪上。戴护目镜、穿保暖衣物的金发人物在企鹅间举手，右侧裹着厚衣的小人物坐在企鹅群中。背景有红白船只和装有大型碟形天线的几何通信建筑；上方企鹅飞过紫蓝云层、星辰与发光极光带，粉紫光线染亮雪地。
- Danbooru: penguin, scenery, snow, fantasy, aurora, starry_sky, ice, ship, satellite_dish, cloud, flying, wide_shot, landscape, colorful, winter_clothes, coat, goggles, pointing, bird, penguin_chick
- 中文检索: 企鹅群、南极幻想场景、极光、星空、冰雪、科考船、天线、冬装少女、飞翔企鹅、紫蓝色
- 身份状态: unresolved

### 92191526_p7.jpg

- EN: A deep green forest settlement is built into immense gnarled trees, with tiered roofed wooden dwellings clinging to trunks and branches. Rope crossings and a moss-covered fallen trunk span a misty ravine; water pours down the distant rocks and shafts of light illuminate patches of vegetation. A tiny figure on the central crossing provides scale, while dark roots and branches frame the luminous forest beyond.
- ZH: 深绿色森林聚落依托巨大的虬曲树木建造，带层叠屋顶的木质树屋附着在树干和枝条上。绳索通道与覆苔倒木横跨雾气弥漫的峡谷，远处岩壁流水倾泻，束状光线点亮局部植被。中央通道上的微小人影提供尺度，暗色根系与枝条框住远处发亮的森林。
- Danbooru: scenery, forest, giant_tree, treehouse, fantasy, tree, plant_roots, moss, waterfall, river, rope_bridge, bridge, sunlight, fog, wide_shot, landscape, signature, white_border
- 中文检索: 巨树、森林村落、树屋、绳索桥、根系、苔藓、瀑布、薄雾、绿光、微小人物
- 身份状态: unresolved

### 92191526_p8.jpg

- EN: A dark stone causeway crosses a fiery volcanic ravine, passing beneath the remains of a Gothic arch. Several small silhouetted travelers stand on the path facing a gigantic skull and ribbed skeletal mass half embedded in the rocky ruins. Glowing lava falls down the left cliff and fills the chasm below, while smoke, sparks and orange light contrast with the blackened stone and stormy sky. Broad black book margins surround the panorama.
- ZH: 阴暗石道横跨炽热的火山峡谷，穿过残存的哥特式拱门。数名微小旅人剪影站在道路上，面对半嵌入岩石废墟的巨型头骨和肋骨状骸骨。发光熔岩从左侧崖壁倾泻并充满下方裂谷，烟雾、火星和橙光与焦黑石块及阴云形成对照。全景插画周围留有宽阔黑色画集页边。
- Danbooru: scenery, lava, volcano, ruins, giant_skeleton, fantasy, fire, smoke, arch, stone_bridge, skull, rock, wide_shot, landscape, black_border, backlighting, silhouette, multiple_others, staff
- 中文检索: 熔岩峡谷、巨型骸骨、古代拱门、火焰、烟云、断桥、旅行队伍剪影、暗黑奇幻、黑色页边
- 身份状态: unresolved

### 92191526_p9.jpg

- EN: A surreal shoreline opens onto a calm sea beneath an inverted expanse of fragmented architecture and a curved digital-looking grid. Long pointed structures hang down from the suspended mass; skeletal airborne forms and wrecked structures surround a distant smoking volcanic island. Water falls from a floating blue slab at the right. A small white-haired, horned figure with dark winglike shapes and a magenta glowing loop stands near the shore, facing the vast scene under a pale sky.
- ZH: 超现实海岸通向平静海面，上方倒悬着破碎的建筑群与弧形数字网格。细长尖状结构垂落，骨架状飞行物与残骸围绕远处冒烟的火山岛；右侧悬浮蓝色板块边缘垂下瀑布。一名白发、头有角状结构的小人物带着暗色翼状部件和洋红发光环，站在岸边朝向苍白天空下的巨大景观。
- Danbooru: scenery, surreal, science_fiction, fantasy, ocean, beach, waterfall, floating_island, ruins, sky, cloud, volcano, skeleton, grid, wide_shot, landscape, black_border, from_behind, horns, white_hair, glowing
- 中文检索: 超现实海岸、倒悬城市、网格穹顶、碎片、漂浮瀑布、火山、残骸、角状人物、紫色光环、黑色页边
- 身份状态: unresolved

### 92191526_p10.jpg

- EN: Four small watercolor-like coastal studies are arranged on a white book spread: a fishing boat beside a rocky shore at top left, a green headland and offshore rock at top right, a long white-and-blue passenger vessel at bottom left, and a grassy coastal path beside a pale retaining wall at bottom right. Loose translucent blue-green washes and soft cloud shapes give the studies an airy seaside feeling. No people are discernible.
- ZH: 白色画集跨页排列四幅水彩般的海岸写生：左上是岩岸旁渔船，右上是绿岬与离岸礁石，左下是蓝白长形客船，右下是浅色挡墙旁的草地海岸小路。松散透明的蓝绿色笔触和柔和云形赋予画面轻盈海滨感。未见可辨认人物。
- Danbooru: multiple_views, scenery, seascape, boat, ship, ocean, island, beach, cliff, grass, sky, cloud, white_background, white_border, no_humans
- 中文检索: 四幅水彩写生、海岸、渔船、白色客船、岩石海湾、草地、道路、天空、画集拼版
- 身份状态: none

### 92191526_p11.jpg

- EN: A white instructional book spread explains the development of a cover illustration. The left page contains a dark perspective grid, a wide rough painting of a small silhouetted figure holding a long object against a glowing orange sky within a curved landscape, and Japanese and English explanatory text. The right page shows two vertical cover experiments with the FLEXIBLE lettering, one with added dark structural supports; accompanying bilingual paragraphs compare the design ideas. Numbered headings and small page numbers organize the spread.
- ZH: 白底教程跨页展示封面插画的创作迭代。左页有暗色透视网格、一幅横向草图及日英文说明；草图中持长物的小人剪影面对弧形景观中的橙色亮天。右页展示两幅带FLEXIBLE字样的竖版封面试稿，其中一版加入暗色结构支撑，并以双语段落比较设计思路。编号标题和小页码组织整张跨页。
- Danbooru: text_focus, multiple_views, sketch, perspective, grid, landscape, sky, cloud, sunset, bird, space_habitat, english_text, white_background, page_number, silhouette, staff
- 中文检索: 教程跨页、画集、草图、透视网格、构图迭代、太空殖民地、英文、日文、落日剪影、FLEXIBLE
- 身份状态: original


## 未决与限制

画集级来源含多个商业项目，不能把共享作品名传播到所有页。未确认任何具名角色，原始角色匿名或未知，字典显式存储，无身份占位符，因此不能视为具名占位符转换实测通过。签名与画集版面、页码、标题、腰封分开，均未删除或裁剪。p0/p1及p5左幅与独立图为有意保留的版式/复用，不删除任何页。水彩仅描述视觉效果，不推断真实媒介。离线词表没有Wiki正文；具体词义未能确认时留在自然语言。实际使用与仓库 recovery wrapper 同等的工作区确定性脚本，未直接运行 wrapper；未新增共享代码。未逐项人工解释全部低分候选；已选择词逐项审计并记录主要粗标错误。无阻塞页；10页身份未决或部分未决，保留原因。

最终状态交Coordinator验收，不自行completed或释放预留范围。
