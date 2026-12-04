# main 共享 Package 取回操作（2026-12-04）

- 正式入口：`.github/workflows/quark-temp-export.yml`，PR #1 已合并。
- 真实证据：[Run 47181180475](https://github.com/Fuck-GH-Admin/LoRA-Dataset-Pipeline/actions/runs/47181180475)，Artifact ID `15763356444`，普通 ZIP，大小 5,242,869 bytes。归档 5,238,885 bytes、3 静态页、1 卷。实际工作区下载后验证 Artifact SHA-256 `1fbe2ad6b06434aaf60b47420ba63ac0e99b9495f97a2aab5e04b1cd71d8c8ae`，内层归档 SHA-256 `4aab6e468efc39240310f9066dabe01a8728235a334f39dfc52dd6805e68f6cc`，两层 ZIP CRC 通过。缓存保留 1 天；失效则按 FIFO 重新取回。
- 无强制 RSA/AES；旧 decrypt 脚本只用于历史兼容，不是当前入口。仓库是公开的，Actions Artifact 可能被有 GitHub 访问权限的其他用户下载。仅限获授权可中转的公开普通素材；不上传凭证、敏感内容或原图到 Git 历史。
- 每个 Package 独立 Artifact：归档 ≤ 450,000,000 bytes（当前清单全满足），附少量验证记录，实际 payload 安全上限 500,000,000 bytes，低于工作区 512 MB。多个 Package 逐个取回，手工批量单次受 GitHub matrix 256 job 限制，拆为多次运行。不限制图片数量。未来单个超大 Ugoira 需补充分段 Artifact 实现。

## Worker 直接操作（含没有 workflow_dispatch 的 GitHub connector）

1. 成功原子认领 claim。先核对原始分级和输入版本。读取 Manifest、package-cache；若缓存仍有效且归档 SHA 与 Manifest 一致，直接下载 Artifact，验证后复用，不占取回 FIFO。
2. 未命中缓存时读取 `tasks/registry/retrieval-queue.json` 及 blob SHA，追加唯一等待请求；ticket=next_ticket，然后递增 next_ticket。更新用最新 SHA；冲突重新读取重算。request_id 推荐 `r-<task_id>-<ticket>`（小写 ASCII、数字与连字符）。
3. 任何正在检查队列的 Worker/Coordinator 可 CAS 提升 FIFO 队首为 active；默认 capacity=1。只有请求所属 Worker 可执行。未轮到保留 waiting_retrieval，不抢占、不忙循环。
4. 自己进入 active 后将 claim 状态改为 retrieving（同步标签）。用 create_file 在 main **新建** `tasks/retrieval-requests/<request_id>.json`，内容复制 active 的 request_id、task_id、worker_session_id、package_id、ticket。不要修改、覆盖或复用已经提交的请求文件。此文件的单独创建提交触发 Action；不需要密钥、公钥或 workflow_dispatch。
5. 记录提交 SHA。通过 GitHub connector 查询该 SHA 的 push workflow runs，找到 Quark package export (shared)，然后查询实际 job 状态、日志、Artifact。成功后 Artifact 名为 `quark-package-<package_id>-<run_id>`。注意 plan/tests 成功、export skipped 不等同取回成功；下载 job 必须真实 success。
6. 下载 Artifact ZIP 到工作区（GitHub connector download_workflow_artifact）。外层包含 export-summary.json、packages/<package_id>/package.json、packages/<package_id>/archive/<archive_name>，无额外加密。将 Manifest 完整文件或经固定清单抽取的该包 JSONL 交给 `scripts/recover_quark_package_artifact.py`，校验预期归档 SHA-256、大小、ZIP CRC、分卷记录、页路径与图片数后提取静态图片。Ugoira 保留原始 ZIP。
7. 验证后以 SHA-CAS 更新 package-cache；记录 run/artifact ID、大小、归档 SHA、过期时间，然后以最新队列 SHA 释放自己的 active 请求。失败记录具体原因、释放许可；若仍在运行不能释放，保留真实 run ID 等待或恢复。重试需新 ticket/request_id。未轮到可以继续准备输入，不重复下载。
8. Coordinator 验收后才标记 completed 并释放任务范围。Worker 普通结果只写独立目录。

手工 `workflow_dispatch` 的 package_ids 输入仅用于 FIFO 空时由 Coordinator 诊断；正常 Worker 必须使用许可触发。不要在有任务执行时绕过队列。历史分支均已退役。


## Coordinator 批量预取（Resource-First V1.2）

新 Round 的 Worker 不再使用上面的 Worker 直接取回步骤。由 Coordinator 统一准备资源：

1. 确认 `tasks/registry/retrieval-queue.json` 的 active/waiting 均为空，并检查旧 Action 均已结束。
2. 计算所有 Worker 任务所需的缺失 Package；有效 package-cache 项直接复用。
3. 在 main 新建 `tasks/retrieval-requests/<request_id>.json`，使用 `mode=coordinator_prefetch`、`request_id`、`coordinator_session_id`、`round_id`、`manifest_sha256` 和去重后的 `package_ids`。
4. 该单文件 commit 触发现有 Quark package export (shared) workflow。plan 脚本只在 FIFO 为空且 Manifest SHA 匹配时接受该模式；每个 Package 独立 Artifact，matrix 顺序执行。
5. Coordinator 必须检查每个 export job、下载 Artifact 并运行 `scripts/recover_quark_package_artifact.py`。Action 绿勾本身不代表工作区恢复通过。
6. 全部 Package 通过实际恢复校验后，以 package-cache 最新 SHA 做 CAS 写入缓存，再发布 Worker 任务。
7. Worker 只从 package-cache 下载已经准备好的 Artifact，不再申请 FIFO、创建取回请求或触发 Quark Action。资源缺失时报告 Coordinator，不自行等待或绕过队列。

请求格式和约束见 `tasks/schemas/coordinator-prefetch-request.schema.json` 与 `docs/RESOURCE_FIRST_COORDINATION_V1_2.md`。


## 超过连接器单文件物化限制的 Package：45 MB 分卷 Artifact 模式

**不要尝试物化一个大于 100 MB 的聚合 Package Artifact，也不要用旧验证记录替代当前轮次的本地恢复。** Manifest 的原始分卷才是下载边界。

Coordinator 对 `delivery_mode="volume_artifacts"` 的请求，Action 为每个 Manifest volume 建立一个独立 matrix job，并分别上传：
- Artifact 名：`quark-volume-<package_id>-<volume_number>-<run_id>`
- Artifact 内容：原始分卷文件（不超过 45,000,000 bytes）及 `volume.json` 校验元数据。
- 每卷下载到本地工作区后，运行 `scripts/recover_quark_package_volumes.py`，逐个验证外层 Artifact ZIP CRC、volume 文件大小/SHA-256、分卷集合完整性；按 Manifest 的 volume number 拼接完整 ZIP；再验证完整归档大小/SHA-256、ZIP CRC、页路径、图片数量，并提取图片。
- 本地工作区恢复成功后，package-cache 记录每卷的 artifact_id、run_id、name、size、SHA 和过期时间，以及完整归档 SHA。Worker 以后也逐卷下载、在自己的工作区拼合，不需要下载超过 100 MB 的单个 Artifact。

请求示例：

```json
{
  "mode": "coordinator_prefetch",
  "delivery_mode": "volume_artifacts",
  "request_id": "prefetch-round03-hagi-volumes-unique",
  "coordinator_session_id": "coordinator-round03",
  "round_id": "03",
  "manifest_sha256": "<完整 Manifest SHA-256>",
  "package_ids": ["2199289-1bf8821d2dce-0001"]
}
```

这仍然是同一个 Coordinator 预取入口；区别仅在于 Artifact 按原始 45 MB 分卷拆开。每个 volume Artifact 必须真实成功并下载到本地后，才能将该 Package 标记为 verified。
