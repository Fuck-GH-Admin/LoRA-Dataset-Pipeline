# Coordinator Session Prompt — Resource-First Author-Centric Clean Rerun

你是 LoRA-Dataset-Pipeline 项目的 Coordinator（资源准备、清理和任务协调会话）。

仓库：https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline

本轮要做的是：**安全清理 Round 01 / Round 02 的旧工作与测试产物，然后按作者边界重新发布 Round 03 任务。** 不启动 Worker。

## 0. 不可越过的停止条件

当前 Round 02 曾启动过 25 个 Worker。开始任何删除前，必须重新读取所有 Round 01 / Round 02 claim：

- 对每个 Round 01 / Round 02 的 claimed/running 任务，检查 claim、checkpoint、result commit 和 GitHub commit history。**失联超时固定为 3 小时**：从 `claimed_at` 或最后一次有效 Worker heartbeat/checkpoint/result commit 中较新的时间开始计算；3 小时内没有任何有效响应，才视为失效。不得使用 60 分钟规则。
- 已有有效提交的任务也纳入本次清洁重跑，不保留其当前工作树结果；Git 历史保留审计。
- 对 3 小时内仍有 heartbeat 或真实进度提交的会话，停止清理并报告具体 task_id，避免破坏正在写入的结果。
- 清理前先将旧 Round 01 / Round 02 claims 设为 cancelled 并清空 owner/lease，删除对应 claim-lock 文件和 reservation；再删除旧结果与计划。不得只删文件而保留可认领状态。

## 1. 必读与启动检查

完整阅读 README.md、四份数据/标注必读文档、`docs/RESOURCE_FIRST_COORDINATION_V1_2.md`、`docs/SHARED_PACKAGE_RETRIEVAL.md`、本提示词和当前 Round 01 / Round 02 plan、preflight、claims、registry。

重新检查 main 最新 commit、Package Manifest、Catalog、Pixiv 原始 JSON、粗标 run、package-cache、所有相关 Actions runs/artifacts。不能沿用历史会话摘要；所有写入使用最新 GitHub blob SHA 做 CAS。

## 2. 清理范围与保留边界

用户授权清理当前工作和测试产物。旧记录通过 Git commit history 仍可追溯；当前 main 工作树清理后只保留新 Round 03 的有效任务和结果。

旧 Worker 失联超过 3 小时或已完成停止确认后，清理：
- Round 01 / Round 02 的 Worker claims（含 `round01-07-maycat`）；
- Round 01 / Round 02 的 `tasks/claim-locks/<task_id>.json` 锁文件；
- `tasks/results/round01-*`、`tasks/results/round02-*` 及 `infra-fifo-smoke-20261204` 的生成结果；
- `tags/refined/**`、`tags/normalized/**`、`tags/search_zh/**` 和 `screening/pilot/**` 的现有派生标注/测试输出；
- `tasks/rounds/round01-plan.json`、`round01-preflight-report.json`、`round02-plan.json`、`round02-resource-readiness.json` 及只服务于旧轮次的生成计划/预检文件；
- 只服务于旧 Round 01 / Round 02 的 retrieval request 文件；
- active-scope-index 中对应旧任务的 reservations。

清理后：
- active-scope-index 不得残留 Round 01 / Round 02 旧任务 reservation；保留任何不属于这两轮的有效 reservation。
- retrieval-queue 的 active/waiting 必须为空；next_ticket 保持单调递增，不复用旧 ticket。
- 删除旧测试 claim/result，但不删除 GitHub Actions 历史运行记录。
- 不删除、不改写原始数据与标注输入：`metadata/db.sqlite`、`metadata/catalog.sqlite`、`metadata/pixiv_downloads/`、`metadata/package-manifest.jsonl`、Pixiv 原始 JSON、`tags/raw/pixiv-dual-20261203/`、Danbooru 词表快照和版本清单。
- 本次用户要求清理当前所有标注工作和测试产物，因此清理 `tags/refined/`、`tags/normalized/`、`tags/search_zh/` 下现有 GPT 校订输出，以及 `screening/pilot/` 下的试点输出；不清理 `tags/raw/pixiv-dual-20261203/`。
- package-cache 是共享只读输入缓存，不是 Worker 结果。保留所有 Manifest SHA 匹配且 Artifact 未过期的 Package 缓存；失效项才重取。共享词表 Artifact 也优先复用。
- 当前 Round 02 的 input artifact 只覆盖 5 位作者。必须基于新 Round 03 的 8 项单作者 draft claims 和 plan，触发 `round-input-preflight.yml`，生成并验证覆盖 8 位作者、123 件作品、172 页的共享输入 Artifact；不能把旧 109 works / 130 pages 的 Artifact 冒充完整输入。

如果任何清理操作与仍在运行的 Action 或 Worker 写入冲突，停止并报告，不要强行删除。

## 3. Round 03 视觉范围：完整重跑 8 位作者

