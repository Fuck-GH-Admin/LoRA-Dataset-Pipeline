# Claim Locks — Legacy

V1.4 不再使用 tasks/claim-locks/。Worker 直接对 tasks/claims/<task_id>.json 使用 GitHub Contents API 的 blob SHA-CAS 认领任务。任务文件本身就是唯一互斥点。

本目录和历史锁文件仅为旧轮次审计保留。新 Coordinator/Worker 不创建、不读取、不删除此目录中的锁。
