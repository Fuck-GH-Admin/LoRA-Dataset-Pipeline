# Worker 组合操作与恢复

本页是可自主选用的工具说明，不是固定执行脚本。原有单项 CLI、Artifact 验证和缓存原生图片入口仍然有效。所有命令以实际 round、session、slot、task、epoch 和 job ID 为准。通过已经连接的隧道按原预演及批准协议运行；不得为同一个尚未确认的操作创建替代任务身份。

## 可选组合接口

入口：python3 scripts/worker_v2_cli.py。使用已配置 Pillow 的解释器执行需要缓存图像校验的命令。以下大写字段均为占位符，不能原样执行。服务器部署源码应当来自 main；以实际 git rev-parse HEAD 和 --help 为准。

| 命令 | 能力 |
|---|---|
| prepare-next --round ROUND --session SESSION --slot SLOT --source server-cache | 认领或重放一项，恢复页键、读取计划/输入、独立核验缓存资源并返回当前状态。 |
| prepare-task --round ROUND --task TASK --session SESSION --epoch EPOCH | 恢复已拥有任务，不另行认领。 |
| save-page --round ROUND --task TASK --session SESSION --epoch EPOCH | 从 stdin 保存新记录，可加 --view-job JOB 回收对应原生视图，可加 --submit 完成提交。 |
| finish-current --round ROUND --task TASK --session SESSION --epoch EPOCH | 提交或确认当前任务已提交，回收指定视图并归档当前 slot；**不会领取下一项**。已提交时可用 --submitted，不读取 stdin。 |
| finish-next --round ROUND --task TASK --session SESSION --epoch EPOCH --next-slot SLOT --source server-cache | 旧版兼容组合：提交、归档，然后领取并准备下一 slot。新 Worker 正常循环不要使用它。 |

prepare-next 与旧版兼容 finish-next 的 --source 可选 server-cache、artifact、any，应与实际客户端能力一致。finish-current 不接收资源来源参数，因为它只处理当前已拥有的任务。只有全部包均为 server_cache 的任务才在组合入口内执行服务器独立核验；Artifact 或混合任务返回 needs_client_verification，继续既有真实资源取回、验证、resource-verified 流程。已有当前 epoch 的独立验证凭据时不会重复验证或回退标注阶段。对大量输入可加 --no-inputs，再用 inputs --work WORK 按作品读取。它不免除阅读实际 metadata 和双模型原始结果的职责。

组合入口返回一个 JSON 对象。外层 status=ok 指本次组合调用成功；result.status、result.next_action 与 before/after 是业务状态，不等于整个会话完成。result.claim 提供当前身份，result.resume 提供已保存和剩余页键，result.plan 是资源计划，result.inputs 是实际粗标及元数据，result.verification 是验证回执。只有 actual claim.reason=no_claimable_task 才是空池终态；finish-next 的下一项回执位于 result.next.claim。finish-current 的 result.next_action=claim_next 表示当前任务已归档、当前会话没有预领下一项；这不是空池终态。旧单项命令的返回结构不变。

## 保存、归档与原图证据

观察图片仍使用既有 worker_cache_chat.py view 和 MCP image_output；不能用渲染、回收、资源哈希或模拟结果代替模型真实观察。遇到明确的安全检查拒绝，遵从结果，不更换路径获取同一被拒图像。

save-page 的 stdin 和原 checkpoint 相同：对象含 records 数组，每项是原有 refined、normalized、search_zh 三记录。只提交真实已观察的新增记录。需要最终提交时带实际 report；已有全部检查点则 records 可为空。最后一页可直接用 finish-current 保存并提交，不必再重传旧页；它只归档当前任务，不会预领下一项。可重复提供 --view-job 进行已交付图像的精确回收，也可单独及时 ack-view，尤其在磁盘压力下。不要等待整份任务结束才释放所有临时图片。

正常连续执行使用 finish-current：它按保存/确认提交、视图回收（若指定）、原 GitHub 归档校验及确认的顺序执行，然后返回 next_action=claim_next。Worker 应在自己准备好观察下一项时，再单独调用 prepare-next --slot NEXT_SLOT。这样即使模型在当前任务归档后结束，也不会把下一项锁在无人持有的会话里。

finish-next 保留给已经开始的旧版会话及明确需要一次性完成“归档+预领”的恢复流程；不要把它作为新 Worker 的常规循环接口。跨 SQLite 与 GitHub 的过程不是一个全局事务。若当前作者尚有其他未提交分任务，archive 返回 submitted_waiting_for_full_author，表示当前 slot 的归档责任已确认；真实作者级归档仍要求全覆盖及远端读回验证。

失败时返回非零退出码和 status=partial_error，steps 给出已完成步骤/错误阶段，after 是当前会话状态。部分业务步骤可能已经提交成功。先检查原 Job 的完整结果以及 session-state，再选择：
- 领取成功但准备失败：使用原 slot 的 prepare-next 或原身份的 prepare-task。
- 保存成功但回收失败：重放原 save-page 或按原 view job 单独回收。
- 已提交但归档失败：用同一 task/epoch 的 finish-current --submitted 重试；旧版会话若已经预领下一项，则沿用原 task/epoch/next-slot 的 finish-next --submitted。不得盲目创建重复的 GitHub 写请求。
- 已归档但尚未领取下一项：按原 session-state 的 slot 计算下一 slot，再调用 prepare-next；不要创建新 session。
- 旧版流程已归档且下一项已领取：按 after 中实际 slot/task/epoch 恢复下一项；不要重新领取另一项来掩盖状态。
- 被接管或租约失效：停止旧 epoch 写入，按已有释放/接管机制恢复。

