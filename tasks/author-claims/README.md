# Author Claims — V1.4

路径：tasks/author-claims/<round_id>-<author_id>.json

每个作者每轮最多一个有效 Coordinator owner。Coordinator 从 metadata/author-index.jsonl 随机扫描局部窗口，使用 Git Data tree/commit + update_ref(expected_sha) 原子创建作者认领、任务记录和批次请求。冲突时重读 main；目标作者 claim 已存在就跳过，只有分支前进而目标不存在时才重试。

状态：
- claimed / preparing：Coordinator 持有 lease。
- published：资源已经验证，Worker tasks 可认领；Coordinator owner 与 lease 清空。
- completed：该作者的所有 Worker tasks 已验收完成。
- blocked / excluded：普通静态任务不能继续；记录原因。

lease_epoch 是 fencing token。接管过期 author claim 时递增 epoch；旧 owner 的任务和写入不再有效。Worker task 必须携带 author_claim_path 和 author_claim_epoch，并核对作者记录仍为 published 且 epoch 匹配。

author claim 保存 batch_id、task_ids、Package Artifact 引用、preflight Artifact 引用和事件。它不是 Package 文件池，只保存短期 Artifact 元数据。
