# Resource-First 多会话协调规范 V1.2（作者一致性分配修订）

- 状态：Round 03 采用的规范
- 核心原则：**先由 Coordinator 准备共享资源，再发布 Worker 任务；Worker 永远不等待 Quark 取回。**
- Worker 数量不固定；按作者完整度和任务体量分配。一个 Worker 只能负责一个作者。当前清洁重跑批次为 8 位作者、123 件作品、172 页、8 个 Worker。
- 适用仓库：`Fuck-GH-Admin/LoRA-Dataset-Pipeline`

## 1. 为什么调整

V1.1 将 Worker 与 FIFO 请求绑定。多个 Worker 同时启动后，只有队首能取回；其余会话进入等待。GPT 会话不是常驻后台进程，FIFO 更新不会唤醒已经结束当前轮次的会话，导致 active slot 可能被一个不再执行的会话占住。

V1.2 将任务生命周期与会话生命周期分开，并把 Quark 取回从 Worker 执行路径中完全移出。

## 2. 新的职责边界

### Coordinator
1. 盘点任务所需 Package 和共享输入。
2. 清理历史等待请求，复用有效 Package Artifact。
3. 汇总缺失 Package，一次性提交 Coordinator prefetch request。
4. 等待 GitHub Actions 完成，逐包下载 Artifact 并实际恢复校验。
5. 将已验证 Artifact 写入 package-cache。
6. 只有所有资源 ready 后，才发布 queued Worker 任务。
7. 监控、恢复、验收 Worker 任务。

### Worker
1. 从已发布的 queued / ready_to_resume 任务中原子认领一项。
2. 下载并校验 Coordinator 已准备好的 GitHub Package Artifact。
3. 读取 Pixiv 原始资料、两个已有模型的粗标和真实原图。
4. 直接完成视觉精标、词表规范化和结果提交。
5. 在页级检查点保存进度；暂停时将任务交还为 ready_to_resume。

Worker 不调用 Quark CLI，不修改 retrieval-queue，不创建 retrieval request，不触发 Quark Action，不在会话中等待资源。

## 3. 运行流程

```text
Coordinator 检查 Round / claims / cache / manifest
                  |
                  v
        取消旧的未完成任务
        保留已提交结果与历史记录
                  |
                  v
      汇总全部任务所需 Package
       复用有效缓存，计算缺失项
                  |
                  v
     Coordinator Prefetch GitHub Action
     一个请求文件，一次批量 Package 选择
     Action 内 max-parallel=1 顺序取回
                  |
                  v
       下载每个 Package Artifact
       恢复归档、SHA / CRC / 路径校验
                  |
                  v
       package-cache 全部资源 ready
                  |
                  v
        发布按作者分配的 queued 任务
                  |
                  v
       用户按 plan 中的 worker_count 启动 Worker
       每个 Worker 认领一项单作者任务，直接看图
                  |
                  v
       checkpoint / ready_to_resume / submitted
                  |
                  v
          Coordinator 验收
```

Coordinator 的批量 Action 只负责取回与封装 Package；它不代替 GPT 执行视觉精标。GitHub Action 成功不等于工作区恢复成功，Coordinator 必须核对 Artifact 并运行恢复脚本。

## 4. Coordinator 批量取回入口

正式入口仍是 main 的 `.github/workflows/quark-temp-export.yml`。新增的 `mode=coordinator_prefetch` 是专门的资源准备入口：

```json
{
  "mode": "coordinator_prefetch",
  "request_id": "prefetch-round02-unique-id",
  "coordinator_session_id": "coordinator-round02-20261204",
  "round_id": "02",
  "manifest_sha256": "<完整 package-manifest.jsonl SHA-256>",
  "package_ids": ["package-a", "package-b"]
}
```

- 文件必须新建在 `tasks/retrieval-requests/<request_id>.json`，不可覆盖旧请求。
- 仅允许在 `retrieval-queue.json` 的 active 和 waiting 都为空时触发。
- plan 脚本核对 request_id 与文件名、Manifest SHA、Package ID 列表；Package ID 必须存在于 Manifest。
- 一次 Action 可选择多个 Package，现有 matrix 对每个 Package 独立导出 Artifact，`max-parallel=1` 保持顺序执行。
- 每个 Package Artifact 名称为 `quark-package-<package_id>-<run_id>`，普通 Artifact，不强制 RSA/AES。
- Package 数量不得超过 GitHub matrix 256 job 限制；超出时拆为多个连续 Coordinator prefetch 批次。
- 若某 Package 失败，只对失败 Package 新建 request_id 重试；不得覆盖或重复触发仍在运行的请求。

