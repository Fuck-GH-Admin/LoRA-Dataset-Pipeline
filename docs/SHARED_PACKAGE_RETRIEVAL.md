# 共享 Package 取回操作 — Resource-First V1.3

正式入口：main 的 .github/workflows/quark-temp-export.yml。新 Worker 禁止调用 Quark、触发取回、申请 FIFO 或创建 retrieval request；只有 Coordinator 统一准备。本文件替代此前 Worker FIFO 操作步骤；V1.1 历史协议仅供审计。

## Coordinator 预取

1. 按当前轮次计划去重所有依赖 Package；核对 Manifest SHA、空 FIFO、没有仍在运行的旧取回 Action。复用旧 Artifact 只允许在仍有效且本轮实际恢复校验通过后登记。空 package-cache 表示无已验证登记，不表示远端文件已删除。
2. 在 main 单独新建不可变 tasks/retrieval-requests/<request_id>.json，符合 tasks/schemas/coordinator-prefetch-request.schema.json。字段 mode=coordinator_prefetch、request_id（匹配文件名）、coordinator_session_id、round_id（当前唯一轮次）、manifest_sha256（完整 Manifest 文件 SHA-256）、去重 package_ids、delivery_mode（package_artifact 或 volume_artifacts）。不覆盖旧请求。文件创建提交触发 Action；通过该提交 SHA 查询真实 run，检查 plan、export job 和 Artifact。
3. 取回每次 matrix 最多 256 项，Action 内 max-parallel=1，Coordinator 不并行发多个取回请求。成功包不重复取回；失败新建请求。普通 Artifact 只有预计且实际小于当前连接器单文件物化上限（已知 100 MB）时才使用；留封装余量。超过限制或估算不安全时选择 volume_artifacts。
4. 普通 Artifact 包含 packages/<package_id>/package.json 与 archive 原始 ZIP。下载到实际工作区后运行 scripts/recover_quark_package_artifact.py --artifact <zip> --manifest <manifest.jsonl> --package-id <id> --output <new-dir> --extract。
5. volume_artifacts 模式按 Manifest 原始卷（每卷原始字节 <=45,000,000）上传独立 Artifact。Artifact 外层 ZIP 有少量元数据开销，不能将原始卷 45 MB 约束误作外层精确上限。卷名 quark-volume-<package_id>-<number>-<run_id>。逐卷下载，使用 scripts/recover_quark_package_volumes.py --manifest <manifest.jsonl> --package-id <id> --artifact <v1.zip> --artifact <v2.zip> ... --output <new-dir> --extract。只重试失败卷时使用新 request_id、单一 package_id、volume_numbers 数组。不要重试已验证卷。
6. 确认外层 CRC、元数据、卷 SHA/size/集合、完整归档 SHA/size、内层 CRC、Manifest 页路径/图片数/提取文件哈希，并实际确认图片可解码。不能下载原始字节或不能恢复时标记阻塞，不以 Action 成功代替。普通 Ugoira 归档保存原始字节但不进入普通视觉任务。
7. 使用 tasks/schemas/package-cache.schema.json 的相应 delivery_mode 和当前 blob SHA CAS 记录可用资源。普通记录使用顶层 artifact_run_id、artifact_id、artifact_name、artifact_size_bytes；分卷记录使用 volume_artifacts 数组，每项 number、file、size、sha256、artifact_run_id、artifact_id、artifact_name、artifact_size_bytes、expires_at；顶层记录完整 archive_sha256、manifest_archive_sha256、verified_at、最早 expires_at、status、source_task_id（可为本轮准备 ID）。不能用一个虚构聚合 ID 代表全部卷。卷编号唯一、完整，和 Manifest 精确一致。报告写入本轮 readiness 记录。
8. 所有资源实际有效且校验通过后才按协调规范发布本轮 Worker。Artifact 期限以实际 API expires_at 为准，临近过期应提前检查；失效只重取失效包/卷。不得将 Artifact 当长期存储。

## Worker

仅从当前 plan/readiness 和 package-cache 获取本任务已验证 Artifact，在本工作区重复完整恢复校验，然后逐页真实精标。不得访问未分配范围；资源不可用时报告 Coordinator，不能自行触发取回。详细认领与恢复规则见 RESOURCE_FIRST_COORDINATION_V1_2.md。

## 历史证据及安全边界

PR #1—4 已合并。真实普通 Artifact [Run 47181180475](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/actions/runs/47181180475)；分卷及单卷重试 [Run 47346065732](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/actions/runs/47346065732) 和 [Run 47347478220](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/actions/runs/47347478220)。旧 Artifact 不能冒充新轮已就绪。公网素材无需额外 RSA/AES；仅限获授权可中转的普通素材，凭证不得进入 Git、日志或 Artifact。历史分支不参与运行。
