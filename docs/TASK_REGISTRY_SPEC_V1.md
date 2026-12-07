# GPT 会话任务登记与协调规范 V1.1（历史协议）

> **历史协议，已废弃，不可执行。** 当前唯一有效协调规范为 [V2.1 服务器协作规范](COORDINATION_V2_SERVER_PLAN.md)。[Resource-First V1.5](RESOURCE_FIRST_COORDINATION_V1_2.md) 同样已关闭；不得根据旧 GitHub current-round.json 初始化 V2.1。下文只用于追溯旧设计。

- 状态：Coordinator/Worker 双阶段认领协议已确定
- 核心模式：**一个或多个 Coordinator + 任意数量的同提示词 Worker**
- 原则：Coordinator 决定任务和范围；Worker 原子认领并声明目标；共享基础设施；按资源能力排队。

## 1. 设计目标

允许用户一次开启几十个 Worker 会话，而不需要为每个会话编写专属提示词。Coordinator 预先准备明确、互不冲突的任务队列；所有 Worker 使用同一份通用启动提示词，自行从队列认领一个已分配任务，并在同一次原子更新中声明自己将完成的目标。

- Coordinator **分配任务**，不替 Worker 认领任务，也不为每个 Worker 指定独立提示词。
- Worker **认领一个已分配任务并声明目标**，不自行创造任务或扩大范围。
- 一项任务只能有一个 Worker 成功认领。
- 一个或多个 Coordinator 可以并行分配，但必须共用中央范围登记表，并通过 GitHub 文件 SHA 做 compare-and-swap（CAS）更新。
- 任务可以并行执行；夸克取回按共享 FIFO 队列控制并发，默认一次一个。
- 普通数据任务不创建临时分支；共享代码和基础设施改动才使用功能分支/PR。

## 2. 会话角色

### 2.1 Coordinator：任务分配者

一个或多个 Coordinator 均可使用同一套提示词和规则。负责：

1. 阅读 README 和全部必读文档，检查 main、Manifest、现有任务、结果缓存和基础设施状态。
2. 确定需要完成的工作，拆成可独立执行且范围明确的任务。
3. 为每项任务定义 `goal`、`scope`、`conflict_keys`、优先级、输入版本、预期覆盖和交付要求。
4. 检查 `tasks/registry/active-scope-index.json`，通过 CAS 预留互斥范围。
5. 在 `tasks/claims/<task_id>.json` 创建 draft 任务记录；完成范围预留后将状态改为 queued，任务才对 Worker 可见。
6. 维护任务队列、处理过期/阻塞/失败任务、验收结果并释放完成任务的范围预留。
7. 向用户提供统一 Worker 启动提示词。**不再为每个任务生成一份不同的 Worker 提示词。**

多个 Coordinator 同时工作时，必须使用同一个 `active-scope-index.json`。每次更新都带当前 GitHub blob SHA；若更新因 SHA 过期失败，必须重新读取、重新检查冲突后再试。不能使用本地缓存的旧索引直接覆盖。无法执行 CAS 时，只允许一个 Coordinator 负责分配。

### 2.2 Worker：任务执行者

所有 Worker 使用完全相同的 `prompts/WORKER_SESSION_PROMPT.md`，无需 task_id 占位符或个性化提示词。

Worker 启动后：

1. 阅读 README 和规定的必读文档。
2. 检查共享任务队列，选择优先级最高、创建时间最早且仍为 queued 的任务。
3. 核对任务记录已在中央范围索引中登记，范围、输入和共享基础设施均可执行。
4. **在同一次 GitHub 文件更新中**完成认领和目标声明：将状态改为 claimed，填写 `worker_session_id`、`worker_declaration`、`claimed_at`、租约和事件，并使用刚读取的文件 SHA 更新。
5. 只有 GitHub 确认更新成功后，才算认领成功。若 SHA 冲突，重新读取任务；若已被其他 Worker 认领，则跳过并认领下一项。
6. 只执行该任务的既定范围；提交结果后将状态改为 submitted，交由 Coordinator 验收。
7. 没有 queued 任务时，不得自创任务；报告队列为空并等待 Coordinator 发布新任务。

