# Pixiv 数据集存储与取回规范

> 当前部署说明：原始数据与存储/传输契约不变；下文历史 GitHub 任务状态与 SHA-CAS 操作已由 [V2.1 服务器协调协议](COORDINATION_V2_SERVER_PLAN.md) 取代。服务器小包缓存是临时预取，不改变原始图片长期保存位置。

- 版本：V1.1（补充超大作品与 Ugoira 例外规则）
- 状态：**V1.1 存储契约已确定；原始元数据、Catalog、Package Manifest 与作者归档已发布。真实夸克 Package 取回已在测试分支验证；main 已合并共享、无强制加密的取回入口，并完成真实单包 Artifact 恢复。**
- 适用仓库：`Fuck-GH-Admin/LoRA-Dataset-Pipeline`
- 最后更新：2026-12-04

本文是数据整理和上传时的依据。未经确认，不要擅自改变原始目录、文件名、作品关联规则或存储职责。

## 1. 总体原则

采用双端分工：

| 位置 | 保存内容 | 不保存内容 |
|---|---|---|
| GitHub 仓库 | PixivUtil2 原始 `db.sqlite`、原始作品 JSON、派生检索索引、图片归档清单、标签和任务结果 | 原始图片文件、夸克授权凭证 |
| 夸克网盘 | 按作者组织的图片 ZIP 归档及其传输分卷 | JSON、`db.sqlite`、标签数据库、其他作品元数据 |

核心原则：

1. GitHub 是元数据和任务管理中心。
2. 夸克只承担图片压缩数据的存储与下载。
3. PixivUtil2 的原始目录和文件命名规则是数据来源，不为适配流水线而重排。
4. 原始数据库和 JSON 是源数据；流水线生成的索引是可重建的派生数据。
5. 所有图片取回都按作品 ID 定位，按需下载，不做无必要的全量取回。

## 2. PixivUtil2 原始数据约定

### 2.1 原始图片目录

本地源目录为 `pixiv_downloads/`，按作者分文件夹：

```text
pixiv_downloads/
└── 作者名 (作者ID)/
    ├── 作品ID_p0.jpg
    ├── 作品ID_p.json
    ├── 另一作品ID_p0.jpg
    ├── 另一作品ID_p1.jpg
    └── 另一作品ID.json
```

约定：

- 作者目录名保持 PixivUtil2 的原样：`作者名 (作者ID)`。
- 图片文件名保持原样：`作品ID_p页码.扩展名`，页码从 `0` 开始。
- 同一作品的所有页面属于同一个作品，通常共用一份 JSON。
- JSON 文件名后缀可能存在不同写法；关联时解析并使用**作品 ID**，不得依赖某一种固定后缀。
- 同一作品的所有图片页原则上放进同一个完整归档；只有当整件作品无法满足 450,000,000 bytes 上限时，才允许按连续页段拆分到多个完整归档，详见第 4.5 节。
- 不重命名、不转码、不缩放、不修改原始图片。

### 2.2 `db.sqlite`：下载台账

`db.sqlite` 是 PixivUtil2 下载时写出的原始数据库，记录作品 ID、作者 ID、标题、保存路径、入库时间等下载台账信息。

- 原样保存到 GitHub：`metadata/db.sqlite`。
- 它是下载记录来源，不是本项目的 Tag 检索来源。
- 当前用户报告的数据库约有 22,580 条作品记录；该数量会随下载变化，不作为固定校验值。
- 不擅自修改其表结构、字段或内容。
- 不假设数据库标签表有数据；当前已知标签表为空。

SQLite 快照要求：

- PixivUtil2 正在写入时，不得直接复制主数据库文件作为最终快照。
- 应先停止写入，或使用 SQLite Backup API 生成一致性快照。
- 如果数据库启用了 WAL 模式，必须确保 WAL 中的已提交事务已包含在快照中；不得只复制一个可能不完整的 `db.sqlite`。
- 更新 GitHub 中的原始数据库时，提交完整、一致的快照，不提交临时锁文件。

### 2.3 JSON：作品资料与 Tag 来源

图片旁的 JSON 是 PixivUtil2 根据 Pixiv 返回数据写出的作品资料，包含标题、简介、`Tags`、Pixiv 发布时间、尺寸、原链接等。

