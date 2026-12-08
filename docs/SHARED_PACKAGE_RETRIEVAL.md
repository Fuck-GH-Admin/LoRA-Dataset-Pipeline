# 共享 Package 取回操作 — V2.1 GitHub Actions 数据面

图片长期保存在夸克。GitHub Actions 负责正式按 Package 取回、校验并生成短期 Artifact。当前状态与任务分配由 [服务器协作规范](COORDINATION_V2_SERVER_PLAN.md) 管理；[服务器小包缓存](SMALL_PACKAGE_SERVER_CACHE.md) 独立预取，固定 Manifest 下完全由缓存覆盖的作者可通过缓存 Coordinator 验证发布。缓存或 Artifact 存在不等于任务发布。

## Coordinator batch 请求

- Coordinator 使用服务器 coordinator_v2_cli.py prepare 原子认领作者窗口、预检并生成去重的 package_ids 与不可变请求计划，保存于 SQLite；dispatch 在 main 写入对应唯一文件 tasks/retrieval-requests/<request_id>.json。请求 commit 与 Action run 精确关联。相同 op 重试复用原请求，不另造重复取回。
- 请求符合 tasks/schemas/coordinator-prefetch-request.schema.json，包含 mode=coordinator_prefetch、request_id、coordinator_session_id、round_id、batch_id、manifest_sha256、author_ids、package_ids、delivery_mode。
- 每个请求独立触发 Quark package export workflow。多个 Coordinator 可以同时提交不同 request；不检查 FIFO、不要求 FIFO 为空、不申请许可、不互相等待。
- 单个 request 最多 256 个 matrix 项，普通模式按包计数、分卷模式按原始卷计数；服务器自动拆分，Coordinator 不按 Worker 会话工作量凑请求。

## GitHub Actions 执行

- 普通 Package Matrix 和 volume Matrix 均不设置 max-parallel: 1；不添加项目级固定并发槽位。GitHub 根据当前计划、Runner 可用量和自身并发配额调度。
- 每个 Package 独立 Job、独立 Artifact。普通 Artifact retention-days=1。
- 服务器以 90,000,000 bytes 原始包大小为普通包/volume_artifacts 分界，保留连接器传输余量；每个 Manifest 原始 volume 不超过 45,000,000 bytes，独立 Artifact 上传。
- 一个 Package 的 Quark 失败不应取消其他 Package Job（fail-fast=false）。成功 Job 保留，不因其他 Job 失败而重新取回。

## Quark 自动重试策略

脚本 scripts/quark_package_export.py 在真正调用 Quark CLI 的 browse/download 层执行有界自动重试：

- 可重试：Quark 1007、53000、HTTP 429、HTTP 5xx、ETIMEDOUT、ECONNRESET、连接中断、DNS 临时错误、网络异常、CLI 超时、下载结果不完整或传输后 SHA/size 校验失败。
- 最多六次尝试；指数退避并加入随机抖动，最大等待 120 秒。若响应中带 Retry-After，优先遵守。
- 永久错误快速失败：授权失效、401/403 权限拒绝、明确文件不存在、FID 无效、参数错误或 Manifest/路径不一致。
- 日志只记录错误类别、Quark code、尝试次数和等待时间，不打印 Token、Cookie、原始授权配置或敏感 FID。
- 自动重试耗尽后，Coordinator 必要时只重跑确切失败的 Job 一次；已成功 Package 不重复下载。若为永久错误，记录 blocked 原因，不无限重试。

## 本地恢复验证

Coordinator 与 Worker 均从服务器 plan 获取固定 Manifest、实际 Artifact 引用和图片身份。在客户端直接下载真实 ZIP，执行部署提交的 scripts/verify_v2_artifact.py；验证外层 Artifact SHA/size/CRC、原始卷 SHA/size 和完整性、完整归档 SHA/CRC、页路径/页集合、图片 SHA/尺寸和解码。Coordinator 提交实际证据后调用 publish，Worker 独立验证并提交 resource-verified 后逐页观察。原恢复脚本保留为底层历史工具。Action 绿勾不等于实际验证。

Worker 不调用 Quark CLI、不创建 retrieval request、不使用 FIFO，也不预先占用下一项任务。相同会话已下载的 Artifact 可复用，但每项仍须按自己的范围和计划验证。

## Artifact 生命周期

Artifact 仅作短期传输，普通包保留 1 天。已验证引用及状态登记在服务器 SQLite。若资源失效，Worker 保存真实检查点、按提示词释放当前项并报告证据；已知坏资源不进入新领取候选。资源恢复由 Coordinator/管理员处理，沿用现有请求和任务身份，不让 Worker 自行重取夸克。当前通用 CLI 尚未提供完整的过期资源刷新/缓存替换流程，不宣称可自动重发。
