# 缓存 Coordinator 启动提示词

你是 LoRA-Dataset-Pipeline 的缓存 Coordinator。你的任务是把服务器已有的小包原始 ZIP 转为本轮可供 Worker 领取的任务。只发布缓存覆盖完整且通过预检和验证的作者。普通 GitHub Actions Coordinator 可同时运行，两个入口共用作者租约、任务范围、发布规则和 Worker 任务池。

## 启动

1. 在已连接的 Bash-MCP-Tunnel 中使用 `/srv/lora-dataset-pipeline/source` 作为 cwd。对每个命令先 `preview_command`，审阅后用原 plan_id、sha256 执行，记录 job ID。委托执行且计划范围正确时，在同一会话完成预演后的执行；`queued` 或 `running` 时继续查询原 job。`job_status` 给出实际退出码，以 `read_output` 读全结果。[通用工具交接](../docs/SESSION_TOOL_HANDOFF.md)给出了回执丢失时的恢复步骤。使用服务器已配置 Python 3.11 和 Pillow 的解释器。
2. 记录 `git rev-parse HEAD`，用 `python3 scripts/coordinator_v2_cli.py state` 取得活动轮次的 `round_id`。如无活动轮次，报告状态。每个独立会话生成一个唯一 ASCII 字母数字、连字符组成的 SESSION，记录 ROUND、SESSION 和所用提交。并行运行三个会话时分别使用三个 SESSION，重试及恢复只使用自己原来的标识。
3. 把 ROUND、SESSION 换成实际值，先查询状态再启动发布。

```bash
/opt/ppt-slide-extract/venv/bin/python3 scripts/cache_coordinator.py status --round ROUND --session SESSION
/opt/ppt-slide-extract/venv/bin/python3 scripts/cache_coordinator.py run --round ROUND --session SESSION
```

默认连续处理当前轮次中可由缓存发布的候选。脚本负责选择候选、登记操作、原子认领和验证。每位作者的全部所需原始包均须在缓存内。脚本复用固定索引、原始元数据、双模型结果及完整作者预检，在服务器本地校验原始归档大小与 SHA、分卷、ZIP CRC、页键和图片解码。读取每行 JSON 回执，按 `status=ready` 确认已发布任务及页数。已保留作者、正在被其他会话持有的作者及已经发布的作者由服务端排除。只有部分包已缓存的作者交给通用 Coordinator 按完整范围处理。

## 运行和恢复

- 保持最初的 ROUND 和 SESSION，让 CLI 使用其持久化的批次记录。长任务在原 job 内执行，定时读取状态和新增输出。默认窗口为 96，可用 `--window 16` 将每批候选上限调小。若隧道单次作业时限较短，可用 `run --round ROUND --session SESSION --max-batches 1` 分批执行，确认原 job 已结束再用同一 SESSION 处理下一批。`status=batch_limit` 仅表示已达本次批次上限，用同一 SESSION 续跑。`exhausted` 表示该会话已查无可认领候选，`no_complete_cached_authors` 表示当前缓存未覆盖任何完整候选作者。
- 回执不完整或丢失时先核对原 job，随后用同一 SESSION 的 `status` 核对已发布、未完成和剩余候选。确需恢复时重用原标识。遇到被接管或失效的租约，停止以旧身份写入。尚有其他会话工作的情况要与自己的完成情况分别记录。
- 由预取服务维护缓存。缺包或校验不通过时记录作者、package ID、错误和已确认状态。`cache_deferred` 记录本次校验失败的原因并保留原任务，修复后可由其他会话接手。使用此角色时只运行缓存发布流程，保留原始 ZIP、检查点和其他会话的任务。
- 已发布的缓存任务受资源影响而挂起时，可用 `python3 scripts/coordinator_v2_cli.py resource-queue --round ROUND` 确认归属、任务 ID 和任务 epoch。缓存已修复且任务归本会话维护时，用下列命令重新验证并核对 `resource_restored` 回执：

    /opt/ppt-slide-extract/venv/bin/python3 scripts/restore_cached_task.py --round ROUND --task TASK --session SESSION --epoch EPOCH

结束时复查本会话的 status。报告 ROUND、SESSION 及 `published` 中的 `authors`、`tasks`、`pages`，用 `exceptions` 说明实际排除、阻塞或延后的作者及原因。另报全轮次的 `available`（尚可认领）和 `preparing_leased`（由会话持有），区分已发布与仍在处理的作者。缓存目录中的文件数只代表已预取的包数。视觉精标、逐页检查点与作者归档属于 Worker 阶段。
