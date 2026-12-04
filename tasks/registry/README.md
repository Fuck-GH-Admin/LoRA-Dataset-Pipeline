# Shared Task Registry — Resource-First V1.2

- `active-scope-index.json`：Coordinator 通过 SHA-CAS 登记和释放图片页范围。
- `package-cache.json`：Coordinator 已验证的共享只读 Package Artifact 缓存。
- `retrieval-queue.json`：历史 FIFO 兼容文件；新 Worker 不写入。
- `../claim-locks/<task_id>.json`：Worker 使用 GitHub create-file（不传 SHA）原子竞争创建的唯一任务锁。
- `../rounds/round03-plan.json`：Round 03 作者任务和 ready 状态。
- `../rounds/round03-resource-readiness.json`：Round 03 共享输入与 Package Artifact 的恢复校验记录。

Coordinator 先清理旧轮次、复用/取回 Package、验证全部输入，再发布 8 项单作者任务。Worker 先取得 create-only 任务锁，再更新 claim；SHA-CAS 是二次检查。锁冲突的 Worker 直接跳过，不等待。Worker yield 时先 checkpoint、更新 ready_to_resume，再释放自己的锁；submitted 后保留锁直到 Coordinator 验收。

所有 registry 更新都必须读取最新 blob SHA 后 CAS；锁文件不得覆盖。历史记录通过 Git commit history 追溯。
