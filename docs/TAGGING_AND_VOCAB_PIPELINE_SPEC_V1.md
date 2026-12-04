# Pixiv 全量粗标、视觉精标与 Danbooru 本地词表方案 V1

- 日期：2026-12-03
- 本文保留整体设计。双模型粗标、SQLite 快照和查询入口见 [本地运行文档](LOCAL_TAGGING_AND_VOCAB.md)。
- 配套：[存储与取回规范 V1.1](STORAGE_AND_TRANSFER_SPEC_V1.md)
- 本文不改变原始图片、PixivUtil2 原始元数据及归档契约。

## 1. 目标与工作分工

在不以牺牲标注质量换取处理速度的前提下，建立可重复检索、可增量维护、可针对不同底模导出的完整标注资产。

1. 用户本地对全部静态图片执行两个模型的粗打标，将结构化预测上传 GitHub。
2. 原始图片仍在夸克，原始 JSON、下载台账、派生 catalog 和 package manifest 沿用现有仓库。
3. 后续 GPT 是现有粗标的唯一常规语义校订层：按任务取回原图，先读 Pixiv 作品标签，再观察图片并核对两个模型独立预测。保留正确标签，纠错、补漏、消歧、调整主次、生成英文 Caption 和中文检索内容。不得把精标实现为第三个本地打标模型、额外视觉模型的必经流程或全量重跑现有模型。
4. Danbooru 词表在本地预构建，服务代码与版本清单提交 GitHub，数据库快照随 GitHub Release 发布；Actions runner 下载快照后直接在本机查询，必要时启动 localhost 服务。不依赖用户的常驻服务器，不逐词请求公网 API。
5. 精标、词表校验与训练集导出是不同阶段。完整标注不因某次训练目标而丢弃内容。

全量粗标不等于全量 GPT 精标已完成：未精标的图片应明确记录状态，后续按任务分批处理，不设人为淘汰比例。粗标不得自动删除、裁剪或排除图片。

## 2. 数据源及关联