Worker 不得创建任务分配、修改 `goal`、`scope`、`conflict_keys`、输入版本或输出路径，也不得认领第二项任务，除非 Coordinator 明确要求本会话继续领取下一项。

## 3. 任务记录与状态

每项任务只有一份权威记录：

- 路径：`tasks/claims/<task_id>.json`
- 模板：`tasks/templates/claim.template.json`
- Schema：`tasks/schemas/claim.schema.json`
- 输出：`tasks/results/<task_id>/`

任务记录同时承担 Coordinator 分配单和 Worker 认领记录，不另建重复的 assignment/claim 文件。

必须包含：

- `task_id`、`coordinator_session_id`、`worker_session_id`
- `operation`、`priority`、`status`
- `goal`：Coordinator 分配的目标
- `worker_declaration`：Worker 认领时对目标、范围和交付的明确复述
- `tags`、`scope`、`conflict_keys`
- `inputs`：基线 commit、Manifest SHA-256、粗标 run、词表版本、数据契约版本
- `output_path`、`expected_coverage`、`task_instructions`
- 创建、认领、更新、租约时间
- `events`、结果 commit、报告路径、阻塞原因

状态流转：

```text
draft -> queued -> claimed -> running -> submitted -> completed
                         |       |
                         |       +-> waiting_retrieval -> retrieving -> running
                         +----------> blocked -> running
                         +----------> failed
draft/queued/claimed/blocked -> released or cancelled (Coordinator controlled)
```

- `draft`：Coordinator 正在登记，Worker 必须忽略。
- `queued`：已成功预留范围，可被 Worker 认领。
- `claimed`：Worker 已通过原子更新认领并声明目标。
- `running`：正在处理。
- `waiting_retrieval`：已进入夸克取回等待队列。
- `retrieving`：持有取回许可，正在取回/校验。
- `blocked`：明确受阻，仍占用任务范围。
- `submitted`：Worker 已提交结果，等待 Coordinator 验收。
- `completed`：Coordinator 验收通过并释放范围预留。
- `failed`：执行失败，保留进度和证据。
- `released` / `cancelled`：Coordinator 释放或取消任务。

每份任务记录的 `tags` 必须恰好包含一个与 `status` 一致的 `status:<value>` 标签；更新状态时同步替换标签。

## 4. Coordinator 分配任务与多协调会话冲突控制

中央登记表：`tasks/registry/active-scope-index.json`。

该文件只由 Coordinator 修改，保存所有 draft 以外且仍占用范围的任务预留。多个 Coordinator 必须通过该文件的 SHA 进行 CAS：

1. Coordinator 创建唯一任务文件，初始状态为 draft。
2. 读取 active-scope-index 当前内容和 blob SHA。
3. 将新任务的 `conflict_keys` 与所有现有 reservation 比较。
4. 若冲突，任务保持 draft 并报告冲突；不得发布到队列。
5. 若无冲突，使用刚读取的 SHA 更新索引，增加 reservation 并递增 generation。
6. 若更新返回 SHA conflict/409，重新读取索引并从第 2 步重做；不能沿用旧检查结论。
7. 索引预留成功后，将任务记录从 draft 改为 queued。Worker 只领取 queued 任务。
8. 若发布 queued 失败，Coordinator 应恢复发布或移除孤立 reservation，不能留下无人解释的锁。
9. Coordinator 验收完成后，先使用当前 claim 文件 SHA 将任务状态改为 completed 并记录验收事件，再使用 active-scope-index 的最新 SHA 移除对应 reservation。若第二步失败，reservation 暂时保留并重试，不能先释放范围再标记完成。明确取消/释放任务时同样先更新任务记录，再释放 reservation。blocked、submitted 和运行中的任务继续保留预留。

