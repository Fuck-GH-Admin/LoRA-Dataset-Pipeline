# GPT 会话任务登记与协调规范 V1.0

- 状态：已确定，作为多会话协作的任务分配依据
- 适用仓库：`Fuck-GH-Admin/LoRA-Dataset-Pipeline`
- 核心模式：**一个协调会话（Coordinator）+ 多个执行会话（Workers）**
- 原则：共享基础设施、明确任务边界、独立结果目录；不为普通数据任务创建临时分支。

## 1. 目标与基本原则

本规范用于避免多个 GPT 会话重复取回、重复精标、覆盖彼此结果，减少每次新会话重新构建提示词和执行环境的成本。

1. 同一时间由一个协调会话统一规划、分配和登记任务。执行会话不得自行扩展任务或另行认领新任务。
2. 每项会改变数据或资源状态的工作，开始前必须先有已提交的任务认领记录。
3. 原始图片、Pixiv JSON、Catalog、双模型粗标和 Danbooru 词表作为共享只读基础设施。能复用就复用，不重复下载、推理或部署。
4. 每个任务有唯一 `task_id`、明确 scope、输入版本、输出路径和状态。任务标签用于检索、统计和审计。
5. 任务结果写入自己的唯一目录；原始数据和其他任务的结果不得覆盖。
6. 任务记录、Git 提交和验收报告共同构成审计链：认领记录说明谁负责什么，提交说明实际改了什么，报告说明完成程度和证据。
7. 普通数据任务不需要独立 Git 分支。只有共享代码、工作流、数据契约或高风险基础设施改动，才按需要使用功能分支和 PR。

## 2. 会话角色

### 2.1 Coordinator（唯一协调会话）

协调会话负责：

- 阅读 README 及所有必读规范，检查仓库当前状态。
- 维护待办任务清单，选择作者、Package、作品或图片页范围。
- 查询当前有效认领，检查任务冲突和已有完成结果。
- 生成唯一 task_id，提交任务认领 JSON 到 `tasks/claims/`。
- 将任务模板填充为完整、可直接复制的 Worker 提示词。
- 分配执行会话标识，记录输入版本、目标输出路径和验收要求。
- 跟踪 claimed / running / blocked / completed 等状态，处理续期、释放、重分配和失败。
- 验收结果，确认覆盖率、哈希、规范化和报告后归档任务。

**只有 Coordinator 创建新任务认领、改变任务 scope 或重新分配任务。** 这样将“是否允许开始一项工作”的决策集中在一个地方。该角色是项目流程约定，不是对 ChatGPT 会话身份的密码学认证。

### 2.2 Worker（执行会话）

执行会话负责：

- 先阅读 README 和规定的必读文档，再读取自己被分配的 claim。
- 确认 claim 仍有效、scope 与输入版本一致。
- 只执行分配范围内的任务；不自行扩大作者、Package、作品或页码范围。
- 复用共享原图缓存、Pixiv 元数据、双模型预测、词表和通用工具。
- 只写入自己的 `tasks/results/<task_id>/` 目录，以及自己的 claim 状态/进度字段。
- 遇到阻塞时记录具体原因和已完成进度，保持 blocked，不创建替代任务。
- 完成后提交产物、覆盖统计、验证证据和报告，再将 claim 标记为 completed。

Worker 不创建其他 claim，不改动其他任务记录，不为普通标注任务创建分支，不复制或重建共享基础设施。

## 3. 任务认领记录

每个任务一份 JSON：

- 认领目录：`tasks/claims/<task_id>.json`
- 结果目录：`tasks/results/<task_id>/`
- 模板：`tasks/templates/claim.template.json`
- Worker 提示词模板：`prompts/WORKER_TASK_PROMPT_TEMPLATE.md`

记录至少包含：

- `schema_version`、`task_id`
- `coordinator_session_id`、`worker_session_id`
- `operation`、`status`
- `tags`：命名空间化标签数组
- `scope`：作者、Package、作品、图片页及是否完整作者
- `inputs`：粗标 run_id、词表版本、数据契约版本、基线 commit 和 Manifest 哈希
- `conflict_keys`：协调会话根据 Manifest 展开的冲突资源键
- `output_path`、`expected_coverage`、`task_instructions`
- `created_at`、`updated_at`、`lease_expires_at`
- `events`：状态变更、阻塞、续期、完成与重分配的简短审计记录

