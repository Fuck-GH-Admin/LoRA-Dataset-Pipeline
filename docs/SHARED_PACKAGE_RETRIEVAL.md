# 共享 Package 取回操作 — GitHub 原生并行 V1.4

图片长期保存在夸克。GitHub Actions 只负责按 Package 取回、校验并生成短期 Artifact；不建设共享 Package 存储池，不把 Artifact 当长期数据源。

## Coordinator batch 请求

- 每个 Coordinator 从随机作者窗口取得若干完整作者后，汇总并去重这些作者的 package_ids。每个 author claim 初始化时记录 request 路径数组、request commit SHA 数组、Action run ID 数组及资源/预检状态。
- 在 batch plan 同一提交中创建一个不可变文件：tasks/retrieval-requests/<request_id>.json。
- 请求符合 tasks/schemas/coordinator-prefetch-request.schema.json，包含 mode=coordinator_prefetch、request_id、coordinator_session_id、round_id、batch_id、manifest_sha256、author_ids、package_ids、delivery_mode。
- 每个请求独立触发 Quark package export workflow。多个 Coordinator 可以同时提交不同 request；不检查 FIFO、不要求 FIFO 为空、不申请许可、不互相等待。
- 单个 request 最多 256 个 Package（GitHub Matrix 平台限制）；超过时拆成多个独立 request，不按图片数量限制。

## GitHub Actions 执行

- 普通 Package Matrix 和 volume Matrix 均不设置 max-parallel: 1；不添加项目级固定并发槽位。GitHub 根据当前计划、Runner 可用量和自身并发配额调度。
- 每个 Package 独立 Job、独立 Artifact。普通 Artifact retention-days=1。
- 聚合 Artifact 若超过当前连接器 100 MB 物化限制，Coordinator 请求 volume_artifacts 模式；每个 Manifest 原始 volume 不超过 45,000,000 bytes，独立 Artifact 上传。
- 一个 Package 的 Quark 失败不应取消其他 Package Job（fail-fast=false）。成功 Job 保留，不因其他 Job 失败而重新取回。

## Quark 自动重试策略

脚本 scripts/quark_package_export.py 在真正调用 Quark CLI 的 browse/download 层执行有界自动重试：

- 可重试：Quark 1007、53000、HTTP 429、HTTP 5xx、ETIMEDOUT、ECONNRESET、连接中断、DNS 临时错误、网络异常、CLI 超时、下载结果不完整或传输后 SHA/size 校验失败。
- 最多六次尝试；指数退避并加入随机抖动，最大等待 120 秒。若响应中带 Retry-After，优先遵守。
- 永久错误快速失败：授权失效、401/403 权限拒绝、明确文件不存在、FID 无效、参数错误或 Manifest/路径不一致。
- 日志只记录错误类别、Quark code、尝试次数和等待时间，不打印 Token、Cookie、原始授权配置或敏感 FID。
- 自动重试耗尽后，Coordinator 只重跑失败 Job；已成功 Package 不重复下载。若为永久错误，记录 blocked 原因，不无限重试。

## 本地恢复验证

普通 Artifact 使用 scripts/recover_quark_package_artifact.py；分卷 Artifact 使用 scripts/recover_quark_package_volumes.py。必须真实下载到工作区并验证外层 Artifact CRC、Manifest volume SHA/size、分卷完整性、完整归档 SHA-256、ZIP CRC、页路径、图片数量和解码。Action 绿勾本身不是恢复验证。

Worker 只从所属 author claim 读取本任务的 Artifact 引用并下载。Worker 不调用 Quark CLI、不创建 retrieval request、不使用 FIFO。

## Artifact 生命周期

Artifact 仅作短期传输，保留 1 天。没有消费者或下载失败时，资源状态留在对应 author claim，后续 Coordinator 可接续；不把 Artifact 列表作为共享资源池。Artifact 过期后仅重取对应失败/过期 Package。