- 原样保存到 GitHub，目录结构镜像作者目录：`metadata/pixiv_downloads/作者名 (作者ID)/作品JSON`。
- 保留 JSON 原始文件名和内容，不因打包图片而移动到夸克。
- Tag 检索以 JSON 的 `Tags` 字段为准。
- 作品 JSON 与 `db.sqlite` 通过作品 ID 关联。
- JSON 文件名可能有后缀差异，解析时必须提取作品 ID，不要只按固定文件名模板匹配。
- 批量刷新 Tag 时，更新相应 JSON 的 `Tags` 字段；图片归档不因此重做。

**源数据优先级：** 作品 Tag、标题、简介等作品资料以对应原始 JSON 为准；下载记录以原始 `db.sqlite` 为准。两者职责不同，不相互替代。

## 3. GitHub 仓库布局

目标布局：

```text
LoRA-Dataset-Pipeline/
├── metadata/
│   ├── db.sqlite
│   ├── pixiv_downloads/
│   │   ├── 作者名 (作者ID)/
│   │   │   ├── 作品ID.json
│   │   │   └── ...
│   │   └── ...
│   ├── catalog.sqlite
│   └── package-manifest.jsonl
├── tags/
│   ├── source/       # 从 JSON 派生的原始 Tag 索引/导出
│   ├── generated/    # 模型生成的标签
│   └── reviewed/     # 审核后的标签
├── tasks/
├── reports/
├── scripts/
├── docs/
└── .github/workflows/
```

说明：

- `metadata/db.sqlite` 和 `metadata/pixiv_downloads/**` 是 PixivUtil2 原始元数据的 GitHub 副本。
- `metadata/catalog.sqlite` 是派生检索索引，可以从原始 JSON 和归档清单重建；不得把它当成原始数据库。
- `metadata/package-manifest.jsonl` 记录图片归档与作品的对应关系。
- 不为每一张图片或每一件作品创建一个独立索引文件；优先使用 SQLite 和批量 JSONL。
- `tags/` 中的模型标签、审核标签与 Pixiv 原始 `Tags` 分开保存，不能覆盖原始 JSON。
- 现有 `datasets/pixiv-20261201-500/` 是早期测试样本/产物；在明确迁移前，不将其误认为新的完整原始数据目录。

### 3.1 派生索引

`catalog.sqlite` 只负责加速查询，不取代源数据。至少需要支持：

- 通过作品 ID 查询作品、作者、页数、JSON 路径。
- 通过原始 Tag 查询作品 ID。
- 通过作者 ID 查询作品。
- 查询作品所属的图片 package。
- 查询图片页码、原始文件名及归档内路径。
- 保存本项目自有的分类字段（如普通/AI、R18/R18G、个人喜欢/收藏）。

分类字段属于本项目的整理信息，不要求改变 PixivUtil2 的作者目录结构，也不移动原始文件。具体分类由后续整理流程维护。

## 4. 夸克图片归档规范

### 4.1 目录

夸克中的作者目录与本地源目录对应，默认使用相同的 `作者名 (作者ID)` 名称。夸克拒绝原名中的字符时，可经确认后对夸克目录名做可逆转义。本地作者目录、ZIP 内相对路径和原始 JSON 路径保留原名。

已确认的目录名映射：

| 作者 ID | 本地目录与 ZIP 内目录 | 夸克目录（位于 `traindata/pixiv_downloads/`） | 原因 |
|---|---|---|---|
| `59688623` | `Ameもちᵕ̈*🍭 (59688623)` | `Ameもちᵕ̈%2A🍭 (59688623)` | 夸克拒绝目录名中的 `*` |

取回时以归档清单的 `quark_directory` 定位。已转义的记录也会标注 `quark_author_dir` 和 `quark_directory_alias_reason`，`author_dir` 仍为原始作者目录名。

夸克只放图片归档及分卷，不放 JSON、`db.sqlite`、Tag 文件或 catalog 数据库。

示例：

```text
pixiv_downloads/
└── Saclia (19920821)/
    ├── package-0001.zip.001
    ├── package-0001.zip.002
    ├── package-0001.zip.003
    └── package-0002.zip.001
```

### 4.2 完整归档和分卷大小

为兼容夸克单文件下载限制和 ChatGPT/Artifact 取回限制，使用保守的十进制字节上限：

