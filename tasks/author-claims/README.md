# Author Claims — V1.4

路径：tasks/author-claims/<round_id>-<author_id>.json

每个作者每轮最多一个有效 Coordinator owner。Coordinator 从 metadata/author-index.jsonl 随机扫描局部窗口。首次认领及同批任务发布通过 Git Data tree + commit + update_ref(expected_sha) 原子完成。若 main 前进导致 ref CAS 冲突，刷新 main：目标作者已被认领则跳过，未被认领则重建提交；不等待其他会话。

状态：claimed / preparing / published / completed / blocked / excluded。
- owner_session_id + lease_expires_at 标识当前 Coordinator。
- lease_epoch 是 fencing token。接管过期认领时递增；旧 owner 恢复后不能写入。
- published 表示该作者所有 Worker task 已经资源就绪、可认领；此时 Coordinator lease 清空。
- author claim 保存 batch_id、task_ids、取回 request 路径/提交 SHA/Action run ID、preflight commit/run ID、资源与预检状态、Package Artifact 引用和 preflight Artifact 引用。Coordinator 恢复时只读取这些登记的 Action run，不扫描全仓库历史。它不存图片、不构成资源池。

Worker task 必须携带 author_claim_path 和 author_claim_epoch，只有作者记录仍为 published 且 epoch 一致时才能认领。