### Coordinator 资源验收

每个 Package 必须满足：
- 对应 export job 为 success；
- Artifact 存在且名称与 Package ID / run_id 精确匹配；
- 外层 Artifact ZIP CRC 正常；
- `package.json` 的 Package ID、归档 SHA、分卷记录与 Manifest 一致；
- 恢复后的完整归档大小和 SHA-256 与 Manifest 一致；
- 内层 ZIP CRC 正常；
- Manifest 预期页路径、图片数量和提取文件哈希均通过。

全部通过后才以 package-cache 最新 SHA 做 CAS 更新。缓存记录 Package ID、Manifest archive SHA、archive SHA、Artifact run_id / artifact_id / name / size、verified_at、expires_at、status=available。

Artifact 当前保留期为 1 天。Coordinator 应在 Worker 启动前确认缓存仍有效，并提醒用户资源 ready 后尽快启动 Worker。若延迟到 Artifact 过期，Coordinator 只重取失效 Package，不重取有效项。


### 4.1 原始 45 MB 分卷独立 Artifact 模式

当完整 Package 聚合 Artifact 超过当前 GitHub connector 的 100 MB 本地物化限制时，不得尝试下载/物化聚合 Artifact。Coordinator request 增加：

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

- plan 输出每个 `(package_id, volume_number)` 一个 matrix item。
- Action 逐个从夸克取回 Manifest 指定的原始 volume，单卷 ≤45,000,000 bytes；先核验该卷大小和 SHA-256，再上传独立 Artifact。
- Artifact 名称：`quark-volume-<package_id>-<volume_number>-<run_id>`。Artifact 内容只包含该卷原始字节和 `volume.json` 元数据。
- Coordinator 必须把每个小 Artifact 分别下载/物化到本地工作区，不能只检查 Action 成功。
- 运行 `scripts/recover_quark_package_volumes.py`，验证每卷 Artifact ZIP CRC、卷号/文件名/大小/SHA 与 Manifest 一致，检查卷号完整无重复，再按卷号拼接原始完整 ZIP。
- 拼接后验证完整归档大小和 SHA-256、ZIP CRC、Manifest 页路径、图片数量和图片解码；只有全部通过才更新 package-cache。
- package-cache 的 `delivery_mode` 设为 `volume_artifacts`，保存每卷的 artifact_id、run_id、name、size、SHA、expires_at。Worker 也必须逐卷下载并在自己的本地工作区拼合，不得依赖超限聚合 Artifact。
- 此模式不改变 Quark 原始分卷、不重新切片、不重新压缩；传输的就是 Manifest 记录的原始 45 MB 卷。

## 5. Round 03 清洁重跑：按作者分配

Round 03 把 Round 01 已提交的三个作者和 Round 02 的五个作者统一纳入干净的视觉精标重跑。当前预期：

| 作者 | author_id | 作品数 | 图片页 | Package 数 | Worker 数 |
|---|---:|---:|---:|---:|---:|
| Shimizu | 2830609 | 5 | 16 | 2 | 1 |
| LAM | 17429 | 8 | 8 | 1 | 1 |
| lack | 83739 | 9 | 9 | 1 | 1 |
| しらび | 216403 | 8 | 24 | 1 | 1 |
| 碧風羽 | 635526 | 22 | 24 | 1 | 1 |
| ナナｓ風景絵描き | 3199975 | 34 | 36 | 1 | 1 |
| Arknights 合集作者 | 999809 | 1 | 18 | 1 | 1 |
| 萩森じあ | 2199289 | 36 | 37 | 3 | 1 |
| **合计** | | **123** | **172** | **11** | **8** |

Coordinator 必须以当前 Manifest、Catalog、Round 01 preflight、Round 02 plan 和原始双模型分片重新验证这些数字；任何差异都停止并报告。

### 作者分配规则

- 每个 Worker claim 的 `scope.author_ids` 必须恰好包含一个 author_id，禁止跨作者任务。
- 作者总静态页数在约 60 页以内，原则上由一个 Worker 完整负责该作者全部作品和 Package。
- 作者页数明显超过约 60 页，或作品数量/任务体量确实过大时，才允许将同一作者拆给多个 Worker；每项任务仍只含该作者，目标约 60 页，按完整作品边界分配。
- 同一作品的多页不得拆给不同 Worker。若单件作品本身超过 60 页，由一个 Worker 完整负责，作为不可拆作品例外。
- 多个 Worker 可以读取同一个 Package Artifact；Package 是共享只读输入，不进入冲突键。冲突键只登记 `image:<work_id>:<page>`。
- 当前 8 位作者均不超过约 60 页，因此每位作者一项任务，共 8 个 Worker。Hagi 的 3 个 Package 由同一个 Worker 负责。
- Ugoira 和 141193997 的 71 页跨 Package 传输测试不属于视觉标注任务，不混入 Worker。