这样多个 Coordinator 即使同时分配任务，也不会仅靠各自的本地检查而产生重叠范围。

### 4.1 冲突键

- `image:<work_id>:<page>`：对图片页进行精标/修订的互斥资源。
- `package:<package_id>`：对同一个 Package 的取回/重建互斥。
- `infra:<resource>`：共享代码、工作流、schema 等基础设施改动。

完整作者任务必须根据当前 Manifest 展开全部图片页键和相关 Package 键。单作品/单页任务使用精确主键。只读共享输入（Pixiv JSON、Catalog、已发布粗标、词表）不构成冲突。

标签仅用于检索，真正的范围以 `scope` 和 `conflict_keys` 为准。

## 5. Worker 原子认领与目标声明

Worker 从 queued 任务中按以下顺序选择：priority 降序、created_at 升序、task_id 字典序。

认领前确认：

- 任务状态仍是 queued。
- active-scope-index 存在对应 reservation，且 conflict_keys 完全一致。
- scope 和 expected_coverage 清楚，输入版本与当前仓库一致。
- 任务输出路径唯一，未被已有结果占用。
- 当前共享基础设施可执行；若取回入口未就绪，认领后应如实 blocked，不另建临时取回工具。

Worker 生成一个逻辑 session ID（例如 `worker-<task_id>`，用于关联记录，不作为身份认证），并填写 `worker_declaration`，明确复述：
- 我将处理哪个作者/Package/作品/图片页；
- 要执行什么操作；
- 预期交付哪些文件及覆盖数；
- 不会处理哪些范围外内容。

随后在同一次文件更新中设置 status=claimed、worker_session_id、worker_declaration、claimed_at、lease_expires_at、updated_at、events，并用当前 SHA 调用 GitHub Contents API 更新文件。**这次更新就是任务认领和目标声明，不拆成两个步骤。**

GitHub Contents API 的 SHA 冲突用于竞争控制：同一任务只有一个 Worker 能以当前 SHA 更新成功。失败的 Worker 必须重新读取并跳过已被认领的任务，不能声称自己也认领成功。

## 6. 共享夸克取回 FIFO 队列

多个 Worker 可以同时认领、检查元数据和准备标注，但默认不同时发起多个夸克取回任务。统一队列位于 `tasks/registry/retrieval-queue.json`。

- 默认 `capacity=1`，按 ticket FIFO 顺序依次取回。
- Coordinator 只有在实际 Runner、网络和 Artifact 能力允许时，才可以提高 capacity。
- Worker 先检查 `tasks/registry/package-cache.json` 是否存在可复用且未过期的 Package Artifact；必须匹配当前 Manifest archive SHA-256，并在下载后再次校验实际 archive SHA-256，不能只按文件名复用。缓存记录包括 Artifact run_id/artifact_id、名称、大小、来源 task_id、验证时间和过期时间；每个 package_id 只保留一条当前有效记录，更新时替换旧记录而不是追加重复项；更新缓存文件也必须使用当前 SHA 做 CAS。
- 若无有效缓存，Worker 将 `task_id + package_id + worker_session_id` 请求追加到 waiting 队列，使用当前文件 SHA 做 CAS 更新；请求还包含 ticket、requested_at、lease_expires_at 和 `started_at: null`，相同 task/package 请求只能存在一份。
- 当 `active.length < capacity` 且 waiting 非空时，任何正在检查队列的 Worker 或 Coordinator 都可以用 CAS 将 ticket 最小的队首请求从 waiting 移入 active，并填写 `started_at`。这只是发放许可；只有请求所属 Worker 看到自己的 request_id 位于 active 后才可以开始取回。
- 只有请求进入 active 列表后才允许启动共享取回工作流。未轮到时，Worker 状态为 waiting_retrieval；可以继续不依赖原图的准备工作，不得忙循环或绕过队列。完成一个 active 请求并释放后，下一次队列检查会提升新的队首请求。
- 取回成功后必须校验每个分卷 SHA、重建归档 SHA、页数和 Manifest 路径，再记录 Artifact run_id/artifact_id/大小/哈希/过期时间到任务结果。
- 验证完成或失败退出后，Worker 用最新 SHA 释放自己的 active 请求，等待队列中的下一项可以进入。
- 取回失败必须记录错误并释放许可；若需要重试，重新进入队尾，避免永久占锁。
- 租约过期只提示 Coordinator 检查；不能由其他 Worker 自动抢占 active slot。