### 3.1 标签约定

标签保存在 JSON 的 `tags` 数组，不要求为每个作者或 Package 创建 GitHub Issue Label。

建议使用以下命名空间：

- `author:<author_id>`
- `package:<package_id>`
- `work:<work_id>`
- `operation:gpt-refine`、`operation:quark-retrieve`、`operation:author-batch`
- `schema:v1.2`
- `source:<run_id>`
- `vocab:<vocab_version>`
- `status:claimed`、`status:running` 等

标签是可检索索引；真正的范围以 `scope` 和 `conflict_keys` 为准，不允许只靠标签字符串判断冲突。每份 claim 必须恰好包含一个与 `status` 字段一致的 `status:<value>` 标签；状态更新时同步替换该标签。

### 3.2 范围表达

使用明确的机器可读字段，不用含糊的自然语言范围：

```json
{
  "scope": {
    "author_ids": [33333],
    "package_ids": ["33333-c4d6abb5ce67-0001"],
    "work_ids": [],
    "pages": [],
    "complete_author": true,
    "needs_retrieval": true
  }
}
```

- 完整作者任务必须列出该作者所有相关 Package，并将 `complete_author` 设为 true。
- 单作品任务使用 `work_ids`；单页任务使用 `pages: [{"work_id": 123, "page": 0}]`。
- `pages` 页码从 0 开始，唯一身份为 `(work_id, page)`。
- `needs_retrieval` 仅在本任务需要实际取回尚未缓存的 Package 时为 true。
- `expected_coverage` 用简明文字记录预期作品数、静态页数和资产类型；以 Manifest 展开结果为准。
- `task_instructions` 记录本次任务的特定检查重点，不能覆盖全局规范或扩大 scope。
- Ugoira 是独立资产，必须在 scope 中显式列出，不能悄悄算作静态图片页。

## 4. 冲突检测

Coordinator 在创建 claim 前，必须检查所有状态为 `claimed`、`running` 或 `blocked` 的任务。

冲突资源键使用明确前缀：

- `image:<work_id>:<page>`：对图片页进行精标、修订或其他互斥写入。
- `package:<package_id>`：正在取回或重建同一个 Package。
- `infra:<resource>`：正在修改同一共享基础设施资源。

规则：

1. 相同图片页的 GPT 精标任务互斥。
2. 相同 Package 的取回任务互斥；已有完整缓存或已完成的取回任务应复用，不重新下载。
3. 完整作者任务必须从 Manifest 展开为该作者全部图片页键；如果同时需要取回，也加入全部 Package 键。因此它会与任何重叠的子任务冲突。
4. 部分作者任务可以并行，但必须证明图片页和写入资源不重叠。
5. 只读共享输入（Pixiv JSON、已发布粗标、词表）不构成冲突。
6. 仅当两个任务的互斥资源键相交，或完整作者范围覆盖另一个任务时，才拒绝新认领。不能仅因为作者相同就禁止不同作品的安全并行。
7. blocked 任务仍保留范围，除非 Coordinator 明确释放或重新分配；不能因暂时受阻就自动视为无人负责。

Coordinator 按操作类型展开资源键：
- `author_batch`：全部目标页的 `image:<work_id>:<page>`，并在需要取回时加入 `package:<package_id>`。
- `gpt_refine` / `coarse_tagging`：所有目标页的 `image:<work_id>:<page>`。
- `quark_retrieve`：目标 Package 的 `package:<package_id>`。
- `vocab_sync`：`vocab:<词表目标>`。
- `infrastructure`：每个被修改的共享资源使用 `infra:<资源路径或名称>`。

Coordinator 通过 GitHub Contents API 列出 `tasks/claims/` 目录并读取有效 claim；只把 `claimed`、`running`、`blocked` 视为占用范围。已完成任务可作为缓存/结果来源，不阻止后续任务复用。失败任务可能留下部分产物，重新分配前必须先检查并记录续作/重试关系。冲突键必须根据当前 `metadata/package-manifest.jsonl` 展开并写入 claim。若 Manifest 不足以证明范围完整，先停止认领并解决元数据问题。