| 对象 | 上限 | 说明 |
|---|---:|---|
| 完整 ZIP 归档 | 450,000,000 bytes（450 MB） | 一个完整、可独立解压的 ZIP |
| 单个传输分卷 | 45,000,000 bytes（45 MB） | 低于夸克 50 MB 单文件限制 |
| 单次会话取回包 | 不超过 450,000,000 bytes | 给 Artifact 封装和传输开销留余量，低于 512 MB 取回限制 |

不要把 450 MB 的完整 ZIP 直接上传到夸克。先按字节切分为不超过 45,000,000 bytes 的分卷。

### 4.3 分卷格式

- 每个 package 首先生成一个普通、独立、可测试的 ZIP 文件，例如 `package-0001.zip`。
- 再将该 ZIP 按字节切片，命名为 `package-0001.zip.001`、`package-0001.zip.002` 等。
- 这些分卷是普通字节切片，不是 ZIP 多磁盘归档；下载后按编号顺序拼接即可还原：
  `cat package-0001.zip.001 package-0001.zip.002 ... > package-0001.zip`。
- 每个分卷和完整 ZIP 都必须有 SHA-256。
- 拼接后执行 ZIP 完整性测试，再提取文件。
- 分卷缺失、重复、顺序错误、大小不符或哈希不符时必须停止，不得把不完整图片交给模型。

### 4.4 归档内容

- 一个作者可以有 1 到 N 个完整 ZIP。
- 一个完整 ZIP 只包含该作者的图片文件。
- 按作品 ID 分组；同一作品的全部页面原则上位于同一个完整 ZIP；超大作品按第 4.5 节拆成多个完整 ZIP。Ugoira 原始帧 ZIP 按第 4.6 节单独保存。
- ZIP 内保留原始图片文件名和可还原的作者相对路径。
- 不把 JSON、数据库、标签文件混入图片 ZIP。
- 不转码或修改图片原件。默认使用 ZIP Store（不重新压缩已压缩的图片）；若后续样本测试证明其他压缩方法有明显收益，再单独调整规范。

### 4.5 超大多页作品（例：作品 141193997）

整件作品无法满足单个完整 ZIP 不超过 450,000,000 bytes 时，允许一个逻辑作品对应多个物理 package。这是普通作品规则的明确例外，不视为作品拆散或数据缺失。

处理规则：

- 以作品 ID 作为唯一逻辑主键；作品的 JSON 仍然只在 GitHub 保存一份，不复制到夸克。
- 根据每页原始文件的实际字节大小分配归档，不按固定页数平均切分。
- 优先按原始页码顺序组成连续页段；每个完整 ZIP 不超过 450,000,000 bytes。
- 每个子归档使用独立且稳定的 `package_id`，例如 `<author_id>-<work_id>-001`、`<author_id>-<work_id>-002`。
- 同一作品可以出现在多个 package 的清单中，但每个 package 只记录自己实际包含的页码。
- 所有关联 package 的页码集合必须完整覆盖作品的 `0..page_count-1`，不得遗漏、重复或超出范围。
- 如果任务只需要部分页面，只下载包含这些页码的 package；如果任务要求完整作品，则下载该作品关联的全部 package。
- 每个完整 ZIP 仍按第 4.3 节切分为不超过 45,000,000 bytes 的传输分卷。

以作品 `141193997` 为例：它有 71 页、约 997 MB，不能放进一个 ZIP。应按每页实际大小划分为多个连续页段，生成若干个均不超过 450,000,000 bytes 的独立 ZIP。页数分配只是打包结果，不预先固定为平均页数。

若单张图片本身就超过 450,000,000 bytes，则不再尝试将其放入超大 ZIP；保留该图片原始字节，对原文件直接按不超过 45,000,000 bytes 切片，下载后拼接并校验原文件 SHA-256。

### 4.6 Ugoira 动画原始帧 ZIP（当前约 38 件）

PixivUtil2 保存的 Ugoira 原始帧 ZIP 是作品原始资产，不按普通静态图片处理。

处理规则：

