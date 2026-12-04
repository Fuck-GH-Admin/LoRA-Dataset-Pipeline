# Shared Task Registry — Resource-First V1.3

- current-round.json：当前轮次唯一入口，idle/preparing/ready_for_workers/closed。Coordinator 通过最新 blob SHA CAS 更新；Worker 只接受 ready_for_workers 的计划成员。
- active-scope-index.json：Coordinator CAS 预留、释放精确图片页范围。
- package-cache.json：Coordinator 实际恢复校验后的共享只读 Package Artifact。支持普通单包或原始分卷。
- retrieval-queue.json：旧 FIFO 兼容文件，新 Worker 禁止写入。
- ../claim-locks/<task_id>.json：Worker create-only 唯一锁。所有写入前重新确认当前轮次、锁和 claim owner。
- ../rounds/<round_id>-plan.json 与 <round_id>-resource-readiness.json：由 Coordinator 在实际运行时创建，不沿用旧轮次。

新轮资源全部 ready 后才发布任务并切换指针；每个 Worker 仅认领一个单作者任务。详见 ../../docs/RESOURCE_FIRST_COORDINATION_V1_2.md。当前 idle 不意味着需要自行发布任务。历史记录不参与当前队列。
