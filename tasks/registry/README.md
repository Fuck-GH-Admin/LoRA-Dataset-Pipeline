# Shared Task Registry — Resource-First V1.2

共享登记文件通过 GitHub Contents API 和文件 SHA-CAS 协调多个 Coordinator / Worker。

## 文件

- `active-scope-index.json`：Coordinator 独占写入，保存仍占用范围的 reservation。
- `package-cache.json`：已验证 GitHub Package Artifact，按 Package ID 对应 Manifest archive SHA。
- `retrieval-queue.json`：V1.1 Worker FIFO 的历史兼容队列。Resource-First V1.2 的 Worker 不再写入；Coordinator 批量预取前必须确认 active/waiting 为空。
- `../rounds/round02-plan.json`：Round 02 任务与资源 ready 清单。
- `../rounds/round02-resource-readiness.json`：Coordinator 对 Package Artifact 的实际恢复校验记录。

## Resource-First 规则

1. Coordinator 先清理未完成旧任务、处理其 reservation 和历史 FIFO。
2. Coordinator 检查 package-cache，复用有效 Artifact。
3. 缺失 Package 通过一个 `mode=coordinator_prefetch` 请求批量触发 main Quark Action；FIFO 必须为空。
4. Action 完成后，Coordinator 下载每个 Artifact 并运行恢复脚本，校验归档 SHA、CRC、页路径和数量。
5. 所有资源 ready 后才发布 Worker 任务。
6. Worker 只认领 queued / ready_to_resume；不申请 Quark FIFO，不触发 Quark Action。
7. Worker 检查点提交到独立结果目录；暂停时交还 ready_to_resume，reservation 保留。
8. Coordinator 验收后才标记 completed 并释放 reservation。

所有 CAS 冲突都必须重新读取最新文件并重新检查；不得用旧 SHA 覆盖。旧 Round 01 claim / FIFO / request 历史保留，不删除审计记录。