- 保留 PixivUtil2 下载的原始 ZIP 文件，不解压、不转码、不重新压缩，也不把帧转换成 GIF、WebP 或视频。
- 每件 Ugoira 作为独立资产保存，并通过 `work_id` 与 GitHub 上对应作品 JSON 关联。
- 不把 Ugoira 原始 ZIP 再嵌套进普通图片 package，以免二次封装、重复处理和增加取回成本。
- 如果原始 Ugoira ZIP 不超过 45,000,000 bytes，可按原文件直接上传夸克，保持原始文件名。
- 如果超过 45,000,000 bytes，则对原始 ZIP 文件本身进行字节切片，命名为原文件名追加 `.001`、`.002` 等序号；每片不超过 45,000,000 bytes。
- 下载后按序拼接，必须与原始 ZIP 的 SHA-256 一致，再按需解压帧。
- Ugoira 的原始 ZIP 大小可以超过 450,000,000 bytes；此时不受普通完整图片 ZIP 的 450 MB 上限约束，但必须按 45 MB 传输分卷，并在取回时拆成多个不超过 450,000,000 bytes 的临时 Artifact（或按需只取回所需数据）。
- GitHub manifest 应记录 `asset_type: "ugoira_archive"`、`work_id`、原始文件名、原始大小、原始 SHA-256、夸克相对路径及每个字节分卷的编号、大小和 SHA-256。

这 38 件 Ugoira 按同一规则逐件处理；不因为数量少而将其混入普通图片归档。

## 5. 归档清单与关联

`metadata/package-manifest.jsonl` 是图片归档映射的权威清单。每行描述一个完整 package，或一个独立 Ugoira 原始 ZIP 资产，至少包含对应类型所需字段：

- `package_id`：全局唯一 package ID。
- `author_id`、`author_name`：所属作者。
- `archive_name`：完整 ZIP 文件名。
- `archive_size`、`archive_sha256`：完整 ZIP 大小和哈希。
- `volumes`：按顺序排列的分卷文件名、大小和 SHA-256。
- `works`：该 package 包含的作品 ID、页数，以及每页原始文件名/ZIP 内路径。普通作品通常只关联一个 package；超大作品允许关联多个 package，每个 package 只列出实际包含的页码，所有 package 合起来必须覆盖完整页码集合且不得重叠或遗漏。
- 对独立 Ugoira 资产，记录 `asset_type: "ugoira_archive"`、`work_id`、原始 ZIP 文件名、原始文件大小与 SHA-256，以及分卷清单；它不作为普通图片 ZIP 的嵌套文件。

清单不应依赖作者名作为唯一标识；作者 ID 和作品 ID 才是稳定关联键。

夸克 FID 是运行时定位信息。由于仓库当前为公开仓库，默认不把可用于枚举网盘目录的 FID、授权配置或 Token 写入公开清单；Actions 应使用受限授权，在运行时通过作者目录和分卷文件名解析 FID。若后续确认需要持久化 FID，应先评估公开暴露风险。

## 6. Actions 按需取回流程

目标是按作品 ID、Tag 或作者检索并只下载必要图片，而不是每次全量下载。

标准流程：

1. Checkout GitHub 元数据和索引。
2. 从 `catalog.sqlite` 查询目标作品 ID；若索引缺失或过期，则从原始 JSON 重建。
3. 查询这些作品所属作者、package ID 和归档内路径，以及是否为超大作品或 Ugoira。
4. 普通作品按 package 去重；超大作品可能对应多个 package，按目标页码选择所需 package，若任务要求完整作品则取回该作品关联的全部 package。Ugoira 则按独立原始 ZIP 资产取回。
5. 对目标 package 去重；同一 package 即使命中多个作品，也只下载一次。
6. 使用 GitHub Actions Secret 中的夸克授权配置；不得将凭证写入仓库、日志或 Artifact。
7. 通过夸克 CLI 下载所需分卷，每卷不得超过 45,000,000 bytes。
8. 校验每个分卷 SHA-256，按序拼接完整 ZIP 或原始 Ugoira ZIP，再校验完整文件 SHA-256；普通 ZIP 执行 ZIP 完整性测试，Ugoira ZIP 保持原始字节不变。
9. 只提取任务所需的作品图片，不要求把整个作者目录交给模型。
10. 默认可将完整归档封装为一个临时 Artifact。若聚合 Artifact 超过当前连接器单文件物化限制（100 MB），必须改用原始分卷 Artifact 模式：每个不超过 45,000,000 bytes 的原始 volume 单独上传为 Artifact，逐卷下载到本地工作区后拼接；不得因聚合 Artifact 过大而跳过本地恢复或复用旧记录。超大作品的多个 package 或 Ugoira 取回结果超过单个 Artifact 限制时，同样拆分为多个 Artifact。
11. Artifact 只用于短期中转，设置尽可能短的保留期；不得将临时 Artifact 当作长期数据源。若聚合包不能安全物化，按 Manifest 原始分卷分别生成 Artifact；原始卷 ≤45,000,000 bytes，外层 ZIP 可有少量元数据开销。Coordinator/Worker 在本地按卷号拼接并校验完整归档 SHA-256 与 ZIP CRC。

