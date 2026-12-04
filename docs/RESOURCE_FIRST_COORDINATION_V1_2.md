# Resource-First 多会话协调规范 V1.3

本文件保留原路径，替代 V1.2 中所有固定轮次、作者清单和 Worker 数量的旧启动规则。V1.2 图片级标注数据契约不变。Round 01—03 已作废；Git 历史仅供审计。以 main 当前文件和真实运行证据为准。

## 1. 角色和两阶段运行

- 维护会话只负责机制、规范、代码、环境重置与两套提示词；不执行 Coordinator 或 Worker 的生产任务。
- Coordinator：计划本轮、统一准备资源、实际验证、发布任务、处理阻塞和恢复、验收结果。不认领任务、不替 Worker 进行视觉精标、不启动 Worker。
- Worker：只认领一项当前轮次已就绪的单作者任务，下载 Coordinator 已验证的 GitHub Artifact，真实看图、精标、检查点和提交。不调用夸克、不进 FIFO、不触发取回或共享资源工作流，不做 Coordinator 的任务。
- 用户先启动一个 Coordinator；得到完整资源和发布证据后再启动相同提示词的 Worker。会话不是常驻进程，轮次之间不存在自动唤醒；禁止以空等、忙循环或口头承诺代替实际执行。Action 未结束时由 Coordinator 留下运行 ID 和持久化进度，下次唤醒后接续。

## 2. 唯一当前轮次入口及重置隔离

`tasks/registry/current-round.json` 是当前轮次的唯一入口。维护重置后 status=idle，round_id、coordinator_session_id、plan_path、readiness_path 均为 null；不预填任务，不沿用旧轮次。只有 Coordinator 可通过当前 blob SHA CAS 从 idle/closed 开始新轮次，或经用户授权接续现有轮次。不得让两个 Coordinator 同时发布同一轮次。

轮次 ID 采用从未使用过的小写 ASCII 字母、数字、连字符组成的唯一标识（例如 round-YYYYMMDD-序号）；所有任务 ID 均以该 ID 加连字符为前缀，不复用旧 task_id、request_id 或结果路径。指针状态 idle → preparing → ready_for_workers → closed。资源失败时保持 preparing，写明实际阻塞；不可发布 ready。计划路径为 tasks/rounds/<round_id>-plan.json，资源记录为 tasks/rounds/<round_id>-resource-readiness.json；计划字段 round 必须等于 round_id，包含 manifest_sha256、固定输入版本、目标/实际 worker_count、选定完整作者/作品范围、tasks（含 task_id）、覆盖计数和 status。

Worker 只接受指针指定的 ready_for_workers 轮次和 plan 中登记的任务；忽略任何旧轮次文件。每次写 heartbeat、结果、检查点、claim 之前重新确认当前轮次、任务仍存在、reservation、不可变范围和本 session 的锁/owner。失去所有权或轮次被重置立即停止写入，不重建旧 claim、lock、plan 或结果目录。此机制是协作协议，不是对旧会话的远程强制终止；维护重置时旧会话仍须停止，异常写入不得纳入新轮次。

## 3. 作者一致性与并发目标

- 以当前完整 Manifest、Catalog、Pixiv JSON 与双模型粗标清单选择真实作者范围。优先完整作者且任务体量合理，覆盖人物、风景、建筑、多人/多页等不同内容。
- 每个 Worker 的 scope.author_ids 恰好一个作者。作者静态图片约 60 页以内（含接近该数量）由一个 Worker 负责完整静态作者范围；不得为凑数拆成少量页，不因 Package 数量拆分。
- 作者明显超过约 60 页时，才允许按完整作品分配同一作者给多个 Worker，尽量接近合理体量，不能拆开一件作品；单件作品超过 60 页仍由一人负责。作品跨 Package 时必须包含全部关联 Package 和全部页。共享 Package 为只读输入，可以由多 Worker 同时读取，但 Worker 只标注自己的 page keys。complete_author=true 仅用于完整作者静态范围；拆分任务为 false。
- 本次干净重跑的用户目标为 25 个 Worker（用户以后可改变目标）。Coordinator 扩大作者选择以达到目标，而不是缩小旧批次或把小作者硬拆。每项任务只对应一个 Worker；不能无声地把 25 降为 8。若确实无法按作者规则和资源条件发布目标数量，报告实际可行数量与阻塞，保持未就绪；用户另行决定是否改变目标。不得预先锁定任何历史作者或页数。
- 普通视觉批次不混入 Ugoira、传输诊断、R18/R18G；R18 和 R18G 原始分级分别保留和统计，作为独立筛选范围，不与普通批次混用。涉及公开中转的内容必须符合授权和公开素材边界。预检发现不适合普通批次的工作，选择其他完整作者/任务，不绕过 gate。
- 任务范围由 page keys、work_ids、package_ids、作者 ID 表达；页面互斥键仅 image:<work_id>:<page>。全轮选定作者范围必须精确覆盖，无遗漏、无重复。不得把完整作者标成已完成而实际只标了抽样页。

