# Worker Task Claims — V1.4

tasks/claims/<task_id>.json 是统一 Worker 任务记录。所有 Coordinator 创建的任务使用相同 Schema、标注规范和验收要求；不按创建者区分优先级。

Worker 从 author-index 的随机起点顺序扫描，读取当前 round 的 author claim，再从其 worker_task_ids 中寻找 queued 或 ready_to_resume 任务。每个 task 的 author_claim_path 与 author_claim_epoch 必须匹配当前 published author claim。

认领直接使用任务文件当前 blob SHA 做 GitHub update_file SHA-CAS：queued/ready_to_resume -> claimed。若出现 409/422，重新读取目标文件；状态已变化则跳过，仍可认领则用最新 SHA 重试。无需单独 claim-lock 文件。不同任务文件的写入冲突也只需刷新该文件 SHA 后重试。

Worker 只认领一项任务。心跳最多间隔 30 分钟；3 小时无有效活动由 Coordinator 核查后恢复。Worker 提交后保留任务记录，Coordinator 验收后标记 completed。