### 6.1 遥测禁用要求

用户已明确要求禁止夸克 CLI 遥测。所有 Actions 和本地自动化调用必须：

- 不传入 `--session-input`。
- 设置 CLI 已提供的遥测关闭环境变量（当前测试工作流使用 `QK_E2E_ACTIVE=1`、`QK_E2E_WPK=0`）。
- 每次更新 CLI 版本后重新核验关闭逻辑。
- 如果无法确认遥测确实关闭，工作流必须在认证和文件操作前失败退出；不得把“设置了环境变量”直接等同于已经证明无遥测流量。
- 不记录 Token、Refresh Token、Cookie、完整授权配置或可能包含凭证的原始请求/响应。

## 7. 同步和更新规则

- PixivUtil2 新增作品：同步新增/变更的 JSON，并为新增图片生成新 package。
- PixivUtil2 刷新作品 Tags：只同步对应 JSON，并重建或增量更新 `catalog.sqlite`；不重新上传未变化的图片。
- 原始 `db.sqlite` 更新：生成一致性快照后再同步。
- 已上传的图片归档默认不可变。新增图片优先创建新的 package 序号，不要为了少量新增图片重做旧 package。
- 图片内容发生变化时，以 SHA-256 判断是否需要更新对应归档。
- 每次上传完成后，先验证远端文件数量、大小和 SHA-256，再把 package 标记为可用。
- 批量上传保留可恢复的进度台账和分卷校验结果。重启后复用已完成的分卷，继续传输和校验剩余分卷。完整归档通过回读校验后，清理该归档的本地暂存副本。

## 8. 多会话与任务隔离（V1.4）

- 任意数量 Coordinator 可以同时工作；不使用外部服务或全局调度器。
- Coordinator 从静态作者索引随机扫描，按作者级 claim 原子认领；同一作者同一轮只有一个有效 owner。
- 每个 Worker task 只含一个作者；大作者按完整作品拆分。所有 Worker task 使用同一 Schema 和提示词。
- Worker 直接对任务文件执行 SHA-CAS 认领，不再使用单独锁文件。
- Package Artifact 由所属 author claim 记录短期引用；不建立共享长期 Package 缓存。原始 JSON、db.sqlite 和图片归档均只读。
- 详见 docs/RESOURCE_FIRST_COORDINATION_V1_2.md 的 V1.4 协议。

## 9. 上传前检查清单

### GitHub 元数据

- [ ] 上传原始 `db.sqlite`，确认是 SQLite 一致性快照。
- [ ] 按原作者目录上传原始 JSON。
- [ ] 保留 JSON 原始文件名和内容。
- [ ] 确认 JSON 可通过作品 ID 与数据库记录关联。
- [ ] 不把 Tag 当作数据库原始标签表内容；Tag 来源是 JSON 的 `Tags`。
- [ ] 生成/更新 package manifest 和派生 catalog。
- [ ] 不上传夸克 Token、Refresh Token、Cookie、授权配置或其他凭证。

### 夸克图片归档

- [ ] 夸克目录按 `作者名 (作者ID)` 建立。
- [ ] 每个作者可有多个 package。
- [ ] 每个完整 ZIP ≤ 450,000,000 bytes。
- [ ] 每个传输分卷 ≤ 45,000,000 bytes。
- [ ] 普通作品的所有图片页在同一个 ZIP；超过 450,000,000 bytes 的超大作品按连续页段拆分到多个 ZIP，并确认页码无遗漏、无重复。
- [ ] Ugoira 原始帧 ZIP 独立保存，不解压、不转码、不重新压缩；超过 45,000,000 bytes 时按字节切片。
- [ ] ZIP 只包含图片，不包含 JSON、数据库或 Tag 文件。
- [ ] ZIP 内文件名保持原样。
- [ ] 每个分卷和完整 ZIP 都生成 SHA-256。
- [ ] 下载拼接后通过 SHA-256 和 ZIP 完整性检查。