## 4. Coordinator：先资源后发布

1. 核对当前轮次指针及旧运行/锁/任务，固定真实输入版本：Manifest 文件 SHA-256、base commit、已有双模型 run、固定 Danbooru 版本、数据契约 V1.2。只在用户授权重置时废弃旧成果；以后正常批次保留已验收成果、排除已完成页，不能每轮重置全部。
2. 生成本轮计划和 draft claims，核对作者、完整作品、scope 与全轮 page key 覆盖。使用 tasks/templates/claim.template.json 和 tasks/schemas/claim.schema.json。新任务 output_path=tasks/results/<task_id>/，needs_retrieval=false，asset_types=["image_zip"]，owner 为 null，标签只有一个 status:draft。
3. 新建 tasks/rounds/<round_id>-preflight-request.json（内容含 plan_path），使用 Shared round input preflight Action；检查真实 report status、每任务固定元数据、raw.jsonl、Manifest 子集、范围和双模型覆盖；不能把 Action 绿勾当成预检通过。验证 Danbooru 离线快照的发布版本、压缩文件/SQLite SHA、可查询性；必要时用 shared-vocab-cache 工作流生成共享 Artifact。记录共享输入及词表 Artifact ID/run/大小/过期时间/校验结果。成功粗标不重跑。
4. 所有取回由 Coordinator 统一执行，见 SHARED_PACKAGE_RETRIEVAL.md。FIFO active/waiting 必须为空；先查有效缓存/旧 Artifact，只有当前轮实际下载、恢复、校验且仍有效才能登记复用。去重缺失 Package，按取回能力生成不可变请求；普通聚合 Artifact 实际不得超过当前连接器单文件物化限制（已知 100 MB），保守按原始卷模式取回大包。一次矩阵不超过 256 个 job；同一轮取回请求串行，失败只重试失败 Package/原始卷，避免重复下载。使用已验证恢复脚本、检查所有图片可解码、归档 SHA-256、ZIP CRC、页路径/页数/提取文件哈希；记录证据。读取 schema 并用 CAS 更新 package-cache。
5. 验证本轮所有依赖、Artifact 到期时间、draft 范围、预检与覆盖均通过后，通过 active-scope-index 最新 SHA CAS 为所有任务预留精确 page keys；冲突重读重验，不能覆盖。将 claims 改成 queued、同步状态标签；写 plan 与 readiness 记录，最后 CAS 切换 current-round.json 为 ready_for_workers。指针切换之前即使某些 claim 已 queued 也不可认领。失败保持 preparing，接续时补齐或回滚孤立 reservation。
6. 报告真实 worker_count、作者/作品/图片页/Package 数、覆盖缺失/重复数、每任务规模、Artifact 与验证证据、过期时间。只有全部通过才通知用户开启目标数量 Worker。不得自行启动 Worker。不要每页让用户确认；用户只负责启动会话与最终验收。

## 5. Worker：认领、所有权与恢复

