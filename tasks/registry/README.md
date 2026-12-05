# Shared Registry — GitHub 原生随机作者协作 V1.4

唯一共享轮次身份：current-round.json。首个 Coordinator 通过 SHA-CAS 初始化 active round；其他 Coordinator 加入同一轮次。

作者任务认领不使用全局索引或 FIFO：
- tasks/author-claims/<round_id>-<author_id>.json：作者级唯一认领、Coordinator 租约和 fencing epoch。
- tasks/claims/<task_id>.json：统一 Worker task，Worker 直接 SHA-CAS 认领。
- tasks/rounds/<batch_id>-plan.json：Coordinator 局部随机窗口的任务计划。
- tasks/retrieval-requests/<request_id>.json：不可变 Quark 请求；多个请求并行触发独立 Actions。
- tasks/results/<task_id>/：Worker 结果。

active-scope-index.json、package-cache.json、retrieval-queue.json 与 claim-locks/ 属于旧 Resource-First FIFO/单 Coordinator 协议，V1.4 不使用。不要为新任务写入这些文件。