每项 claim 明确登记唯一 author_id、该作者完整 work_ids、所有 page keys、所有 package_ids、goal、expected_coverage、输入版本和输出路径。当前任务设置 `complete_author=true`、`needs_retrieval=false`、`asset_types=["image_zip"]`。

生成 `tasks/rounds/round03-plan.json`，包含 status=ready_for_workers、8 tasks、8 authors、123 works、172 pages、11 Packages；逐页 page-key 覆盖必须 unique=172、missing=0、duplicates=0。生成 `tasks/rounds/round03-resource-readiness.json` 记录所有共享输入和 Package Artifact 的 SHA、run/artifact ID、expiry 及实际恢复校验结果。

所有 8 个 claim 初始 draft；active-scope-index reservation CAS 成功后才改 queued。不预先认领、不填写 worker_session_id。Coordinator 不启动 Worker。

## 6. 任务状态与会话租约

新增状态 `ready_to_resume`，用于任务已保存检查点但当前 Worker 不再执行。

```text
queued -> claimed -> running -> submitted -> completed
                      |
                      +-> ready_to_resume -> claimed -> running
                      |
                      +-> blocked -> ready_to_resume / running
```

- `queued`：资源已 ready，等待首次认领。
- `claimed`：Worker 已原子认领并声明目标。
- `running`：正在处理图片。
- `ready_to_resume`：已有检查点，当前没有 Worker 持有执行租约。
- `blocked`：明确的内容或技术阻塞；任务范围仍保留。
- `submitted`：完整结果提交，等待 Coordinator 验收。
- `completed`：Coordinator 验收通过并释放范围。

旧的 `waiting_retrieval` / `retrieving` 只为历史 Round 01 记录保留；Resource-First Worker 不得进入这些状态。

Worker 暂停时先将已完成页、剩余页、结果路径、Package Artifact 信息写入 `tasks/results/<task_id>/checkpoint.json` 并提交，再以 claim 当前 SHA 更新为 ready_to_resume，清空 worker_session_id、claimed_at、lease_expires_at，更新 status 标签并记录 yield 事件。reservation 保留。

新 Worker 原子认领 ready_to_resume 后，读取 checkpoint 接续，不重复已完成页面。若 Worker 突然中断，lease 过期只是检查信号；Coordinator 核实旧 Worker 已停止后才可释放租约并改为 ready_to_resume，不能让两个 Worker 同时写同一任务。

## 7. 范围互斥与 CAS

- Coordinator 是唯一任务发布者。
- `active-scope-index.json` 是唯一范围互斥表，所有写入使用最新 blob SHA CAS。
- Worker claim 使用 `tasks/claims/<task_id>.json` 当前 SHA CAS。
- 多个任务可以读取相同 Package Artifact；不同 page key 可以并行处理。
- 相同 `image:<work_id>:<page>` 不能出现在两个活动任务中。
- 任务取消/完成时，先更新 claim 状态，再以最新 SHA 释放 reservation。
- SHA conflict/409 后必须重新读取并重做冲突检查；不得强推或覆盖其他会话更新。

## 8. Worker 质量要求

V1.2 的视觉校订规则不变：先读 Pixiv 原始 Tags/标题/简介，再看真实图片和两个已有模型预测；保留正确候选、纠错、补漏、消歧和主次调整；风景、建筑和自然场景不默认人物为主体；逐页判断；对可确认的非原创虚构角色保存规范角色名与有证据的作品名；使用显式 characters 字典键和 Caption 占位符；生成英文 Danbooru Tags、英文 Caption、中文 Caption、独立中文检索标签；用固定版本离线词表规范化。不增加第三个打标模型，不重复成功粗标，不把语义判断外包给普通程序。

## 9. 验收

Round 03 开始前：
- 11/11 Package 有效且恢复校验通过；
- 共享输入覆盖 8 位作者、123 works、172 pages；
- 词表 Artifact 有效；
- queued Worker tasks=8；
- 每个 task 的 author_ids 恰好一个；
- page keys unique=172、missing=0、duplicates=0；
- 每个任务的 Package 依赖均有效。

