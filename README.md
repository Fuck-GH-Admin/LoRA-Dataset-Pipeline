# LoRA Dataset Pipeline

Pixiv 图片归档、检索与标注流水线。GitHub 保存原始元数据、派生索引、标注结果与工具；夸克网盘保存图片归档。用户本地双模型已经完成首轮粗标，后续由 GPT 直接校订，不再增加常规打标模型。

## 0. 必读文档（所有新会话和执行代理）

开始任何图片取回、标注、校订、词表查询或训练导出任务前，必须读取当前分支上的以下四份文档的完整内容，不得只读 README 或沿用旧会话中的摘要。按下列顺序阅读：

| 顺序 | 必读文档 | 必须掌握的内容 |
| --- | --- | --- |
| 1 | [Pixiv 数据集存储与取回规范 V1.1](docs/STORAGE_AND_TRANSFER_SPEC_V1.md) | 原始数据位置、作品与页码主键、package 映射、分卷、哈希校验、授权及安全边界 |
| 2 | [粗标、GPT 校订与 Danbooru 词表设计规范](docs/TAGGING_AND_VOCAB_PIPELINE_SPEC_V1.md) | 已有双模型的职责、GPT 纠错/补漏/消歧/主次调整、非原创角色名称、双语输出、数据契约 |
| 3 | [本地粗标与 Danbooru 词表操作文档](docs/LOCAL_TAGGING_AND_VOCAB.md) | 既有粗标的读取与关联、词表版本、SQLite/HTTP 查询及 Actions 操作入口 |
| 4 | [Resource-First 多会话协调规范 V1.2](docs/RESOURCE_FIRST_COORDINATION_V1_2.md) | Coordinator/Worker 分工、任务认领、标签、范围冲突、提示词模板及分支策略 |

一个或多个 Coordinator 负责决定目标、拆分范围并发布 queued 任务；所有 Worker 使用同一份[通用启动提示词](prompts/WORKER_SESSION_PROMPT.md)。Worker 启动后自行从已发布队列中认领一项任务，并在同一次原子更新中声明目标。多个 Coordinator 共用 `tasks/registry/active-scope-index.json` 做 SHA-CAS 范围冲突控制；夸克取回通过 `tasks/registry/retrieval-queue.json` FIFO 排队。普通取回/精标任务直接在 main 的唯一任务目录提交，不创建临时分支；共享基础设施代码改动才按需使用功能分支。

根据任务继续阅读实际运行清单、相应工作流与脚本；需要使用本地夸克 CLI 时另读 [LOCAL_USAGE.md](docs/LOCAL_USAGE.md)。规范描述目标与契约；实际分支代码、运行清单及可复核的测试证据用于确认当前实现状态。若文档与实现不一致，应明确指出并解决实际执行障碍，不得把计划、模拟测试或历史试点当作已验收的生产能力。

### 当前执行入口与进度（2026-12-04）

