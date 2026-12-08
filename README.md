# LoRA Dataset Pipeline

Pixiv 数据集归档、检索与标注流水线。GitHub 保存原始元数据、索引、双模型粗标、词表、工具和精标结果；夸克保存原始图片归档。GPT 负责真实视觉精标。

## 服务器统一调度

- 通用 Coordinator 可并行运行。服务器 SQLite 原子认领作者、预检、生成完整作品边界的独立任务；Coordinator 负责取回、实际校验、及时发布，不为 Worker 指定任务或预组批。 新会话默认随机扫描 96 位作者（兼容 16–96）；实际认领数取决于可用作者，300 页是发布工作量参考而非保证值。
- Worker 每次领取一项任务，独立验证资源、逐页精标并保存检查点。完整提交并确认归档步骤，或确认释放局部受阻的未完成任务后，立即用相同会话领取下一项。未完成项保留已保存的页和剩余范围。服务端按当时可领取的已发布任务分配租约。
- 持续领取适用于所有任务大小，会话累计的页数和作者数用作统计。大作者按完整作品约 60 页划分，单件超大作品保留完整。每项有独立的范围、租约、epoch 和检查点，作者完整提交后归档。
- 通用 Coordinator 通过 GitHub Actions 取回并验证 Artifact。缓存 Coordinator 从服务器已缓存的原始 ZIP 验证完整作者并发布。两者共用作者租约和任务池，Worker 按任务计划逐包选择来源并独立验证。
- 活动轮次、作者/任务状态和检查点以服务器 SQLite 为准。GitHub main 只承担不可变取回请求、原始数据契约、最终完整作者成果和保留清单。旧 GitHub current-round.json 关闭是正常状态。
- 服务器工作目录：/srv/lora-dataset-pipeline/source；部署代码分支：feat/coordination-v2-server。状态用 python3 scripts/coordinator_v2_cli.py state 或 python3 scripts/worker_v2_cli.py state 实际查询；不手动创建新轮次或直接修改 SQLite。

## 启动入口

- [通用 Coordinator 提示词（GitHub Actions）](prompts/COORDINATOR_SESSION_PROMPT.md)
- [缓存 Coordinator 提示词（服务器小包）](prompts/CACHE_COORDINATOR_SESSION_PROMPT.md)
- [Worker 通用提示词](prompts/WORKER_SESSION_PROMPT.md)
- [服务器协作规范](docs/COORDINATION_V2_SERVER_PLAN.md)
- [共享 Package 取回操作](docs/SHARED_PACKAGE_RETRIEVAL.md)
- [独立服务器小包缓存](docs/SMALL_PACKAGE_SERVER_CACHE.md)

启动时连接 Bash-MCP-Tunnel 和 GitHub，记录服务器实际 `git rev-parse HEAD`，从该提交读取客户端脚本和规范。V2.4 Worker 在 `state` 和每次 `claim-next` 中使用 `--include-server-cache`，从 slot 1 按序领取。运行中的旧会话沿用各自固定的提示词，已结束的 session 保持关闭。认领前核对工具可用性，认领后按当前任务的 plan 从 GitHub 下载 Artifact 或用带租约的 `cache-read … --temporary-output` 读取原始 ZIP。每个缓存包接收成功后，立即用 `cache-ack --byte-proof` 释放该次传输占用的临时空间，再对任务全部资源独立验证。上下文压缩或回执丢失时，以本地台账和 `session-state` 恢复当前 slot。收尾核对服务端保存、释放和归档回执。

Worker 逐页登记需要人工复核的内容，服务端保留检查点并暂停该任务的自动分配。Coordinator 通过 `review-queue` 查询，按人工决定处置。资源故障或 Artifact 自然过期可查 `resource-queue`，由原 Coordinator 验证当前资源后恢复。已完整提交、尚待归档的作者可查 `archive-pending`。历史 V1.5 GitHub CAS 协议已关闭，不作为新会话入口。

## 必读文档

1. [服务器协作规范](docs/COORDINATION_V2_SERVER_PLAN.md)（调度与执行入口的权威说明）
2. [Pixiv 数据集存储与取回规范](docs/STORAGE_AND_TRANSFER_SPEC_V1.md)（原始数据与传输契约）
3. [粗标、GPT 校订与 Danbooru 词表设计规范](docs/TAGGING_AND_VOCAB_PIPELINE_SPEC_V1.md)（V1.2 标注契约保持不变）
4. [本地粗标与 Danbooru 词表操作](docs/LOCAL_TAGGING_AND_VOCAB.md)

[Resource-First V1.5 协作规范](docs/RESOURCE_FIRST_COORDINATION_V1_2.md) 和 [旧任务登记规范](docs/TASK_REGISTRY_SPEC_V1.md) 仅用于历史追溯。旧文档中的 GitHub 状态机、任务认领、词表部署说明不覆盖当前执行协议。

## 核心输入

- 原始 Pixiv 元数据：metadata/db.sqlite、metadata/pixiv_downloads/、metadata/catalog.sqlite、metadata/package-manifest.jsonl。
- 作者扫描索引：metadata/author-index.jsonl，由 scripts/build_author_index.py 从 Manifest 确定性生成；metadata/author-index-manifest.json 记录源 Manifest SHA-256。
- 双模型粗标：tags/raw/pixiv-dual-20261203/run-manifest.json；不重跑成功粗标。
- 离线 Danbooru：vocab/manifest.json、scripts/vocab/query.py 和固定版本 Release。正式 Worker 查询服务器已验证的词表，不重复下载。
- 视觉数据契约 V1.2；水印只记录影响观感的大水印，小签名不算。
- 普通 ZIP ≤450,000,000 bytes，原始传输分卷 ≤45,000,000 bytes；Coordinator 按 90,000,000 bytes 普通包阈值选择整包或原始分卷 Artifact。
- Actions Artifact 仅短期中转，普通包保留 1 天；不作为长期数据源。

## 当前目录约定

- 服务器 state/coordination.sqlite3：唯一活动协调状态，包括 rounds、authors、tasks、worker_bindings（旧入口）、worker_batch_slots、outputs 等。
- tasks/retrieval-requests/：不可变 Quark request。
- tasks/results/：完整作者的最终归档结果；tasks/registry/retained-submissions.json：保留清单，独立于活动任务状态。
- tasks/registry/current-round.json、旧 tasks/author-claims、tasks/claims、tasks/published、tasks/leased、active-scope-index.json、retrieval-queue.json 等历史 V1.x 状态路径不得用于当前状态写入。

> 凭证不得进入 Git、日志或明文 Artifact。只中转获授权的普通素材。以下授权配置与 CLI 说明是管理员首次部署/故障排查参考，不是 Coordinator 或 Worker 每轮步骤；已部署服务器授权不必重新设置。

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