| 数据 | 权威来源 |
| --- | --- |
| 下载记录 | metadata/db.sqlite |
| 作品标签、标题、简介 | metadata/pixiv_downloads/** 原始 JSON（Tags 等字段） |
| 作品检索 | metadata/catalog.sqlite（可重建派生索引） |
| 图片归档位置 | metadata/package-manifest.jsonl |
| 图片 | 夸克归档、按规范校验取回 |
| 本地模型结果 | tags/raw/ 下版本化分片 |
| 已有试点精标 | screening/pilot/*.jsonl |

图片级主键为整数 work_id 与非负整数 page 的组合；author_id 为整数。filename、原始相对路径和 SHA-256 用于校验，不以作者名称或文件名作为唯一主键。多页作品共享的原始 Tags 只是作品级证据，不能直接视作每页真实内容。原始 JSON 不因打标而覆盖。

静态图片全量扫描；Ugoira 原始帧 ZIP 按原存储规范独立保留。不能解码、缺少元数据、ID 冲突或哈希变化必须记录，不得悄悄跳过。

## 3. 本地初跑：双模型

| 模型 ID | 上游 | 主要用途 |
| --- | --- | --- |
| pixai_v1 | [PixAI Tagger v1.0](https://huggingface.co/pixai-labs/pixai-tagger-v1.0) | 内容、风格与构图候选 |
| camie_v2 | [Camie Tagger V2](https://huggingface.co/Camais03/camie-tagger-v2) | 长尾标签、角色、作品等候选 |

两个模型的结果独立保存，不直接求交集或平均分，不以任一模型输出为最终事实。Camie 的数据分布可能偏人物插画，风景和非人物内容必须保留独立视觉判断。WD-EVA02 可作为额外对照，不属于当前确定的全量主方案。

### 3.1 环境与运行

目标环境：用户本地 Linux、RX 6800 16GB。优先验证 PyTorch ROCm；Camie 也可验证 ONNX 实现。实际 GPU 架构、驱动、PyTorch/ROCm 兼容性、模型预处理、输出类别及分数语义必须实测。不得把 CPU fallback 的速度算作 GPU 性能。两个模型顺序运行，可独立虚拟环境，按显存自动试探 batch size，OOM 后降批重试。

先用约 200 张分层样本（风景、建筑、角色、机械、生物、抽象、混合构图）验证准确性、长尾召回、风格识别、速度、峰值显存、失败率。此处测试用于验证工程可行性，不作为丢弃低分图片的依据。

实际命令、参数、GPU 实测和续跑方式见 [本地双模型粗标](LOCAL_TAGGING_AND_VOCAB.md#全量粗标)。

### 3.2 阈值与候选池

首轮测试配置沿用讨论中的候选值，必须在模型适配器中与固定 revision 的上游元数据及实际输出核对后才能用于生产：

- PixAI：general 0.17、character 0.27、style 0.15、copyright 0.24、meta 0.17、rating 0.41。
- Camie：macro 0.492；micro 0.614 作为对照；默认从 macro 候选方案试验。
- 上述值不是跨模型可比较的置信度，也不是最终训练标签阈值。
- 保留达到阈值的候选及各类别低分高排名候选；低分池数量在基准测试后确定，写入运行清单。
- 内容评级保留模型原生所有类别及其分数；Pixiv 原始 R-18 / R-18G 标记独立索引，不与模型评级强行等同。分级不等于图像已完成人工审核。
- 本地保留完整模型输出向量（FP16 NumPy 分片、固定标签顺序与映射校验；精度损失需评估），以支持不重新推理的阈值调整。按约 101404 维、60000 张估算约 12.2 GB 十进制 FP16 数据，不含索引。GitHub 只上传结构化候选，不上传全量密集向量。

### 3.3 辅助检测

初跑执行：尺寸、格式、文件字节数、SHA-256、解码完整性、黑白检测、感知哈希、原始评级索引。人物/头部检测作为独立可选模块；LPIPS 差分聚类后续按需使用。检测结果必须与最终筛选决策分离。几何信号不是画面主体判决，不因未检出人物而自动认定无人。

## 4. 图片级 JSONL 数据契约（草案）

UTF-8，每行一个 JSON 对象；同一 run 内每个 (work_id,page) 唯一。示例为虚构格式演示，非实际模型输出。

```json
{
  "schema_version": "1.0",
  "run_id": "local-tagging-001",
  "work_id": 123456789,
  "page": 0,
  "author_id": 123456,
  "filename": "123456789_p0.png",
  "source_relpath": "example_artist (123456)/123456789_p0.png",
  "image_meta": {
    "width": 2560,
    "height": 1440,
    "format": "png",
    "size_bytes": 3548120,
    "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "decode_status": "ok",
    "is_monochrome": false,
    "perceptual_hash": "0123456789abcdef"
  },
  "predictions": {
    "pixai_v1": {
      "status": "ok",
      "general": {"scenery": 0.96, "mountain": 0.89, "cloud": 0.78},
      "character": {},
      "copyright": {},
      "style": {"watercolor": 0.63},
      "meta": {},
      "rating": {"rating:g": 0.98, "rating:s": 0.02, "rating:q": 0.01, "rating:e": 0.001},
      "extra_candidates": {"general": {"distant_figure": 0.13, "waterfall": 0.08}}
    },
    "camie_v2": {
      "status": "ok",
      "general": {"scenery": 0.92, "mountain": 0.91, "cloud": 0.87, "ruins": 0.65},
      "character": {},
      "copyright": {},
      "artist": {},
      "meta": {},
      "year": {},
      "rating": {"general": 0.97, "sensitive": 0.02, "questionable": 0.01, "explicit": 0.001},
      "extra_candidates": {"general": {"fog": 0.42, "castle": 0.31}}
    }
  }
}
```

约束：

- 标签名称和类别使用各模型原生词表，示例中的具体评级键及类别须在适配器实测后确定。模型元数据和类别映射与 run 绑定；不臆造类别。空对象表示成功运行后没有符合保留条件的候选。
- 每个模型 status 为 ok / pending / error / skipped；非 ok 时不得以空标签伪装成功。错误记录 error_code、简短错误说明及重试信息，不包含凭证或本机绝对路径。
- score 是模型原生后处理分数，语义和范围在 manifest 中声明；拒绝 NaN / Infinity。评级分数不强制和为 1。
- 图片哈希为 64 位十六进制 SHA-256；示例哈希是占位演示。其他检测失败用独立状态或 null 表示未知。
- 同一图片不同模型可独立补跑。按图片哈希 + 模型 revision + 推理配置复用成功记录；版本变化不能覆盖旧结果。
- 生产 schema 须支持机器校验，包括主键、类型、枚举、版本、分数合法性、分片完整性。
- Pixiv 原始标签通过 work_id 关联，不在每个粗标条目重复复制。

### 4.1 运行清单

每个 run 一个 run-manifest.json。示例（待实测的字段用占位值）：

```json
{
  "schema_version": "1.0",
  "run_id": "local-tagging-001",
  "models": {
    "pixai_v1": {
      "repo": "pixai-labs/pixai-tagger-v1.0",
      "revision": "PIN_ACTUAL_COMMIT",
      "input_resolution": 1008,
      "threshold_profile": "official-candidate",
      "thresholds": {"general": 0.17, "character": 0.27, "style": 0.15, "copyright": 0.24, "meta": 0.17, "rating": 0.41}
    },
    "camie_v2": {
      "repo": "Camais03/camie-tagger-v2",
      "revision": "PIN_ACTUAL_COMMIT",
      "input_resolution": 512,
      "threshold_profile": "macro-candidate",
      "threshold": 0.492
    }
  },
  "runtime": {
    "device": "AMD Radeon RX 6800",
    "backend": "pytorch-rocm",
    "precision": "fp16"
  },
  "image_count": 60000
}
```

生产清单自动记录权重和词表 SHA-256、各模型 backend/precision、依赖版本、预处理、分数语义、低分池策略、输入 catalog 版本、实际图片计数、成功/失败/待处理数、开始结束时间、分片路径/行数/哈希及完整分数向量索引格式。示例中的 60000 是规模估算，不是已完成计数。

建议本地使用 SQLite 进度台账、原子写入及可恢复导出。JSONL 按稳定顺序分片，不为每张图片创建独立 Git 文件；每个分片显著低于 GitHub 普通文件 100 MiB 上限（建议目标不超过 20 MiB，可调整）。导出前做总数、主键、哈希及失败记录核验。

## 5. Danbooru 词表：本地构建、GitHub 分发、Actions 本机查询

不是部署完整 Danbooru 图片站。我们需要标签、有效别名、废弃状态、标签定义、蕴含关系及搜索索引。

候选来源（需下载核实 schema、更新时间、完整性及使用/再分发许可）：

- [deepghs/site_tags](https://huggingface.co/datasets/deepghs/site_tags/tree/main/danbooru.donmai.us)
- [hlibr/danbooru-tag-metadata-snapshot](https://huggingface.co/datasets/hlibr/danbooru-tag-metadata-snapshot)
- [Jannchie/danbooru_metadata](https://huggingface.co/datasets/Jannchie/danbooru_metadata)
- [Danbooru 官方标签 API](https://danbooru.donmai.us/wiki_pages/api%3Atags)

本地下载或构建规范化 SQLite；完整词表不是模型内置标签表。上游增量同步遵循官方速率限制，日常精标不走公网逐词 API。数据库至少包含 tags（id/name/category/post_count/is_deprecated）、tag_aliases（antecedent_name/consequent_name/status）、tag_implications、wiki_pages、全文搜索 FTS5 索引和 vocab_metadata。缺失 Wiki 或其他字段需明确记录覆盖度。标签定义许可未确认前不公开分发相应内容。

版本清单记录来源、快照时间、schema_version、记录数量、构建器版本、压缩与未压缩 SHA-256、Release 资产及覆盖度。大数据库使用 GitHub Release 版本化资产（如 danbooru-vocab.sqlite.zst），而非直接塞入普通 Git blob；若超单资产限制则分片。源代码和版本清单进 Git。发布前确认许可和公开仓库数据边界。

Actions 每次执行：checkout → 下载固定版本 Release 资产 → 校验压缩哈希 → 解压并校验 SQLite 哈希 → SQLite integrity_check 与 schema 兼容检查 → 直接 SQLite 批量查询或启动仅监听 127.0.0.1 的服务 → 输出结果及词表版本 → 任务结束销毁。可使用缓存加速，但不得以未校验缓存替代版本锁定。冷启动无需访问用户服务器。

### 5.1 查询接口（拟实现）

| 接口 | 用途 |
| --- | --- |
| GET /tags.json | 现有试点标签查询的兼容子集 |
| GET /tag_aliases.json | 现有试点别名查询的兼容子集 |
| GET /tag_implications.json | 蕴含关系 |
| GET /wiki_pages.json | 标签定义 |
| POST /v1/resolve | 批量精确词、别名解析 |
| POST /v1/search | 多关键词、前缀、全文及模糊候选搜索 |
| GET /v1/version | 词表版本与覆盖度 |
| GET /health | 健康检查 |

上述兼容接口只承诺实际实现并测试的查询参数，不宣称完整兼容官方 API。

批量请求示例：

```json
{"tags":["scenery","mountain","cloud","wide_shot"],"resolve_aliases":true}
```

结果区分 exact、active_alias、deprecated_unmapped、unmatched、ambiguous、error 等；支持别名链防循环、目标有效性检查、稳定去重。不把网络失败、数据库缺失或服务异常记为词不存在。词表快照未命中不等于官方当前不存在。搜索返回候选及其来源、定义、类别、频率和匹配方式，不把模糊匹配或蕴含关系自动写成画面事实。优先查询本地快照；必要的上游补全独立记录并随下一版本更新。

沿用现有 danbooru-tag-lookup-pilot.yml 的精确匹配/有效别名审计思想；改为可指定输入的通用查询任务，不重做互不兼容的数据结构。

## 6. GPT 校订（精标）与后续格式

处理顺序：先读原始 Pixiv Tags、标题、简介等作品资料 → 观察实际图片 → 核对已有两个模型候选、分数及检测结果 → 独立判断主体与构图、角色身份及其他歧义 → 查词表、修正与补全候选 → 生成或修订中英文描述 → 确定性校验并保存。

### 6.1 校订职责与边界（2026-12-03 用户确认）

- 现有 PixAI v1 与 Camie v2 粗标是输入，不是最终事实。GPT 直接负责语义校订；不增加第三模型、第二轮模型审核或必须由其他模型执行的打标步骤。对已有正确标签直接保留，不为追求改动数量重写；对错误标签删除或更正，对漏标补全，对同义、矛盾、歧义候选作明确处置，并按照实际主体、环境、构图和次要元素调整标签分组和顺序。
- GPT 应尽量结合原始资料、原图、两个独立候选及词表主动解决歧义。必要时针对特定角色/词义查询可靠资料；不是为每张图片额外调用另一个打标模型。确实无法确认的事实记录 unresolved 及原因，不将猜测写为训练事实，也不将整个任务机械移交本地模型或人工复核。
- 确定性程序仅承担主键与哈希关联、JSON 字段/类型/枚举、重复、词表规范名与类别、归档完整性等机械检查；不产生视觉事实、不替 GPT 决定语义。端到端测试是 GPT 使用真实原图和已有粗标执行一次校订的验收，不是新增标注层或重新批量推理。已有粗标失败只按既定失败处理规则定向补跑（确有必要时），不要求重跑成功记录。

### 6.2 角色名称（独立且必查的身份维度）

- 对可确认的非原创虚构角色，必须保存独立的角色名称标签（Danbooru Character 类别 4），以及有证据的所属作品（Copyright 类别 3）。多个角色分别记录，身份与外貌、服装、画面主次分别判断；风景中的角色仍然可以有名称，但不因此把风景图改判为人物主体。
- 优先读取 Pixiv 原始角色/作品名及其多语言写法，结合原图与 PixAI/Camie 的独立 character 候选；使用离线词表核实规范名、有效别名、类别与消歧后缀。词条存在、候选分数高或作品级标签本身都不能单独证明图中角色身份。多页作品按当前页实际出现的角色判断，不向每页机械传播共享角色标签。
- 同人换装和改绘不抹去已确认的原角色身份。无名原创人物不编造名称；有可靠来源的具名原创角色可保留名称与作者/作品关联，但不得伪造词表已有标签。身份仍不确定时保留候选及原因，不把非原创未知误写为原创。无人物/角色的图使用空字典 `{}`。角色身份只处理作品中的虚构角色，不推断真实人物身份。
- 校订记录保留独立的 `characters` 字典（JSON 对象），键为图片内唯一的简短 ASCII 引用键，值为角色记录；每个角色以 `canonical_tag`（词表已确认的 Danbooru 英文 Character 规范标签）为首要身份键，并保留 `name_en`、`name_zh`、`name_ja`（已知时）、`copyright_tags`、`is_original`（未知为 null）、`visual_role`、`status`、`evidence`，未决时另记候选和原因。另记 `character_identity_status`（none / confirmed / original / partial / unresolved）。不能确认的规范标签使用 null，不编造英文标签。JSON 对象键的书写顺序不是程序关联依据。
- 角色名称与普通描述标签分离。新校订记录的 `normalized_tags` 不混入角色名称（类别 4）及随角色身份绑定的所属作品标签；这些身份信息独立保存在 `characters`，必要的作品分组及词表校验仍保留在完整候选、`tag_groups`、`danbooru_tags` 和审计记录中。导出时可按底模要求选择、合并、前置或省略角色与作品标签，不在资产阶段固定角色名的位置。旧记录的平铺标签和原始粗标不覆盖、不重跑。

### 6.3 Caption 的可替换角色指代（显式字典映射）

中英文 Caption 使用自然称呼而不是写死角色名。对于已确认且具有规范英文角色标签的角色，使用半角方括号 `[key|称呼]` 标记可替换指代，例如 `[c1|A girl]`、`[c2|she]`、`[c1|她]`。竖线左侧为本图片内的角色键，右侧为可直接进入匿名 Caption 的自然语言称呼。

`characters` 为字典（JSON 对象），以短 ASCII 键（如 c1、c2）索引独立角色记录。每个键显式关联其角色的 `canonical_tag` 和多语言名称；键只在当前图片内有效，不表示人物的出场顺序或位置。单人、多人统一使用这一语法，不再按括号出现顺序或数组下标猜测角色。中英文可以采用不同的叙述顺序，同一键也可多次引用同一角色；不需要每次提及都加括号，自然的普通代词可以直接保留。多人场景中同名或同角色的不同画面实例如需独立指代，可分配不同局部键，导出身份标签时去重。

例（虚构格式演示）：

```json
{
  "characters": {
    "c1": {
      "canonical_tag": "furina_(genshin_impact)",
      "name_en": "Furina",
      "name_zh": "芙宁娜",
      "copyright_tags": ["genshin_impact"],
      "status": "confirmed"
    },
    "c2": {
      "canonical_tag": "hutao_(genshin_impact)",
      "name_en": "Hu Tao",
      "name_zh": "胡桃",
      "copyright_tags": ["genshin_impact"],
      "status": "confirmed"
    }
  },
  "caption": "[c1|A girl] with white hair sits by the window while [c2|another girl] wearing a dark hat holds a lantern.",
  "caption_zh": "头戴深色帽子的[c2|少女]提着灯笼，[c1|另一位少女]留着白发，坐在窗边。"
}
```

- 匿名导出：将每个 `[key|称呼]` 替换为竖线右侧的称呼，不保留键、竖线及括号；右侧必须符合原句语法。
- 具名自然语言导出：根据显式键查找角色对应语言的名称，替换整个括号片段。若名称缺失，保留自然称呼，不编造译名。需要 Danbooru 规范英文名称时可另选 `canonical_tag` 模式。名称替换可能丢失括号内的外貌描述，所以应优先将重要视觉特征放在括号外，保留在两种导出中，并让两种形式均尽量自然。
- 身份未确认、没有规范英文角色标签或无名原创人物不强行使用身份占位符。每个占位键都必须存在于当前图片的 `characters` 字典、身份已确认且具有规范英文标签；普通程序检查格式和引用，不允许悬空键或依靠顺序猜测。不要把方括号用作其他 Caption 标记。
- 是否附加独立角色标签与所属作品由训练导出配置决定。原始 Caption 保留占位符，训练或展示文本由普通程序渲染。中文只作检索与展示。避免在占位符之外写死角色名；真实画面可见的文字若含角色名，仍忠实记录。

### 6.4 Caption 的简明质量标准

主体准确、视觉信息充分、语言自然。根据图像实际复杂程度和可见内容决定描述量；不设最少、最多、推荐或参考词数/字数，不追求统一长度，也不机械套用模板。中文与英文保持基本一致的信息量，而非逐字翻译。

优先描述实际可见的主体及重要细节、空间位置与元素关系、光色、构图等 Danbooru 离散标签难以充分表达的信息。简单画面可以简短，复杂画面应充分描述，不为精简漏掉重要信息，也不为扩写堆砌词语、编造不可见细节、故事或心理。两套 Caption 仍由 GPT 在同一校订过程中生成，不新增标注模型。

后续校订记录使用 `schema_version: "1.2"`，区分 V1.0 原始记录与 V1.1 顺序式占位规范。保留已有粗标与已完成批次，不要求重跑。导出器及确定性校验的实现仍需另行验收。

以上规则不改变粗标输入、原始 Pixiv Tags 或已提交模型预测，也不强制新增模型。

主体分类候选：scenery / character / object / creature / balanced / abstract / mixed / uncertain。人物面积只作为提示，不采用固定面积阈值直接裁决。

保留现有试点字段 work_id、page、filename、author_id、author_name、source_pixiv_tags、caption_language、caption、tag_candidates、watermark，扩展 primary_focus、focus_reason、tag_groups、caption_zh、search_tags_zh、版本及证据关联。后续词表校验保留 danbooru_tags、unresolved_tag_candidates 和有序 normalized_tags，以及词表版本和校验状态。中文两套内容仅用于查询与展示，不混入训练英文标签。水印遮挡、差分保留与内容分类均独立审核，不删除原图。

### 6.5 水印独立标注与专项复核

水印属于独立的图像质量/来源元数据，不是 Danbooru 内容标签，也不能用 Caption 代替。

1. 每张图片逐页检查水印。无水印也必须写明确记录；缺少记录不等于无水印。
2. Round 02 每个 Worker 输出 `watermark_review.jsonl`，覆盖其全部 `(work_id,page)`，每个 page key 恰好一条。每页 `refined.jsonl` 同时保留相同的 `watermark` 对象；独立文件是筛选统计的权威来源，两处必须一致。
3. 水印类型至少区分作者签名、Logo、覆盖式文字、平台叠加水印和其他/未知。记录位置、大小等级、估计覆盖比例、遮挡情况、受影响区域、置信度和说明。
4. 不要把画面原生文字、路牌/招牌、海报排版、作品标题或融入原始设计的版权署名自动判为水印。无法判断时记录 unresolved 和原因。
5. 大小等级为 none / small / medium / large / unknown。不得擅自设置未经用户确认的固定面积百分比阈值；综合视觉显著程度、占比和对主体/关键细节的遮挡判断。小型角落签名可为 present=true、scale=small、obstructive=false、decision=pass。
6. large、obstructive 或 unresolved 项只作标记，不自动删除图片、不自动决定训练排除。Round 02 先完成逐页初筛；Coordinator 汇总后生成独立 Round 03 大水印专项复核计划，只对 flagged page keys 做第二轮水印复核，不重复主体/角色/Caption 标注。
7. 水印对象的字段、枚举、条件和 JSON 示例以 [WATERMARK_REVIEW_SPEC_V1.md](WATERMARK_REVIEW_SPEC_V1.md) 及 `schemas/watermark-review-v1.schema.json` 为准。水印不得混入 `normalized_tags`、`danbooru_tags`、中英文 Caption 或普通中文检索标签；原图不得擦除、修补或裁切。

示例（虚构画面，非仓库实际图片标注）：

```json
{
  "schema_version":"1.2",
  "run_id":"refine-example-001",
  "source_run_id":"local-tagging-001",
  "work_id":123456789,
  "page":0,
  "filename":"123456789_p0.png",
  "author_id":123456,
  "author_name":"example_artist",
  "source_pixiv_tags":["風景","オリジナル"],
  "primary_focus":"scenery",
  "characters":{},
  "character_identity_status":"none",
  "focus_reason":"山脉与云层构成主要视觉内容。",
  "caption_language":"en",
  "caption":"A panoramic mountain landscape beneath layers of drifting clouds.",
  "caption_zh":"云层飘过的全景山地风景。",
  "search_tags_zh":["风景","山脉","云层"],
  "tag_candidates":["scenery","mountain","cloud"],
  "tag_groups":{"primary_subject":["scenery","mountain"],"environment":["cloud"],"style_and_composition":[],"secondary_elements":[]},
  "watermark":{"present":false,"kind":null,"obstructive":false,"decision":"pass","confidence":0.95}
}
```

词表校验示例（模拟结果）：

```json
{
  "work_id":123456789,
  "page":0,
  "danbooru_tags":[{"candidate":"scenery","canonical":"scenery","category":0,"match":"exact","deprecated":false}],
  "normalized_tags":["scenery"],
  "unresolved_tag_candidates":[],
  "vocab_audit":{"status":"success","vocab_version":"EXAMPLE_VERSION"}
}
```

此片段仅演示一个候选的校验结构；完整生产记录应覆盖全部候选及其处置结果，保持标签分组、角色身份字段和普通规范化标签与完整词表审计一致。新版普通标签序列不要求包含独立角色身份字段中的标签。英文自然语言 Caption 与 Danbooru 标签分别导出为目标训练器所需格式；训练触发词、质量词、固定特征省略和 shuffle 策略属于训练配置，不覆盖完整标注资产。主次排序不是直接的数值权重，实际训练效果须对照验证。

## 7. 拟议目录

```text
metadata/                         # 原有数据保持不变
tags/raw/<run_id>/
  run-manifest.json
  shard-0001.jsonl
  shard-0002.jsonl
tags/refined/
tags/normalized/
tags/search_zh/
schemas/
scripts/local_tagging/
scripts/vocab/
scripts/export/
services/danbooru-vocab/
vocab/manifest.json
.github/workflows/
docs/
```

GitHub Release: danbooru-vocab.sqlite.zst（版本化、带校验）。本地完整分数向量、模型权重、原图、授权凭证及本地绝对路径不进入 Git。公开仓库新增数据需检查许可、隐私与敏感信息；工作流保持最小权限，不公开网盘 FID、凭证或未经确认的内容。

## 8. 实现顺序与验收

1. 先固化 schema、样例、模型适配器和可恢复 runner；两模型固定 revision，完成 RX 6800 分层样本实测。输出独立预测、全部状态、运行清单和分片校验。
2. 获取并检查 Danbooru 快照；实现本地构建/升级、批量解析及搜索、版本化发布。用精确词、有效别名、废弃词、歧义、未命中、故障和损坏数据库测试。
3. 验证 Actions 在无用户服务器依赖的情况下冷启动下载指定版本并完成批量查询；记录实际速度、大小和结果一致性。
4. 衔接现有存储与取回规范：按 package_id 精确取回、字节分卷按序拼接、完整 SHA-256 校验、按任务拆分 Artifact。不得把历史临时导出原型当作完整取回能力。
5. 本地全量初跑、上传 JSONL 与 manifest；核对 catalog 与图片级主键、失败和缺失记录。后续 GPT 精标独立积累。
6. 用代表性真实样本由 GPT 直接完成校订端到端验收：Pixiv 资料关联、原图、既有双模型结果、主体与角色身份消歧、纠错补标、中英文标注、词表校验和训练导出。仅运行确定性校验与归档程序，不为验收新增打标模型、额外模型审核或重跑已成功的粗标。所有示例与实测证据明确区分。

后续工作包括视觉精标、蕴含推理辅助、训练导出和按需取回的一体化验收。词表版本的实际覆盖度以及查询接口见本地运行文档。