## 5. 状态与租约

允许状态：

- `claimed`：已登记，尚未开始。
- `running`：正在执行。
- `blocked`：遇到明确阻塞，保留认领范围。
- `completed`：产物、报告和验证证据已提交。
- `failed`：任务执行失败，记录原因和已完成进度。
- `released`：主动取消或释放范围，可由其他任务接手。

Worker 定期更新 `updated_at` / `lease_expires_at`，并追加简短事件。租约过期只触发 Coordinator 检查，不自动释放或重分配，避免仍在执行的会话与新会话重复工作。重分配必须留下旧负责人、原因和新负责人记录。

## 6. 提示词生成与分配流程

Coordinator 使用固定模板生成 Worker 提示词，而不是每次手工重新撰写完整项目背景：

1. 选择任务范围并读取 Manifest、Catalog、粗标运行清单。
2. 检查有效 claim 和已完成结果，展开图片页/Package 冲突键。
3. 创建并提交 claim JSON；提交成功后才算认领成功。
4. 将 task_id、claim 路径、Worker session ID、scope、输入版本、输出目录和具体验收要求填入 `prompts/WORKER_TASK_PROMPT_TEMPLATE.md`；可用 `python scripts/render_worker_prompt.py --claim tasks/claims/<task_id>.json` 自动生成完整提示词。
5. 将生成的完整提示词交给执行会话。
6. Worker 按 claim 执行并提交结果。
7. Coordinator 验收、更新状态，完成后再分配下一批。

如果 claim 文件提交失败、冲突检查不完整或输入版本发生变化，不得让 Worker 先行开工。Worker 发现 claim 不存在或已释放时必须停止。

## 7. 共享基础设施与分支策略

共享基础设施包括原始元数据、Catalog、Package Manifest、已发布双模型粗标、Danbooru 离线词表、夸克 CLI/取回工具、Artifact 中转规范及确定性校验工具。

- 共享输入默认只读；下载缓存按 Package ID 和哈希复用。
- 不为每个 GPT 会话复制一套工作流、工具、词表或模型。
- 公开图片 Artifact 默认使用普通 GitHub Artifact 和 SHA-256 完整性校验，不强制使用 RSA/AES 文件加密；私密数据或明确的保密场景另行评估。
- 普通任务直接在 main 的唯一 claim/result 路径提交，不创建临时任务分支。
- 共享脚本、Actions、schema 或基础设施的变更，才使用功能分支/PR；由 Coordinator 统一安排，避免 Worker 擅自修改共享入口。
- 多个 Worker 同时提交不同路径时，如遇 Git 更新冲突，重新读取 main 最新状态并重试；禁止 force-push 或覆盖其他任务提交。

## 8. 结果与验收

每个任务写入自己的 `tasks/results/<task_id>/`，至少包含：

- `task.json`：最终输入版本、scope、覆盖统计、结果文件清单。
- `report.md`：执行过程、实际证据、失败/未决、验收结论。
- 校订 JSONL、规范化结果、中文检索数据和必要审计文件。

完成状态必须由 Coordinator 根据证据确认。认领 51 页但只处理 49 页，不得标记为完整完成；缺失页必须显式列出。模拟测试、Action 成功和真实图片取回/视觉检查必须分别记录。

## 9. 第一阶段范围

第一阶段先使用简单的 GitHub 文件记录和单一 Coordinator，不增加数据库、常驻服务或额外模型：

- Coordinator 通过 GitHub Contents API 列出 `tasks/claims/` 目录，读取并检查有效记录；创建新任务时通过 Contents API 新建唯一 claim 文件。
- Coordinator 通过 GitHub Contents API 创建/更新 claim 文件。
- Worker 只更新自己的 claim 状态/进度字段和结果目录，不修改 task_id、scope、conflict_keys、输入版本或输出路径。
- 提示词由固定模板生成。
- 当任务量或并发协调需求确实增长时，再考虑自动化冲突检查 Action；当前不额外建设 `task-claim.yml`，避免为单协调会话引入多余服务。

本规范不改变 Pixiv 原始数据、已有粗标和已完成标注结果。
