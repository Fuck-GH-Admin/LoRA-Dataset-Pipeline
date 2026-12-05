# Resource-First 多会话协作规范 V1.4

本规范采用 GitHub 原生能力，不增加外部服务器、数据库、Redis、中心调度器、固定并发槽位或全局 FIFO。任意数量的 Coordinator 与 Worker 可以使用同一提示词并行工作。

## 1. 最小共享状态

- metadata/author-index.jsonl：由 Package Manifest 生成的静态作者扫描索引；按 author_id 排序，包含静态作品、页码和 Package 依赖。
- metadata/author-index-manifest.json：作者索引对应的源 Manifest SHA-256 和统计信息。
- tasks/registry/current-round.json：唯一轮次身份与固定输入版本。第一个 Coordinator 用 SHA-CAS 将 idle 初始化为 active；其他 Coordinator 读取并加入同一轮次。它不是任务调度器。
- tasks/author-claims/<round_id>-<author_id>.json：作者级认领与租约。每个作者同一轮只有一个有效 Coordinator owner。
- tasks/claims/<task_id>.json：统一 Worker 任务记录。Worker 直接对任务文件做 SHA-CAS 认领。
- tasks/rounds/：每个 Coordinator 随机窗口产生的独立 batch plan 和 preflight request。
- tasks/retrieval-requests/：每个 Coordinator batch 一个不可变 Quark 请求。不同请求可同时触发不同 GitHub Actions。
- tasks/results/：Worker 独立结果目录。

active-scope-index.json、package-cache.json 和 claim-locks/ 是旧协议遗留文件；V1.4 不读写它们。它们不是当前工作的互斥中心。

## 2. 作者索引

scripts/build_author_index.py 从 metadata/package-manifest.jsonl 生成 author-index.jsonl。每个作者一行，聚合所有静态 Package、完整作品 ID、每件作品的页码及关联 Package；Ugoira 单独记录，不混入普通静态任务。

索引只在 Package Manifest 更新时重建。Coordinator 每轮只读取索引及 sidecar，不重复扫描 Catalog、全量 JSON 或所有粗标分片。作者索引是派生索引，Manifest 是权威源。

## 3. Coordinator 随机认领

- 所有 Coordinator 使用同一个 active round，但不互相通信、不互相等待、不维护共享游标。
- 每个 Coordinator 随机选择作者索引位置 n，随机选择局部窗口 x（建议 16—32），从 n 顺序扫描 x 位作者；可回绕。每个会话只在本地内存记录已扫描索引位置，随机新起点只选未访问位置，避免重复扫描；不需要共享游标。
- 对每个作者生成唯一 author claim 路径。首次认领通过 Git Data tree/commit 和 update_ref(expected_sha) 原子写入。两个 Coordinator 同时竞争同一作者时，只有一个分支更新成功；失败方读取新 main，若目标 claim 已存在则跳过，若只是其他路径使 main 前进则基于新 tree 重试。
- 一个局部窗口中成功认领的作者组成一个 batch。一个 batch 创建一个 preflight request 和一个或多个 Quark retrieval request；普通情况下两个工作流由同一 commit 触发并行运行。超过 256 个 Package 时，Quark requests 分批提交，每个请求独立触发 Action。
- 不设置全局 Coordinator 数量、Worker 数量、Action 槽位或 Package 队列。不同作者/批次互不依赖。

## 4. 作者与任务粒度

- 每个 Worker task 只包含一个作者。
- 作者静态图片页约 60 张以内或接近该规模，完整交给一个 Worker。
- 明显超过约 60 页时，按完整作品分给同一作者的多个 Worker；单件作品不拆分。任务结构和验收标准完全相同。
- R18/R18G 与 Ugoira 不混入普通静态批次。Preflight 对当前 batch 作确定性筛选；不合格作者不发布普通 Worker 任务。
- Worker task 的 task_id 只用于唯一标识，不编码 Coordinator 优先级。所有 Worker 任务对 Worker 等价。

## 5. 原子认领和恢复

- 作者首次认领与批量任务发布使用 GitHub Git Tree + Commit + update_ref(expected_sha)；不得 force push。
- author claim 有 owner_session_id、lease_expires_at 和 lease_epoch。租约过期后可通过 blob SHA-CAS 接管并递增 epoch。每次发布前核对 epoch；旧 owner 恢复后不能写入新 owner 的任务。author claim 同时持久化 resource_request_paths、resource_request_commit_shas、resource_run_ids、preflight_commit_sha、preflight_run_id、resource_status 和 preflight_status；Coordinator 恢复时只检查这些登记的 run，不扫描全仓库 Actions 历史。
- Worker 直接对 tasks/claims/<task_id>.json 执行 SHA-CAS，将 queued 改为 claimed。无需额外锁文件。409/422 后重读目标文件；如果状态已变化就跳过，如果仍可认领则用最新 SHA 重试。
- Worker task 必须携带 author_claim_path 和 author_claim_epoch；只有当前 author claim 为 published 且 epoch 一致时才可认领。
- Coordinator 资源准备完成后发布单个作者的任务，不等待其他作者或整个批次完成。每个 Worker 只认领一个任务。

## 6. Package 取回与 GitHub Actions

- Coordinator 将本 batch 所有 author task 所需 Package ID 去重，写入一个不可变 coordinator_prefetch request。每个 request 独立触发 Quark package export 工作流；不检查、不申请、不等待 FIFO。
- Quark workflow 的普通 Package Matrix 与分卷 Matrix 均不设置 max-parallel: 1。由 GitHub Runner 自然调度；GitHub 计划自身并发限制是平台约束，不由项目额外设置槽位。
- 每个 Package 独立 Artifact；原始图片仍长期保存在夸克，Artifact 是短期交付物，保留 1 天。Worker 下载后直接使用，不建立共享 Package 存储池或长期缓存。
- 聚合 Artifact 超过已知 100 MB 物化限制时，使用 Manifest 原始分卷 Artifact；每个原始卷不超过 45,000,000 bytes。下载后按卷号重组并校验完整 ZIP。
- 网盘调用在脚本内部自动重试：1007、53000、429、5xx、网络中断、连接重置、DNS 临时故障和超时等，最多六次，指数退避并加入随机抖动；服务端 Retry-After 可优先遵守。明确的授权失效、权限拒绝、文件不存在和无效参数快速失败。传输后 SHA/size 不符可重新下载该卷；已成功 Package 不重复取回。
- 超过自动重试次数后，只重跑失败 Job，不重跑成功 Job。失败是永久性权限/文件问题时标记 blocked，不循环重试。

## 7. Worker 视觉标注

继续遵守 TAGGING_AND_VOCAB_PIPELINE_SPEC_V1.md 的 V1.2 图片数据契约：先读 Pixiv 原始 Tags/标题/简介，再观察原图和双模型候选；主体判断不默认人物；角色使用显式 characters 字典与 Caption 占位符；英文训练标签与中文检索标签分离；watermark 只标明显大水印，小签名不算；不重跑成功粗标，不新增模型。

## 8. 不变量

1. 作者是 Coordinator 认领和分配的最小完整单位。
2. Worker task 是 Worker 认领的最小执行单位，所有任务同构。
3. 冲突就跳过或在 SHA-CAS 冲突后重读；不等待锁、不抢占有效租约。
4. 随机只降低碰撞概率，正确性由 GitHub 原子提交和 SHA-CAS 保证。
5. 不需要会话之间主动通信，也不需要任何外部服务器。