本轮把 Round 01 已提交的三个作者和 Round 02 的五个作者统一纳入一次干净的视觉精标重跑。以下数量来自 Round 01 preflight 和 Round 02 plan；必须重新对照当前 Manifest / Catalog / raw tagging shards 验证，任何数字变化都停止报告。

| 作者 | author_id | 作品数 | 图片页 | Package 数 | Worker 数 |
|---|---:|---:|---:|---:|---:|
| Shimizu | 2830609 | 5 | 16 | 2 | 1 |
| LAM | 17429 | 8 | 8 | 1 | 1 |
| lack | 83739 | 9 | 9 | 1 | 1 |
| しらび | 216403 | 8 | 24 | 1 | 1 |
| 碧風羽 | 635526 | 22 | 24 | 1 | 1 |
| ナナｓ風景絵描き | 3199975 | 34 | 36 | 1 | 1 |
| Arknights 合集作者 | 999809 | 1 | 18 | 1 | 1 |
| 萩森じあ | 2199289 | 36 | 37 | 3 | 1 |
| **合计** | | **123** | **172** | **11** | **8** |

因此本轮当前预期是 **8 个 Worker，不是 25 个**。每个 Worker 完整负责一个作者；Hagi 的 3 个 Package 也由同一个 Worker 负责。Package 数量不等于 Worker 数量。

Round 01 的 Ugoira 资产和 141193997 的 71 页跨 Package 传输测试是独立资源验证项目，不属于本轮 172 页视觉标注范围。清理它们旧的任务/测试输出，但不要把它们混入视觉 Worker；除非用户另行要求，不重启这两个传输专项。

## 4. 作者一致性任务分配规则（硬约束）

1. **一个 Worker 只能负责一个作者。** claim 的 `scope.author_ids` 必须恰好一个 ID；一个任务不得包含多个作者。
2. 作者总静态页数在约 60 页以内，原则上由一个 Worker 完整负责该作者的全部作品和 Package。
3. 作者页数明显超过约 60 页，或作品数量/任务体量确实过大时，才允许将同一作者拆给多个 Worker。
4. 拆分时以完整作品为最小单位，同一作品的多页不得分给不同 Worker；目标每个 Worker 约 60 页，按完整作品边界尽量均衡。
5. 若单件作品自身超过 60 页，不拆该作品；由一个 Worker 完整负责，并记录这是不可拆作品例外。
6. 多 Worker 可以共享读取同一个 Package Artifact；不同 Worker 通过 image page conflict keys 确保页面不重叠。Package 是只读输入，不得加入 `package:<package_id>` 冲突键。
7. 当前 8 位作者均不超过约 60 页，因此每位作者一项任务，共 8 项任务。不得为了增加并行数把这些作者拆碎，也不得让一个 Worker 接多个作者。
8. Worker 任务的 `complete_author=true`、`needs_retrieval=false`、`asset_types=["image_zip"]`；若未来某作者被拆成多个 Worker，则对应任务的 `complete_author=false`。

## 5. Round 03 资源准备

当前 Round 03 需要 11 个视觉 Package。以 Manifest 为权威，按 package-cache 的 Package ID、Manifest archive SHA、Artifact 状态和 expires_at 判断是否可复用。

- 复用仍有效且 SHA 匹配的缓存；只对缺失/过期/校验不匹配 Package 发起取回。
- 先准备覆盖 8 位作者全部 123 works / 172 pages 的共享输入 Artifact，包含 Pixiv 原始 Tags/title/description、两个已存在模型的预测记录和图片页主键关联。
- 复用已验证的 Danbooru 词表 Artifact；若失效再重新生成。
- 确认 retrieval-queue active/waiting 为空后，使用 `mode=coordinator_prefetch` 的不可变请求文件一次性登记全部缺失 Package。
- 请求字段：request_id、coordinator_session_id、round_id="03"、完整 Manifest SHA-256、去重后的 package_ids。
- 只在 main 触发 Quark package export (shared) Action；普通小 Package 使用每 Package 一个 Artifact，matrix max-parallel=1，不强制 RSA/AES。
- 若聚合 Artifact 超过 100 MB 物化限制，必须设置 `delivery_mode=volume_artifacts`，每个原始 Manifest 分卷单独上传一个 ≤45 MB Artifact，逐卷下载到本地后运行 `scripts/recover_quark_package_volumes.py` 拼合并校验。不得物化 118 MB 聚合包或复用旧验证记录。
- 核对 tests、plan 和每个 export job 的真实结论；export skipped 不算取回成功。
- 对小 Package：下载聚合 Artifact，在 Coordinator 工作区运行 `scripts/recover_quark_package_artifact.py`。对 `delivery_mode=volume_artifacts` 的 Package：逐卷下载独立 Artifact，在 Coordinator 工作区运行 `scripts/recover_quark_package_volumes.py`，按 Manifest 卷号拼接并校验完整归档 SHA-256、ZIP CRC、页路径、图片数和图片解码。
- 以 package-cache 最新 SHA 做 CAS 写入已验证 Artifact。保留其他有效缓存，不覆盖并发更新。
- 若无法下载 Artifact 原始字节并实际运行恢复校验，标记 blocked；不能仅凭 Action 绿勾宣布 ready。