## 10. 仓库公开性与 GitHub 限制

当前仓库为公开仓库。因此，放入 GitHub 的原始 JSON、`db.sqlite`、作品标题、简介、Tags、作者 ID 和本地相对路径都会公开可读。上传前应确认接受这一点。

- 任何夸克授权配置、Token、Cookie、会话密钥都不得进入 Git 历史。
- 大批量 JSON 应通过一次或少量 Git 提交批量上传，不要为每个 JSON 单独创建提交。
- 上传前检查 `db.sqlite` 和单个 JSON 文件大小，以及仓库整体体积；若触及 GitHub 单文件限制或仓库体积限制，先停止并重新评估，不要擅自改用付费存储。
- 原始 SQLite 数据库按快照更新，不要每个标注任务都重新提交一份数据库。
- 由于 Git 会保留历史版本，频繁改写大型二进制数据库会增加仓库体积；应仅在 PixivUtil2 台账确实变化时更新快照。

## 11. 当前实现状态（2026-12-04）

本规范定义存储契约。main 已完成真实单包普通 Artifact 流程；多卷、多包与多 Worker 仍需逐项验收。

| 能力 | 当前状态 | 证据与限制 |
|---|---|---|
| 原始 PixivUtil2 `db.sqlite` 与作品 JSON 快照 | 已发布快照 | 位于 `metadata/`；后续增量同步与一致性快照仍需按第 2 节执行 |
| `catalog.sqlite` 与作者/作品/图片页索引 | 已发布并被批次输入工作流使用 | 按 `(work_id, page)` 关联；Catalog 是可重建派生数据 |
| 作者图片 ZIP 归档及 Package Manifest | 已发布 | `metadata/package-manifest.jsonl` 当前包含作者、作品、页、Package、分卷大小和哈希 |
| 超大作品拆包、Ugoira 独立资产 | Manifest 已包含相应记录 | 实际使用时仍须按第 4.5/4.6 节校验页码覆盖和原始字节 |
| ≤450 MB 完整 ZIP、≤45 MB 传输分卷 | 已在现有归档中使用 | Ray、ASK、出水ぽすか的真实 Package 取回包含单卷或多卷样本；仍须逐包校验 Manifest 哈希 |
| Danbooru/粗标输入随任务提取 | 已有专用 Actions | 读取已发布粗标分片和固定词表版本，不重复推理 |
| 夸克 Package 定向取回 | 测试分支真实取回已验证 | Ray、ASK、出水ぽすか的 Package 已完成真实夸克下载、分卷/归档校验及 Artifact 上传；`1007` browse 间歇异常通过有限重试恢复 |
| main 上统一 Package 取回入口 | 已合并 | PR #1、Git diff 请求触发修复；见 [共享取回操作](SHARED_PACKAGE_RETRIEVAL.md) |
| 普通 Artifact 与工作区恢复 | 真实单包成功 | [Run 47181180475](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/actions/runs/47181180475)，Artifact 15763356444 已在协调工作区下载并复核 SHA-256 与 CRC；不同 Worker 复用仍需测试 |
| 多 Package Artifact 自动拆分 | 已实现每 Package 一个 Artifact | 当前 5,602 个 Package 全部小于 450 MB。多个包独立上传；单个归档超过 450 MB 的未来例外需实现分段取回，不能误称已支持。手工批量单次受 GitHub matrix 256 job 上限约束，可分多次运行 |
| 多会话任务认领 | 规范与模板已建立 | 见 `docs/RESOURCE_FIRST_COORDINATION_V1_2.md`（V1.3，旧 FIFO 文档只供审计）；第一阶段由单一 Coordinator 通过仓库 JSON claim 记录分配，尚不引入额外常驻服务 |

**重要：** 历史测试分支已退役。main 单包成功只证明当前真实取回及工作区恢复；不等同于多卷、多包、超大作品与多 Worker 并发全部通过。

在完成真实多卷、多 Package、跨 Worker 普通 Artifact 复用及完整并发任务验收前，不要把整条流水线标记为全面生产验收完成。