会话停止、局部释放、人工复核及 Artifact 路径继续遵循角色契约；组合入口不改变这些状态机规则。

## 批量词表与轻量恢复

现有词表支持 python3 scripts/vocab/query.py --db /srv/lora-dataset-pipeline/vocab/danbooru-vocab.sqlite resolve TAG1 TAG2 ...。一次查询所需候选，保留别名、类别和未知词信息；最终规范化仍由 Worker 检查点的固定词表校验。resume --keys-only 可以只恢复页键与状态，必要时再读取完整记录。

## 性能与中断定位

只读入口：

    python3 scripts/worker_performance.py --round ROUND --session SESSION --summary
    python3 scripts/session_audit.py --round ROUND --session SESSION

session_audit 默认把 30 分钟没有任何 Worker 审计活动、但租约仍有效的任务标记为 stale_*，并报告 inactive_seconds。可用 --stale-after-seconds 调整阈值。stale 只是失联风险提示，不证明模型已经停止，也不会释放或接管租约；实际接管仍遵循租约到期和 epoch fencing。

省略 --summary 可取得逐操作、逐隧道 Job 的记录。新组合操作持久化 started/finished 尝试回执、步骤耗时、状态变化及错误类型，不保存标注文本或原始输入。无 finished 回执表示尚无完成证据，可能仍在执行，不能直接判定客户端死机。可同时用 session_audit.py 及原 Job 状态核对。性能报告只关联保留的、命令中明确包含 round/session 的 Worker CLI Job；未记录的工具往返、真实看图时间和模型推理不能由服务器推断。

## 统一文本 Job 收集器

scripts/worker_job_collector.mjs 是经过回归测试的可选客户端库，适用于能加载受信任本地 ES module、并能调用已连接 MCP 工具的编排环境。它不是一个新的 MCP 服务端工具，不执行 shell、不重新提交 Job、不替代原生 image_output。不能加载模块的聊天客户端继续使用 SESSION_TOOL_HANDOFF.md 的原有调用方法。不要为使用库而另行安装运行环境或绕过工具限制。

向 collectJob 传入原 jobId 和 adapter（status、read、pause）。status/read 分别绑定当前会话的 job_status/read_output；unwrapTool 用于正常 JSON 工具封套。expectedDigest 可传预演的 sha256。若调用环境提供可信 SHA-256 函数，adapter.digest 可验证分段哈希。仅对明确的瞬时传输错误通过 adapter.retryable 返回 true；权限、安全检查及业务错误不自动重试。

返回 pending 表示尚未终结；needs_more_output 或 read_error 提供已验证分段 cursor，允许调用者在获准的情况下按相同 job ID、原 offset 继续收集。cursor 含真实输出，只能保存在当前授权会话的私有工作区，不能提交仓库。没有持久私有文件的客户端可在后续调用重新读取原 Job，不重新执行。collected 且 ok=true 仅表示命令成功并完整读取，仍要检查 JSON 业务回执。所有 stdout/stderr 按字节完整重组后才解码 UTF-8。

本库只用于小型文本/JSON 回执；大 ZIP 继续使用原独立接收器，图片继续调用原生图片工具。不能把二进制图像变成文本绕过原生图像交付。


## V3 恢复入口与简洁标注

`resume-session --round ROUND --session SESSION --source server-cache --compact`
根据持久化状态选择首次认领、当前租约恢复、未归档提交补归档、归档/允许续领的释放后的下一项，或者已持久化的空池终态。默认仍返回真实资源计划及输入；`--no-inputs` 仅适用于随后用 inputs 读取所需的真实输入，不得省略观察。已有租约过期或被接管时返回 interrupted，不复用旧 epoch 写入。恢复入口不启动下一项于同一次归档调用。每次操作的 result.next_action 是本次业务动作，continuation 供恢复下一次调用。

`save-page`、`finish-current` 以及 `validate-page` 兼容旧 records 输入；新 pages 输入只要求每页六个字段：
`work_id`、`page`、`image_sha256`、`refined`、`normalized_tags`、`search_tags_zh`。
refined 是原有语义字段对象，包括 caption、caption_zh、characters、watermark 和其他真实标注字段；由调用者提供实际观察结果。服务器填入 author_id、schema_version、vocabulary_version、source_run_id 等确定性身份，已提供的冲突值一律拒绝。image_sha256 必须是调用者从实际观察原图得到的匹配 SHA，而非由程序假装观察。最终提交时 report 可提供；仅 pages 格式省略 report 时生成确定性任务覆盖说明，不生成视觉结论。旧 records 保持严格 report 及原契约。

`validate-page --round ROUND --session SESSION --task TASK --epoch EPOCH [--submit]` 使用同一验证器，检查真实契约、角色引用、词表、原图 SHA、重复页、提交覆盖及保存冲突；不写业务输出、不更新租约。正常无需先额外调用一次 validate-page，直接 save-page/finish-current 同样校验。故障后可按返回的具体错误修正再提交。

## 页级轻量入口（缓存路径）

优先参考 [Worker Page SDK 1.0](WORKER_PAGE_SDK.md)。它在旧协议上封装当前页资料、
实际原生视图回执、逐页上传和自动归档，非最后一页的回执直接包含同任务下一页。
旧 CLI、Artifact 路径、人工复核和原有标注契约保持不变。