| 环节 | 入口与实际状态 |
| --- | --- |
| 原始元数据和索引 | `metadata/db.sqlite`、`metadata/pixiv_downloads/`、`metadata/catalog.sqlite`、`metadata/package-manifest.jsonl`；Manifest 当前记录 5,602 个 Package、5,439 位作者和 32,065 张静态图片页 |
| 已有双模型粗标 | [pixiv-dual-20261203 运行清单](tags/raw/pixiv-dual-20261203/run-manifest.json)；11 个 JSONL 分片，32,065 页中两个模型各有 32,029 成功、36 失败、0 待处理 |
| 离线 Danbooru | [版本清单](vocab/manifest.json)、[查询脚本](scripts/vocab/query.py)、[Offline Danbooru vocabulary lookup](.github/workflows/danbooru-vocab-lookup.yml)；已有成功运行证据，当前公开快照不含 Wiki 正文 |
| 真实夸克取回 | main 共享普通 Artifact 已完成真实单包取回与工作区 SHA-256 / ZIP CRC 恢复：[Run 47181180475](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/actions/runs/47181180475)；历史加密测试分支已退役 |
| 取回实现收敛 | [PR #1](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/pull/1) 已合并。main 的 `.github/workflows/quark-temp-export.yml` 使用 Manifest 定向取回、1007 重试、每 Package 独立普通 Artifact。见 [共享取回操作](docs/SHARED_PACKAGE_RETRIEVAL.md)；真实多卷、多包、并发 Worker 仍由 Round 01 验收 |
| GPT 校订与导出 | Ray 已有完整 21 页视觉校订结果；ASK/出水ぽすか的最终状态以各自最新 task/report 为准。V1.2 角色字典与 Caption 占位符规范已更新；V1.2 的通用导出与确定性校验实现仍需统一验收 |
| 多会话任务协调 | [TASK_REGISTRY_SPEC_V1.md](docs/TASK_REGISTRY_SPEC_V1.md)、[认领模板](tasks/templates/claim.template.json)、[认领 Schema](tasks/schemas/claim.schema.json)、[共享范围索引](tasks/registry/active-scope-index.json)、[取回 FIFO 队列](tasks/registry/retrieval-queue.json)、[Package Artifact 缓存](tasks/registry/package-cache.json)、[通用 Worker 提示词](prompts/WORKER_SESSION_PROMPT.md) 已建立。一个或多个 Coordinator 发布任务，所有 Worker 使用同一提示词并原子认领/声明目标 |

**存储约束不等于筛选约束：** 普通完整 ZIP ≤450,000,000 bytes，夸克传输分卷 ≤45,000,000 bytes；取回 Artifact 必须低于当前工作区实际取回限制，必要时拆分。可选择任意数量的 Package，不限制作者作品数或图片张数。公网 Pixiv 图片默认使用普通 Artifact 和 SHA-256 完整性校验，不强制 RSA/AES 文件加密；授权凭证仍必须保密。Ugoira 原始帧 ZIP 按独立资产规则处理。

### Round 02：25 个 Worker 的 Resource-First 测试

1. Coordinator 完整阅读上述必读文档，检查当前 main、取回 PR/工作流状态、共享基础设施和现有任务；选择作者并拆分为范围清晰的 queued 任务。
2. Coordinator 从 Catalog 与 Package Manifest 选择作者，明确 author_id、作品数、静态图片页数、所有关联 package_id、总字节数与粗标覆盖情况；使用 active-scope-index 的 SHA-CAS 预留范围，成功后发布 queued 任务。不能把一个作者的部分 Package 宣称为完整作者；如有独立 Ugoira、缺失或不纳入静态测试的资产，明确列出。
3. 所有 Worker 使用同一份 [通用提示词](prompts/WORKER_SESSION_PROMPT.md)，自行认领一项 queued 任务，并在同一次更新中声明目标。需要取回时进入 retrieval-queue FIFO；未轮到时等待，不绕过队列。
4. Worker 使用 [共享取回操作](docs/SHARED_PACKAGE_RETRIEVAL.md)，先查询共享缓存；没有有效缓存才申请 FIFO 许可并提交不可变 request 文件触发 main Action。按 Package 分别取回，验证分卷记录、完整 ZIP SHA-256、CRC 与页路径。不要使用退役分支或旧 RSA/AES 流程。若入口、授权、Artifact 下载或实际哈希校验阻塞，更新 claim 为 blocked 并记录原因；不泄露凭证、不把原图写入 Git、不把模拟测试记为实测。
4. 使用 `(work_id, page)` 及可用的 SHA-256 关联每张实际原图、Pixiv 原始作品 JSON 与已发布的两个模型预测。作品级 Tags 是线索而不是每页标签；不重跑成功的粗标记录，不新增第三模型。
5. GPT 直接完成整批视觉校订：先读 Pixiv Tags 和标题/简介，再看原图与粗标，保留正确标签，删除错误标签，主动消歧、修正、补漏并调整主体和次要元素。确认非原创虚构角色时必须保留规范角色名及有证据的所属作品；仅在确实无法确认时记录未决及原因。角色字段、标签分组与自然语言描述按设计规范执行。
6. 使用固定版本 Danbooru 离线词表批量规范化，保留词表未命中/歧义及处理记录。生成英文 Danbooru Tags、英文自然语言 Caption、独立中文检索标签与中文描述。普通程序只做结构、主键、重复、哈希、类别和词表一致性等确定性校验，不再增加语义打标或模型审核层。
7. Worker 将校订结果及验收报告保存到 claim 指定的 `tasks/results/<task_id>/`，说明作者/作品/页/package 覆盖数、成功/失败/未决、实际执行证据、词表版本及可追溯的修改记录；抽样展示至少 10 张（不足则全部）中英文结果供用户验收，同时保留完整批次结果。原始图片、原始 JSON 和已发布粗标保持不变；不得自行合并未获授权的 PR 或泄露敏感信息。

---

仓库同时保留夸克网盘授权范围检查工作流和内置夸克 CLI（`quark-skill/`）。以下是原有授权、CLI 与故障排查说明。

## 目录结构

```
.github/workflows/
  quark-scope-check.yml      # 只读授权范围检查（主用途）
  quark-network-smoke.yml    # 网络连通性冒烟测试
scripts/
  local_tagging/             # 本地双模型粗标工具
  vocab/                     # Danbooru 词表工具
quark-skill/                 # 内置夸克 CLI（不含任何凭证）
  scripts/quark-drive.cjs    # CLI 主程序（esbuild 单文件，无需 npm install）
  scripts/hash-worker.cjs
  references/                # 各命令参考文档
  SKILL.md                   # 上游技能说明
docs/
  RESOURCE_FIRST_COORDINATION_V1_2.md # Coordinator 预取与 Worker 任务/检查点规范\n  TASK_REGISTRY_SPEC_V1.md   # V1.1 历史协议
tasks/
  claims/                    # Coordinator 发布任务；Worker 原子认领同一记录
  registry/                  # 多 Coordinator 范围索引与取回 FIFO 队列
  templates/                 # claim 模板
  schemas/                   # claim/registry JSON Schema
  results/                   # 每个 task_id 独立的结果目录
prompts/
  COORDINATOR_SESSION_PROMPT.md  # Coordinator 启动提示词
  WORKER_SESSION_PROMPT.md      # 所有 Worker 共用的启动提示词
```

任务登记规范：[TASK_REGISTRY_SPEC_V1.md](docs/TASK_REGISTRY_SPEC_V1.md) · [claim 模板](tasks/templates/claim.template.json) · [claim Schema](tasks/schemas/claim.schema.json) · [范围索引](tasks/registry/active-scope-index.json) · [取回队列](tasks/registry/retrieval-queue.json) · [Package Artifact 缓存](tasks/registry/package-cache.json)。

- Coordinator 启动提示词：[COORDINATOR_SESSION_PROMPT.md](prompts/COORDINATOR_SESSION_PROMPT.md)
- 所有 Worker 统一使用：[WORKER_SESSION_PROMPT.md](prompts/WORKER_SESSION_PROMPT.md)

**Round 01 的 10 项任务作为历史测试记录保留；其中已提交结果继续验收，未完成任务由 Round 02 Coordinator 按 V1.2 规则取消。Round 02 目标为 25 个 Worker、130 张静态图片页。** [Round 01 任务计划与共享 Artifact](tasks/rounds/round01-plan.json) · [输入预检报告](tasks/rounds/round01-preflight-report.json) · [历史分支退役登记](docs/BRANCH_RETIREMENT_20261204.md) · [共享 Package 取回操作](docs/SHARED_PACKAGE_RETRIEVAL.md)。只有 main 用于普通数据任务。

Coordinator 先完成资源预取、恢复校验和 25 项任务发布。用户随后把同一份 Worker 提示词复制给 25 个会话；Worker 自行原子认领一项 ready 任务。Worker 不再负责 Quark 取回或 FIFO 等待。

> `quark-skill/` 是本仓库的 vendored 副本，工作流直接使用它，不再从上游下载。
> **凭证永远不进仓库**，只通过 GitHub Actions Secret 注入。

---

## 一、配置授权凭证（只做一次）

### 1. 在夸克 App 中创建受限授权

**这一步决定 token 能看到哪些文件，务必先做。**

1. 打开夸克 App → 我的 → 登录授权管理 → 其他AI助手授权
2. 新建或修改授权 → **不要选「全部文件」**
3. 只勾选一个专用的空目录（例如 `traindata/test`）

> 默认授权范围是「全部文件」。如果选了全部，`quark-scope-check` 会因根目录可见条目过多而失败（exit 11），这是预期保护行为。

### 2. 获取授权码

在夸克 App 的授权流程中获取形如 `CAC-xxxxxxxx...` 的授权码。

**授权码约 30 分钟过期**，拿到后立刻用。

### 3. 用授权码换取本地凭证

```bash
cd quark-skill

# 登录（会写入 deepseek/config.json）
node scripts/quark-drive.cjs login --token "$QUARK_CODE"
```

成功后 `deepseek/config.json` 里会有 `accessToken` + `refreshToken`。

**先本地验证范围对不对**：

```bash
# 看根目录能看到几个条目
node scripts/quark-drive.cjs browse --parent-fid 0 --all
```

受限授权下应该只看到你选的那个目录。

### 4. 写入 GitHub Secret

**不要把 config.json 提交到仓库，也不要发到 Issue/PR/聊天。**

```bash
# 管道直接写入，内容不会出现在终端或 shell 历史里
base64 -w0 quark-skill/deepseek/config.json \
  | gh secret set QUARK_CONFIG_B64 \
      --repo Fuck-GH-Admin/LoRA-Dataset-Pipeline
```

也可以手动在仓库 Settings → Secrets and variables → Actions 中创建名为 `QUARK_CONFIG_B64` 的 Secret，值是上面 `base64 -w0` 的输出。

### 5. 换授权后要同步更新 Secret

重新登录换了 token 之后，Secret 里的旧凭证就失效了，必须重跑第 4 步。

```bash
base64 -w0 quark-skill/deepseek/config.json \
  | gh secret set QUARK_CONFIG_B64 --repo Fuck-GH-Admin/LoRA-Dataset-Pipeline
```

---

## 二、运行授权范围检查

进入 **Actions → Quark read-only authorization scope check → Run workflow**。

或者命令行：

```bash
gh workflow run quark-scope-check.yml --repo Fuck-GH-Admin/LoRA-Dataset-Pipeline
gh run list --repo Fuck-GH-Admin/LoRA-Dataset-Pipeline --workflow=quark-scope-check.yml --limit 1
gh run view <run-id> --repo Fuck-GH-Admin/LoRA-Dataset-Pipeline --log
```

### 退出码含义

| 退出码 | 含义 | 处理 |
|---|---|---|
| `0` | **PASS**：根目录恰好 1 个目录，且该目录为空 | ✅ 授权范围符合预期 |
| `0` | 根目录为空（看不到任何条目） | 授权可能未生效，需确认 |
| `2` | 缺少 `QUARK_CONFIG_B64` Secret | 按上文第 4 步配置 |
| `3` | 仓库里找不到 CLI 入口 | 检查 `quark-skill/scripts/quark-drive.cjs` |
| `4` | CLI 缺少遥测关闭开关 | 拒绝运行，未发起任何认证请求 |
| `10` | `browse` 调用失败 | 看日志里的 CLI 原始错误 |
| `11` | **根目录可见条目 > 1** | 授权范围过宽，回第 1 步收窄 |
| `12` | 根目录条目数不是 1 | 同上 |
| `13` | 唯一可见项不是目录 | 授权应指向一个目录 |
| `14` | 目录缺少 FID | API 异常 |
| `15` | **上一层目录非空** | 授权指向的目录里有内容 |

### 安全检查（工作流自带）

- 只执行只读目录列表，**不下载文件内容**
- **不上传、移动、重命名、删除**任何内容
- 不上传 Actions Artifact
- 不打印文件名、FID 或 Token
- 确认 CLI 含 `QK_E2E_ACTIVE` / `QK_E2E_WPK` 遥测开关才继续
- 运行环境：`QK_E2E_ACTIVE=1`、`QK_E2E_WPK=0`，不传 `--session-input`

---

## 三、夸克 CLI 基本操作

CLI 入口：`quark-skill/scripts/quark-drive.cjs`（Node.js ≥ 18，无需 `npm install`）

### 必需的环境变量

CLI 靠环境变量识别 agent 渠道，缺了会报 `code -104 无法识别当前 Agent 环境`：

```bash
export DSH_HOME="$HOME/.dsh"
export DSH_SESSION_ID="my-quark-cli"
```

### ⚠️ 国内服务必须直连，不要走代理

夸克网盘和阿里云 OSS 都是国内服务。走代理会导致大文件上传分片 ACK 超时（60 秒窗口传不完 4GB 分片），反复失败。

如果本机有全局代理，加白名单：

```bash
export NO_PROXY="localhost,127.0.0.1,::1,.quark.cn,.aliyuncs.com,.aliyun.com,.uc.cn,.ucweb.com,.taobao.com,.alicdn.com"
export no_proxy="$NO_PROXY"
```

### 常用命令

```bash
cd quark-skill

# 账号信息（VIP、容量）
node scripts/quark-drive.cjs get-user-info

# 浏览目录（--parent-fid 0 是根目录）
node scripts/quark-drive.cjs browse --parent-fid 0 --all

# 搜索
node scripts/quark-drive.cjs search --keyword "关键词" --stdout-only

# 创建文件夹
node scripts/quark-drive.cjs create-folder --dir-path "新文件夹"

# 上传文件 / 目录
node scripts/quark-drive.cjs upload /path/to/file --parent-fid <目标目录fid>

# 下载（CLI 限制单文件 50MB，大文件用客户端）
node scripts/quark-drive.cjs download --fid <文件fid> --output-dir ./downloads
```

完整命令列表：`node scripts/quark-drive.cjs --help`
各命令参考：`quark-skill/references/*.md`

### 关于 `browse` 的 `hasMore`

`browse --page-size N` 的 `hasMore` **只表示服务端还有下一页**，不代表文件多。

- `--page-size 1` + 只有 1 个条目 → `count=1, hasMore=true`（因为确实还有页可翻）
- `--all` → `count=1, hasMore=false`

判断条目总数请用 `--all`，或看 `count`。工作流里因此把 `--page-size` 设为 2 并只按 `count` 判断范围宽度。

---

## 四、已知限制与坑

| 限制 / 症状 | 说明 |
|---|---|
| `code -104` | 缺 `DSH_HOME` / `DSH_SESSION_ID` |
| 上传反复 `ACK timeout` | 走了代理，或上行带宽被占满（如 BT 做种）。家宽上行通常 30 Mbps |
| `53000 服务器内部异常` | 夸克服务端抽风，不是本地问题，重试即可 |
| 下载 `52428800` 限制 | CLI 单文件下载上限 50MB，大文件用网盘客户端 |
| 授权码 30 分钟过期 | 超时重新执行 `login` |
| 授权范围默认「全部文件」 | 必须在 App 里手动改成受限目录 |
| 换 token 后 Secret 失效 | 每次重新登录都要重设 `QUARK_CONFIG_B64` |
| `search` 对中文分词不准 | 部分中文名搜不到，用 `browse` 按 FID 列目录更可靠 |

---

## 五、故障排查

### 工作流 exit 11：根目录可见条目 > 1

授权范围太宽。回「一、1」在夸克 App 里改成只勾一个空目录。

### 工作流 exit 15：授权目录非空

授权指向的目录里有内容。改授权指向一个真正的空目录，或接受这个结果（说明范围仍是收敛的，只是目标目录不空）。

### 工作流 exit 10：browse 失败

看日志里 `----- CLI stderr -----` 部分。常见原因是 token 过期（重新登录 + 更新 Secret）。

### 本地能跑，Actions 里失败

检查 Secret 是否是最新的（换 token 后要重置）。可以对比本地 `config.json` 里 `update_time` 和 Secret 的更新时间：

```bash
gh secret list --repo Fuck-GH-Admin/LoRA-Dataset-Pipeline
```

---

## 六、安全清单

- [ ] `config.json` 从未提交到仓库（检查 `git log --all -- '*config.json'`）
- [ ] Secret 只通过管道写入，没粘贴到聊天/Issue/PR
- [ ] 授权范围是受限目录，不是「全部文件」
- [ ] 本地授权备份用完即删
- [ ] 怀疑泄露时，在夸克 App「第三方授权管理」撤销，然后重新走流程
