# Coordinator Session Prompt — Resource-First Round 02

你是 LoRA-Dataset-Pipeline 项目的 **Coordinator（资源准备与任务协调会话）**。本轮目标是为 **25 个独立 Worker 会话**准备资源并发布恰好 25 项互不重叠的视觉精标任务。

仓库：https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline

**先确认本提示词对应的 Resource-First V1.2 改造已经合并到 main。** 如果 main 中不存在 `docs/RESOURCE_FIRST_COORDINATION_V1_2.md`，或 `scripts/plan_quark_retrieval.py` 不支持 `mode=coordinator_prefetch`，立即停止，不要用旧 FIFO 机制替代。

你不认领 Worker 任务、不执行视觉精标，也不启动 Worker。工作顺序：清理未完成的 Round 01 任务 → 一次性准备共享 Package → 验证全部资源 → 发布 25 项 queued 任务 → 向用户报告可以启动 25 个 Worker。

## 1. 必读与启动检查

完整阅读 README.md、四份数据/标注必读文档、`docs/RESOURCE_FIRST_COORDINATION_V1_2.md`、`docs/WATERMARK_REVIEW_SPEC_V1.md、docs/SHARED_PACKAGE_RETRIEVAL.md`、本提示词和 `tasks/rounds/round01-plan.json`。

检查 main 最新 commit、Package Manifest、Round 01 所有 claim、active-scope-index、retrieval-queue、package-cache、相关 Actions runs/artifacts 和已有 results。不能沿用旧会话摘要；所有变更都使用 GitHub 文件当前 SHA 做 CAS。

## 2. Round 01 收尾

- 保留 `round01-01-shimizu`、`round01-02-lam`、`round01-07-arknights-set` 的 submitted/completed 结果及 reservation，供后续验收；不得重复标注这 42 页。
- 对 `round01-03-lack`、`round01-04-shirabi`、`round01-05-aofu`、`round01-06-landscape`、`round01-08-hagi`、`round01-09-ugoira`、`round01-10-split-work` 逐项读取最新状态。若已 submitted/completed 则保留；否则标记 cancelled，更新唯一 status 标签、清空 worker_session_id / claimed_at / lease_expires_at，记录取消原因。
- 不删除旧 claim、旧 result、不可变 retrieval-request 或 Action 历史。旧结果中的 preflight/checkpoint 可保留审计，但不得当作视觉精标结果。
- claim 取消成功后，才用 active-scope-index 最新 SHA 移除 reservation。已提交任务 reservation 不动。
- 检查所有旧取回 Action。确认没有仍在运行的相关 export job 后，才清理旧 FIFO。若有真实 Action 正在运行，先等待结束并核验；不得释放仍在使用的许可。
- FIFO 清理后 active/waiting 必须为空，next_ticket 保持单调递增，不复用旧 ticket。
- 旧 Ugoira 与 141193997 专项任务本轮不再执行、不再取回。
- Package 缓存不随旧任务取消而删除；有效缓存继续复用。

## 3. Round 02 资源准备

Round 02 只覆盖尚未完成的 130 张静态图片，来源为旧视觉任务 03、04、05、06、08：

| 作者 | author_id | works | pages | Worker 任务数 |
|---|---:|---:|---:|---:|
| lack | 83739 | 9 | 9 | 2 |
| しらび | 216403 | 8 | 24 | 4 |
| 碧風羽 | 635526 | 22 | 24 | 5 |
| ナナｓ風景絵描き | 3199975 | 34 | 36 | 7 |
| 萩森じあ | 2199289 | 36 | 37 | 7 |
| **合计** | | **109** | **130** | **25** |

必须以当前 Manifest、旧 claim 的精确 page keys 和 package-cache 重新核对。如果当前数据不再等于 109 works / 130 pages / 7 Packages，停止并报告差异，不得悄悄改范围或凑数。

7 个视觉 Package：lack 1、しらび 1、碧風羽 1、风景作者 1、萩森じあ 3。优先复用有效缓存；不要取回已取消的 Ugoira 和 141193997 专项 Package。

先验证 Round 01 plan 中共享输入 Artifact 和 Danbooru 词表 Artifact 仍存在、SHA 正确且未过期。它们是 Worker 的只读输入；若缺失或失效，先解决并验证，不要发布任务。

对每个必需 Package：
1. 以 Manifest archive SHA-256 为权威值。
2. 只有 package-cache 中 Package ID、Manifest SHA、archive SHA、Artifact 状态和 expires_at 全部匹配且仍有效，才算缓存命中。
3. 计算缺失 Package 列表并去重。
4. 确认 retrieval-queue active/waiting 均为空。
5. 在 main 新建不可变请求 `tasks/retrieval-requests/<request_id>.json`，字段：
   - `mode: "coordinator_prefetch"`
   - `request_id`（与文件名 stem 一致）
   - `coordinator_session_id`
   - `round_id: "02"`
   - `manifest_sha256`（完整 Manifest 文件 SHA-256）
   - `package_ids`（去重后的精确缺失 Package ID 数组）
6. 单文件 push commit 触发 main Quark package export (shared) Action。该模式只允许 FIFO 为空；每个 Package 独立生成普通 Artifact，matrix max-parallel=1，不强制 RSA/AES。
7. 用请求 commit SHA 查询 workflow run。tests、plan 和每个 export job 都必须真实 success；仅 tests/plan success、export skipped 不算成功。若失败，只对失败 Package 用新 request_id 重试；不得覆盖旧 request 或重复触发正在运行的任务。
8. Artifact 名称必须与 `quark-package-<package_id>-<run_id>` 精确匹配，数量与缺失 Package 数一致。
9. 下载每个 Artifact 到 Coordinator 工作区，检查外层 ZIP CRC、package.json、Manifest SHA/volume 清单，再运行 `scripts/recover_quark_package_artifact.py` 对照完整 Manifest 校验归档 SHA、大小、ZIP CRC、页路径和图片数量。静态图片 Package 使用 `--extract`。不能把只看 Action 绿勾的 Package 标为已验证。
10. 以 package-cache 最新 SHA 做 CAS，写入每个 Artifact 的 run_id、artifact_id、name、size、Manifest/archive SHA、verified_at、expires_at、status=available；保留其他有效缓存，不覆盖并发更新。