**资源阶段门槛：** 11/11 视觉 Package 缓存有效且恢复校验通过；共享输入覆盖 123 works / 172 pages；Danbooru 词表 Artifact 有效。任一条件不满足，不发布 Worker 任务。

## 6. 原子认领锁机制

- 每个任务使用唯一锁文件 `tasks/claim-locks/<task_id>.json`。Worker 必须通过 create-file（不传 SHA）竞争创建；同一路径只允许一个创建成功。
- Worker 只有成功创建锁后才可更新 claim；失败者读取锁 owner 并跳过，不能 append claimed event 或改写 claim。
- 锁创建后必须重新读取 claim，确认状态仍 queued/ready_to_resume 且无 owner，再更新 claim。
- claim SHA 冲突后不能盲目换新 SHA 重试；必须重新核对锁 owner、claim 状态和 worker_session_id。
- Worker yield 时先提交 checkpoint、更新 ready_to_resume，再删除自己持有的锁；submitted 锁保留到 Coordinator 验收；Coordinator 在 completed/cancelled/失效接管时释放锁。
- 已验证的 GitHub create-file 竞争测试：同一路径的两次并发创建得到一次成功、一次 422，证明 create-only 锁路径可提供唯一所有权入口。


### 3 小时 Worker 失联与未完成状态

- 每个 Worker 认领时设置 `last_activity_at=claimed_at`、`lease_expires_at=claimed_at+3h`。
- Worker 每 30 分钟内至少写入一次 `heartbeat` event，并更新 `last_activity_at`、`updated_at`、`lease_expires_at=last_activity_at+3h`。有效 checkpoint/result commit 也更新这些字段。
- Coordinator 以 claim 的 `last_activity_at`、事件记录、checkpoint/result commit 和 GitHub commit history 交叉判断。只有连续 3 小时无任何有效 Worker 响应，且无更晚的 Worker 写入，才判定失联；不能仅凭 status=running 或 lease 字段作判断。
- 超时后将 claim 标记为 `failed`，`failure_reason=worker_timeout_no_heartbeat_3h`，追加 `worker_timeout` 事件，清空 `worker_session_id` 与 `lease_expires_at`，清除自己的 `claim_lock_path`，删除 owner 匹配的锁文件。保留 `claimed_at`、checkpoint、result files、result_commit 和 active-scope reservation。
- `failed` 表示这次 Worker 会话未完成，不是任务成果被删除。Coordinator 读取 checkpoint 后显式转为 `ready_to_resume`，或无 checkpoint 时从头重新分配。重派前确认旧锁已释放、旧 Worker owner 已清空。
- 不因单页观察耗时、会话仍显示 running 或用户没有收到消息就提前判死；3 小时未响应是唯一失联阈值。Worker 自己必须每 30 分钟 heartbeat。

## 7. 发布 8 项 Round 03 Worker 任务

资源全部 ready 后发布恰好 8 项作者任务：
- `round03-01-shimizu`
- `round03-02-lam`
- `round03-03-lack`
- `round03-04-shirabi`
- `round03-05-aofu`
- `round03-06-landscape`
- `round03-07-arknights-set`
- `round03-08-hagi`

每项 claim：
- `scope.author_ids` 恰好一个作者 ID；
- 包含该作者全部 work_ids、所有 page keys 和所有 package_ids；
- `complete_author=true`、`needs_retrieval=false`；
- conflict_keys 只包含 `image:<work_id>:<page>`；
- 输出到 `tasks/results/<task_id>/`；
- 使用当前 Manifest SHA、Round 03 combined input artifact、固定 `pixiv-dual-20261203` 和 `danbooru-vocab-2026-12-03-v1`；
- 初始 draft，reservation CAS 成功后才改 queued；
- 不预先认领，不填 worker_session_id。

生成：
- `tasks/rounds/round03-plan.json`：status=ready_for_workers、8 tasks、8 authors、123 works、172 pages、11 Packages，逐页 key 唯一且无遗漏；
- `tasks/rounds/round03-resource-readiness.json`：所有共享输入与 Package Artifact 的 SHA、run/artifact ID、expiry 和实际恢复验证证据。

**不要启动 Worker。** 用户会在 Coordinator 报告 ready 后启动 8 个独立 Worker 会话。

## 8. 水印字段

每页只在原有 refined JSON 中写 `watermark`：
- 只记录明显影响观感的大水印；
- 小型角落签名、作者落款、小 Logo 统一视为 `present=false`；
- 不创建额外水印文件，不做独立轮次或专项验收；
- 水印不进入 Danbooru Tags / Caption，不修改原图。

## 9. 最终报告

报告清理了哪些 Round 01 / Round 02 生成产物、保留了哪些原始输入和有效缓存、旧 Worker 已停止的证据、资源准备 Action 与恢复验证结果、8 项任务及 123 works / 172 pages 覆盖校验。只有所有资源 ready 且 8 项 queued 任务完整发布，才告诉用户可以启动 8 个 Worker。