- 读取当前轮次指针、plan、readiness、claims、active-scope-index 和 package-cache；只有 ready_for_workers、queued 或 ready_to_resume、单作者、无 owner、匹配 reservation/plan、资源仍有效时才考虑任务。候选排序 priority 降序、created_at 升序、task_id 字典序。无可领取任务直接结束并报告，不等待、不自创。
- 先通过 GitHub create-file（不传 SHA）创建 tasks/claim-locks/<task_id>.json，含 schema_version、task_id、owner_session_id（每会话唯一）、created_at、claim_sha_before_lock、精确 page_keys。唯一文件路径竞争；失败且锁已存在时跳过，不改他人锁/claim。成功后重读当前指针、claim、范围和锁；仍可认领且未被占用时使用当前 claim SHA CAS 填写 owner、worker_declaration、claimed_at、last_activity_at、lease_expires_at、updated_at、claim_lock_path、claimed 事件及 status:claimed。事件必须含 at/event/by/note。SHA conflict 只在再次核实锁仍归自己且 claim 未被占用时重试；不得抢锁。
- 认领后只处理该任务。先检查 checkpoint 和已提交结果，再下载已准备的 Artifact 并对照固定 Manifest 验证恢复；由已有 preflight Artifact 读取精确任务的原始 JSON、raw.jsonl、Manifest 子集，由固定 Danbooru Artifact 验证词表。若原图不可得、校验失败、资源失效或不能真实观察：记录 blocked 原因并保留进度，报告 Coordinator；不伪造看图，不自己调用取回。锁保留至 Coordinator 处理。
- running 时每 30 分钟内写一次真实 heartbeat，更新 last_activity_at 与 lease_expires_at=最后有效活动+3h；checkpoint/result commit 同步刷新活动时间。工具运行或聊天结束不等于后台 heartbeat。
- 每完成一件作品或最多五页，以独立结果目录增量提交并写 checkpoint：task_id、session、版本、已完成/剩余 page keys、输出路径、已验证 Artifact 信息和未决项。先提交结果及 checkpoint，再更新 claim。恢复时核对文件覆盖和版本，不能重做已完成页。
- 自愿暂停：保存检查点，CAS 改 ready_to_resume、清空 worker_session_id/lease/claim_lock_path，记录 yield 事件、同步标签，然后仅删除自己拥有的锁；保留 reservation 和已有输出。不要因轮次结束而假称完成。
- 失联：只有 Coordinator 在连续三小时没有有效 heartbeat/checkpoint/result commit 且核查 Git 历史无更晚写入时才判定超时，标为 failed（failure_reason=worker_timeout_no_heartbeat_3h），清空 owner/lease/claim_lock_path，保留 claimed_at、checkpoint、结果及 reservation，删除匹配旧 owner 的锁；检查后显式改 ready_to_resume。认领中断产生孤立锁也由 Coordinator 核查，不能由 Worker 抢锁。submitted 不按运行超时处理。
- submitted 后保留锁和 reservation，Worker 不自行 completed；Coordinator 验收通过后先将 claim 改 completed 再释放 reservation 与锁。取消、显式重派、解除 blocked 同样检查所有权并保持顺序。全部任务终态且已验收后才关闭轮次；未完成任务继续恢复，不擅自删成果。

## 6. 标注质量与交付

遵守 TAGGING_AND_VOCAB_PIPELINE_SPEC_V1.md 的 V1.2 数据契约。先读每件作品原始 Pixiv JSON（Tags、标题、简介），再逐页看真实图像，关联现有 PixAI v1/Camie v2 预测与图像 SHA；保留正确候选，纠错补漏消歧，主体服从画面，不默认人物主导风景，不跨页传播。角色身份通过独立 characters 字典、证据、规范 Character/相关 Copyright 及 Caption [key|称呼] 显式映射；不编造身份。固定词表做真实规范名/类别/别名查询，记录 unresolved 及原因。英文 Danbooru 标签、英文 Caption、中文 Caption、独立中文检索标签；中文不混入英文训练标签。Caption 不设字数限制，主次与空间、构图、光色等真实可见信息充分且自然。不得增加常规打标模型、重复成功粗标、用脚本代替视觉判断。

watermark 仅在每页 refined 记录中使用对象 {"present":false,"note":null} 或 {"present":true,"note":"简述明显大水印位置和遮挡影响"}。小签名、小 Logo、作者落款均不算。不单独建文件、轮次或专项验收，不写入标签/Caption，不修改原图。

每任务至少提交 task.json（范围、版本、恢复证据）、refined.jsonl、normalized.jsonl（词表审计）、search_zh.jsonl、checkpoint.json、report.md（覆盖、实际看图证据、未决、抽样、机械检查）。一页一条，page keys 精确覆盖，无重复，SHA 匹配，身份引用无悬空，中英文信息一致；数据结构和词表机械检查不可代替语义校订。无法完成的页面明确记录，不冒充完整成果。只有全部要求完成后改 submitted 并填写 result_commit/report_path。

## 7. 分支及现状

普通数据任务只在 main 独立任务目录提交；历史分支、试点和旧 Artifact 不参与调度。维护代码修改与普通任务隔离，不允许 Worker 改基础设施、共享输入或他人结果。不存原图、凭证、敏感数据到 Git 历史。物理残留说明见 BRANCH_RETIREMENT_20261204.md。新轮真实多 Worker 并发、实际视觉精标与最终导出仍需验收；维护代码测试通过不等于生产验收。

两份唯一入口：prompts/COORDINATOR_SESSION_PROMPT.md 和 prompts/WORKER_SESSION_PROMPT.md。所有 Worker 使用完全相同的提示词，不需要用户指定 task_id。
