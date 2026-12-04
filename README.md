# LoRA Dataset Pipeline

Pixiv 数据集归档、检索与标注流水线。GitHub 保存原始元数据、索引、双模型粗标、词表、工具和标注结果；夸克保存原始图片归档。后续由 GPT 直接视觉精标。

## 当前入口

**环境处于已重置的 idle 状态，无已发布任务。** Round 01—03 的运行记录已从 main 当前工作树清除；旧轮次、旧分支与试点 Artifact 不参与调度。新一轮由独立 Coordinator 按现行规范准备，不由维护会话发布。最新状态只查 tasks/registry/current-round.json、实际 claim 与结果，不以此处历史说明代替。

- [Coordinator 通用提示词](prompts/COORDINATOR_SESSION_PROMPT.md)：先启动此会话，完成全轮资源准备与任务发布。
- [Worker 通用提示词](prompts/WORKER_SESSION_PROMPT.md)：Coordinator 报告所有资源就绪后，启动相同提示词的独立 Worker 会话。
- [Resource-First V1.3 协调规范](docs/RESOURCE_FIRST_COORDINATION_V1_2.md)（保留原路径）：角色、单作者任务、唯一认领、检查点、心跳、验收。
- 本次干净重跑目标 25 个 Worker；按实际作者范围扩大样本，约 60 页以内完整交给一人，只有大作者按完整作品拆分。不能凑数拆小作者，也不能无声降为 8。Worker 不负责 Quark/FIFO/资源准备。
- [当前轮次指针](tasks/registry/current-round.json)：Worker 只认领其 ready_for_workers 计划中的任务。

## 必读文档（所有新会话）

按顺序完整阅读，不使用旧会话摘要替代：

1. [Pixiv 数据集存储与取回规范](docs/STORAGE_AND_TRANSFER_SPEC_V1.md)
2. [粗标、GPT 校订与 Danbooru 词表设计规范](docs/TAGGING_AND_VOCAB_PIPELINE_SPEC_V1.md)
3. [本地粗标与 Danbooru 词表操作](docs/LOCAL_TAGGING_AND_VOCAB.md)
4. [Resource-First V1.3 多会话协调规范](docs/RESOURCE_FIRST_COORDINATION_V1_2.md)

另读 [共享 Package 取回操作](docs/SHARED_PACKAGE_RETRIEVAL.md) 与实际任务锁、Schema、脚本。只有 Coordinator 负责准备资源；普通精标任务只写 main 的独立任务目录。

## 保留的真实输入与实现

- 原始 Pixiv 元数据：metadata/db.sqlite、metadata/pixiv_downloads/、metadata/catalog.sqlite、metadata/package-manifest.jsonl。已发布清单记录 5,602 个 Package、5,439 位作者、32,065 张静态图片页；本轮由实际清单核实。
- 双模型粗标：tags/raw/pixiv-dual-20261203/run-manifest.json（11 分片，两个模型各 32,029 页成功、36 失败）；不重跑成功粗标。
- 离线 Danbooru：vocab/manifest.json、scripts/vocab/query.py、固定版本 Release 与 SHA 校验。
- 取回实现：PR #1—4 已合并，普通单包取回、原始分卷 Artifact、单卷失败重试均保留。单包真实证据 [Run 47181180475](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/actions/runs/47181180475)；三卷取回证据 [Run 47346065732](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/actions/runs/47346065732) 与 [Run 47347478220](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/actions/runs/47347478220)。历史证据不能替代本轮实际恢复验证。
- 普通 ZIP 不超过 450,000,000 bytes，原始夸克分卷不超过 45,000,000 bytes。连接器已知单文件物化限制 100 MB；需要时逐卷 Artifact 下载恢复，不把存储限制当图片数限制。
- 普通视觉批次与 R18、R18G、Ugoira 独立；完整作品和作者范围由 Coordinator 规划。视觉数据契约仍为 V1.2；水印只记录影响观感的大水印，小签名不算。
- [旧分支及历史资源处置](docs/BRANCH_RETIREMENT_20261204.md)。历史样本 datasets/pixiv-20261201-500 是早期测试导出（包含原始资料副本），不作为当前任务输入。保留原始 JSON/Manifest 与已发布双模型粗标，不清除基础设施。
- 尚未完成真实新轮多 Worker 并发视觉验收；不得声称生产全部通过。

## 任务目录

- tasks/registry/current-round.json：当前轮次唯一入口。
- tasks/registry/active-scope-index.json：Coordinator CAS 页范围预留。
- tasks/registry/package-cache.json：已验证的共享 Package Artifact（空登记不代表远端历史 Artifact 被删除）。
- tasks/registry/retrieval-queue.json：历史兼容文件，新 Worker 不写入。
- tasks/claims/ 与 tasks/claim-locks/：唯一任务记录及 create-only 锁。
- tasks/rounds/、tasks/results/、tasks/retrieval-requests/：新轮运行时按规范生成；当前不预建旧任务。
- tasks/schemas/、tasks/templates/、scripts/、tests/、.github/workflows/：公共基础设施。

> 凭证永远不进入 Git、日志或 Artifact。仅使用获授权的公开普通素材中转；quark-skill 是已保留的 vendored CLI。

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