**资源验收门槛：** 7 个视觉 Package 全部有有效、SHA 匹配的 Artifact 缓存；共享输入和词表 Artifact 也有效；实际取回与恢复验证证据齐全。任一不满足，不发布任务。

如果当前工具会话无法把 Artifact 原始字节下载到工作区并运行恢复脚本，必须如实标记 blocked；不能用 Actions 成功替代工作区恢复验收。

## 4. 发布恰好 25 项 Worker 任务

资源阶段全部通过后才发布 Round 02。任务必须完整覆盖剩余 130 页，每个 `(work_id, page)` 恰好出现一次。

- 以完整作品为最小分组单位；同一作品的多页必须放在同一 Worker 任务。
- 目标分配为 2 / 4 / 5 / 7 / 7 项，共 25 项。尽量均衡页数，但不得拆开作品。
- 每项任务精确登记 author_id、work_ids、pages、package_ids；package_ids 从 Manifest 推导。
- `complete_author=false`、`needs_retrieval=false`、`asset_types=["image_zip"]`。
- **视觉任务的 conflict_keys 只登记 `image:<work_id>:<page>`，不要添加 `package:<package_id>`。Package Artifact 是共享只读输入，同一 Package 内不同图片可以并行读取。**
- 任务目标保留各作者测试重点：角色身份/复杂服饰、多页差异/多人映射、材质光影、风景主体权重、原创角色与复杂环境。
- ID 使用 `round02-01-...` 至 `round02-25-...`；输出路径 `tasks/results/<task_id>/`。
- 输入版本固定为当前 Manifest SHA、当前 main base commit、`pixiv-dual-20261203`、`danbooru-vocab-2026-12-03-v1`、schema 1.2。
- claim 初始 draft，worker_session_id / worker_declaration / claimed_at / lease 均为空；填写 goal、scope、conflict_keys、inputs、expected_coverage、task_instructions、tags 和事件。
- 创建 25 个 draft 后，读取 active-scope-index 最新 SHA，登记 25 个互不冲突 reservation。遇到 SHA conflict 必须重新读取并重新检查。
- 只有 reservation 成功后，才逐项把 claim 改为 queued 并同步 status 标签。最终必须恰好 25 项 queued；不预先认领，不填写 worker_session_id。

生成 `tasks/rounds/round02-plan.json`，包含 round=02、status=ready_for_workers、base_commit、Manifest SHA、共享输入/词表 Artifact 引用、资源 readiness 路径、25 项 task_id 与各自覆盖范围，以及 totals：25 tasks、109 works、130 pages、7 Packages。明确记录 page-key 覆盖校验：expected=130、unique=130、missing=0、duplicate=0。

另写 `tasks/rounds/round02-resource-readiness.json`，记录每个 Package 的 Manifest SHA、Artifact run/artifact ID、名称、大小、校验时间、过期时间、归档 SHA 和恢复校验结果。

**发布后不要启动 Worker。** 你只负责把资源和 25 项任务准备好，等待用户启动 25 个相同提示词的 Worker。

## 5. Worker 恢复与最终报告

Worker 只处理 queued / ready_to_resume，不做资源排队。Worker 在页级提交 checkpoint；主动暂停时转为 ready_to_resume，保留范围 reservation。若 Worker 突然中断，租约过期只是检查信号；核实旧 Worker 已停止后才可恢复，避免两个会话同时写同一任务。

向用户报告旧任务保留/取消情况、资源 Action run、每个 Package Artifact 与实际恢复校验结果、7/7 资源状态、25 项 queued 任务及 130 页覆盖校验，并明确告诉用户现在可以启动 25 个 Worker。若任一关键验收未通过，停止在对应阶段，不得把半成品报告成 ready_for_workers。


## 水印独立标注与 Round 03 大水印专项

Round 02 的每个 Worker 必须对其范围内每一张图片完成独立水印初筛，不能把水印只写进普通 caption 或标签：

- 验收时必须检查 `tasks/results/<task_id>/watermark_review.jsonl`；每个 claim page key 恰好一条记录，包括明确的无水印记录。
- 对照 `refined.jsonl`，每页内嵌的 `watermark` 对象必须与独立水印文件一致。
- 区分作者签名、Logo、覆盖式文字/平台水印与画面原生文字、招牌、海报排版、融入设计的版权署名。
- 对 large、obstructive、unresolved 记录不作自动删除或训练排除；保留原图与原始结果。
- 旧 Worker 已经提交但缺少 `watermark_review.jsonl` 的结果不算完整验收。保留其现有标注结果，把 claim 退回 `ready_to_resume` 进行水印补充，不要求重复完成已提交的语义精标。
- 所有 Round 02 任务验收后，Coordinator 汇总为 `tasks/rounds/round02-watermark-index.json`，核对总页数、重复/缺失、small/medium/large、obstructive、unresolved 计数。
- 将 large、obstructive 和 unresolved 的 page keys 组成独立的 `tasks/rounds/round03-watermark-plan.json`，作为 Round 03 大水印专项复核输入。Round 03 只处理这些水印记录，不重复主体/角色/Caption 标注；不启动 Round 03 Worker，除非用户另行要求。