Round 03 完成后，Coordinator 逐任务验收范围、图片 SHA、V1.2 结构、角色映射、词表审计、中英文 Caption、简单 `watermark` 字段、检查点和实际执行证据。只有验收通过才改为 completed 并释放 reservation 与任务锁。

## 10. 提示词

- Coordinator：`prompts/COORDINATOR_SESSION_PROMPT.md`
- 所有 Worker 共用：`prompts/WORKER_SESSION_PROMPT.md`

不要为每个 Worker 生成不同提示词。用户按 plan 的 worker_count 启动会话；每个 Worker 只认领一个单作者任务。

## 11. 水印字段

Worker 仅在每页 refined JSON 的 `watermark` 对象中标记明显影响观感的大水印；小型角落签名、作者落款和小 Logo 不算。无需额外文件、独立轮次或专项验收。


## 作者一致性分配（修订）

- 每个 Worker claim 的 `scope.author_ids` 必须恰好包含一个 author_id；禁止跨作者任务。
- 作者总量约 60 张静态页以内，原则上一个 Worker 完整负责该作者全部作品和 Package。
- 作者明显超过约 60 页或作品数量/任务体量过大时，允许同一作者拆给多个 Worker；每个任务仍只含该作者，按完整作品边界分配，单件作品不拆分。
- Package 是共享只读输入；同 Package 的不同作品/页可以并行读取，冲突键只用 `image:<work_id>:<page>`。
- 当前清洁重跑：8 位作者、123 件视觉作品、172 张静态图片页、11 个视觉 Package，8 个 Worker。作者：Shimizu 16 页、LAM 8 页、lack 9 页、しらび 24 页、碧風羽 24 页、风景作者 36 页、Arknights 合集 18 页、萩森じあ 37 页。
- Round 01 的 Ugoira 和 141193997 的 71 页传输专项不属于该视觉批次；不混入 Worker 任务。


## 12. 原子任务认领锁

claim 文件 SHA-CAS 不再是唯一互斥手段。每个 Worker 认领前必须通过 GitHub create-file 操作创建唯一文件 `tasks/claim-locks/<task_id>.json`，不传 SHA。对同一路径同时 create 时，实测只有一个创建成功，另一个返回 422。

锁创建成功后，Worker 必须重新读取 claim，确认 queued/ready_to_resume 且无 worker owner，再使用最新 SHA 更新 claim。若 SHA 冲突，只有锁仍归自己且 claim 仍可认领时才允许重试；不得盲目刷新 SHA 覆盖他人 owner。

- 锁文件包含 task_id、owner_session_id、created_at、claim_sha_before_lock 和精确 page_keys。
- 锁冲突的 Worker 直接跳过任务，不能等待或写入 claimed event。
- Worker yield 时先提交 checkpoint、更新 ready_to_resume，再删除自己持有的锁。
- Worker submitted 后保留锁，Coordinator 验收后释放。
- Coordinator 处理取消、完成和失效会话时负责释放锁。
- 锁 owner 与 claim.worker_session_id 必须一致；不一致时阻止执行并交由 Coordinator 修复。

完整实现说明见 `tasks/claim-locks/README.md`。


## 13. 三小时 Worker 失联判定

- 任务认领时 `last_activity_at=claimed_at`，`lease_expires_at=claimed_at+3h`。
- Worker 必须每 30 分钟内写入一次 `heartbeat` 事件并更新 `last_activity_at`、`updated_at` 和 `lease_expires_at=last_activity_at+3h`；checkpoint/result commit 也刷新活动时间。
- Coordinator 只有在最后一次有效 heartbeat/checkpoint/result commit 后连续满 3 小时无响应，且 GitHub commit history 没有更晚写入时，才可判定 Worker 会话失效。
- 超时后 status=`failed`，failure_reason=`worker_timeout_no_heartbeat_3h`，追加 `worker_timeout` 事件；清空 worker_session_id/lease，释放 owner 匹配的任务锁，但保留 claimed_at、checkpoint、已提交结果及 active-scope reservation。
- failed 表示该次会话未完成。Coordinator 检查检查点后可显式改为 `ready_to_resume` 重新分配；没有检查点则从头开始。不得删除部分成果或把 failed 当作 completed。
- Worker 不得自行判定超时或标记 failed。Worker heartbeat 最大间隔 30 分钟；Coordinator 的失联阈值固定 3 小时，不得用 60 分钟替代。
