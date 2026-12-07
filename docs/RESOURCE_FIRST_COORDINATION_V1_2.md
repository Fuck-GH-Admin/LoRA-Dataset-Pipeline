# Resource-First 多会话协作规范 V1.5（历史协议）

> V1.5 已关闭，仅保留历史记录；不得用于启动新会话或修改活动状态。当前执行协议为 [V2.1 服务器协作规范](COORDINATION_V2_SERVER_PLAN.md)。

以下为 V1.5 当时的协调协议。视觉标注数据契约仍为 V1.2，原始数据、词表、粗标与资源恢复脚本不变。V1.4 作者随机扫描仅属于 Coordinator；Worker 从已发布任务池选择，不扫描作者目录或全量作者索引。

## 权威状态及原子边界
- tasks/registry/current-round.json：共享轮次，只有 active/V1.5 可执行。
- tasks/author-claims/<round>-<author>.json：作者级唯一认领及 Coordinator lease_epoch。
- tasks/claims/<task>.json：任务唯一权威记录（schema 1.3）。
- tasks/published/<round>/<task>.json：可领取任务索引；tasks/leased/<round>/<expiry_ms>-<task>.json：已领取租约索引；tasks/coordinator-leases/<round>/<expiry_ms>-<author>.json：待恢复 Coordinator 租约索引。
- tasks/rounds 和 tasks/retrieval-requests：不可变批次计划、preflight 和取回请求；同次请求 commit 触发独立 Actions。
- tasks/results/<task>/：真实精标输出和累计检查点。tasks/registry/retained-submissions.json：上轮已提交结果的保留范围，防止重跑覆盖。
- active-scope-index.json、package-cache.json、claim-locks/ 属历史协议，不参与 V1.5。

所有新状态转换必须使用 scripts/coordination_protocol.cjs。模块使用 GitHub Git Tree + Commit + update_ref(expected_sha,force=false)，从同一 pinned HEAD 读写，任务与相关索引同时变更。不是逐文件非原子更新。冲突重读实际状态；任何轮次关闭、旧 epoch、错误 owner 或有效租约都阻止越权写入。

## Coordinator
随机读取作者索引的局部窗口，availableAuthors → makeBatch → reserve 原子登记，约 60 页按完整作品分配。原始 Manifest 是唯一数据依据，单件作品不拆分；严格保持 R18/R18G/Ugoira 排除与预检。reconcile 读取确切 immutable request commit 的真实 Actions run 和 Artifact，记录最近观测；status 查询实时状态，避免将过期快照误作仍在运行。只有逐项 preflight 和实际下载、恢复、哈希/CRC/图片解码通过，publishAuthor 才将作者、可执行任务和索引一并提交。blockAuthor 保存确切故障；recoverAuthor 递增 epoch 接管过期 Coordinator，沿用旧请求。refreshExpired 仅对确实失效资源创建新请求，保护仍有效 Worker，保留已提交及检查点。

## Worker
启动读 active round；randomClaim 只使用本轮发布索引与已过期 Worker 租约索引。继续 remaining 直到成功或实际候选耗尽；错误不可冒充空队列。claimOne 原子转移索引，设置 owner、worker_epoch、租约；过期后另一 Worker 可接管，旧 owner 写入被拒绝。changeWorker 记录实际下载、验证、视觉精标、归一化等阶段；每 30 分钟内 heartbeat，租约 3 小时。save(false) 提交累计检查点和结果，save(true) 同一 commit 写入全部结果和 submitted 并清租约。输出提交 commit SHA 由函数返回，Git 历史为权威提交证据，禁止声称同一个 commit 可在自身内容中存储其 SHA。yieldWorker 释放任务为 ready_to_resume；后续 Worker 从真实 checkpoint 续做。只有独立验收后才可标为 completed。所有视觉语义仍由真实图片观察，遵守 V1.2。

## 状态与测试边界
Actions run 状态是外部真实状态，Git 记录 resource_observation 是有时间的观察；发布时再次读取 live Artifact 并校验身份。Coordinator 被中断时下一会话可恢复，当前未部署后台轮询服务。真实资源下载/解码须由生产 Coordinator 实际执行，测试夹具不得冒充生产数据。测试文件 tests/test_coordination_protocol.cjs 可用 Node 运行。测试分支真实 GitHub 提交验证见 docs/COORDINATION_V1_5_TEST_REPORT.md。