main 共享无强制加密取回入口已合并并完成真实单包恢复。持有 active FIFO 许可后，按照 [共享取回操作](SHARED_PACKAGE_RETRIEVAL.md) 提交唯一 `tasks/retrieval-requests/<request_id>.json` 不可变请求（包含 request_id、task_id、worker_session_id、package_id、ticket），由 main 的 push Action 启动。用该提交 SHA 查对应 run；不能重复提交请求，也不得使用退役分支。当前工作区无法继续等待时，保留真实任务状态、许可与运行 ID，供下次会话继续；不得伪造 Worker 或释放仍运行的许可。

## 7. 标签与输入版本

建议标签命名空间：

- `author:<author_id>`
- `package:<package_id>`
- `work:<work_id>`
- `operation:gpt-refine`、`operation:quark-retrieve`、`operation:author-batch`
- `schema:v1.2`
- `source:<run_id>`
- `vocab:<vocab_version>`
- `status:<value>`

每个任务固定记录 Manifest SHA、base commit、粗标 run、词表版本及数据契约版本。若版本发生变化，Coordinator 决定是否重建任务或更新基线；Worker 不自行改变输入。

## 8. Worker 统一提示词

所有 Worker 会话使用同一份文件：

`prompts/WORKER_SESSION_PROMPT.md`

不再使用 task-specific placeholder，不再由 Coordinator 为每个 Worker 生成不同提示词。任务目标和范围都在 queued 任务记录里，由 Worker 认领时读取并声明。

Coordinator 使用：

`prompts/COORDINATOR_SESSION_PROMPT.md`

Coordinator 可以有一个或多个；Worker 提示词始终只有一套。

## 9. 分支与结果策略

- 普通取回、GPT 精标、词表查询和结果提交：直接在 main 的唯一任务路径写入，不创建临时分支。
- 多个 Worker 同时提交不同文件时，若 main 更新发生 SHA conflict，重新读取最新版本再提交；不得 force-push 或覆盖他人文件。
- 共享 CLI、Actions、schema、数据契约和基础设施修改：由 Coordinator 统一分配，使用功能分支/PR。
- 每个任务写入 `tasks/results/<task_id>/`，至少包含 task.json、report.md、校订 JSONL、规范化结果、中文检索结果和必要审计文件。
- Worker 完成后状态改为 submitted；Coordinator 验收覆盖数、哈希、词表、结构和实际执行证据，通过后改为 completed 并释放 reservation。
- 模拟测试、Action 成功、真实下载和真实视觉校订必须分别记录。

## 10. 第一阶段实现边界

先使用 GitHub 文件和 Contents API 的 SHA-CAS，不增加数据库、常驻服务或额外模型：

- 任务队列：`tasks/claims/` 中 status=queued 的记录。
- 多 Coordinator 范围控制：`tasks/registry/active-scope-index.json`。
- Worker 原子认领与目标声明：更新对应任务 JSON，使用当前 SHA。
- 夸克 FIFO：`tasks/registry/retrieval-queue.json`。
- 已验证 Artifact 缓存：`tasks/registry/package-cache.json`。
- 通用 Worker 启动提示词：`prompts/WORKER_SESSION_PROMPT.md`。
- Coordinator 启动提示词：`prompts/COORDINATOR_SESSION_PROMPT.md`。

不为每个 Worker 创建分支、提示词或基础设施。若任务量增长到 GitHub Contents API 的 CAS 竞争不可接受，再评估专用调度服务；在此之前保持简单。
