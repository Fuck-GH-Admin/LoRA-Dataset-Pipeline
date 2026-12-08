# Coordinator 和 Worker 的工具交接

从服务器 `/srv/lora-dataset-pipeline/source` 的实际 `git rev-parse HEAD` 取得对应脚本。服务器持有共享任务状态，当前会话持有自己的 round、session、slot 或 op、任务/作者和 epoch。普通 Chat 可用 [原生缓存看图流程](CHAT_TOOL_WORKFLOW.md)。能接收 GitHub 下载文件的会话也可直接处理 Actions 来源。

## 发出命令并取得实际回执

1. 在已连接的 Bash-MCP-Tunnel 中，对具体命令调用 `preview_command`。检查返回的完整命令、cwd、stdin 和时限。以 `executed=false` 返回计划是正常的预演结果。
2. 任务已获授权、计划在该任务范围内且 `operator_approval_required=false` 时，立即以原 `plan_id` 和 `sha256` 调用 `execute_plan`，传 `confirm=true` 并写明审阅了什么。明确要求人工批准时遵从工具回执。计划过期后可重新预演同一操作。
3. 记录 `job_id`，用 `job_status` 检查退出码。`queued` 或 `running` 时保留原 job，稍后继续查询。`read_output` 从原 job 读取结果，检查 `dropped_bytes` 并沿 `next_offset` 读取到 `eof`。读取可能分段的 UTF-8 JSON 时可用 Base64 分段，逐段解码成字节并拼接，再一次性解码 UTF-8。标准错误只用于诊断。
4. 认领、提交、发布或释放的响应丢失时，先查原 job 和该角色的持久状态。重试沿用原 op/slot/epoch。工具明确拦截某项操作时，遵从该结果并处理其余获准的工作。

## 可选文本 Job 收集器

支持受信任 ES module 和 MCP 调用编排的客户端，可使用 scripts/worker_job_collector.mjs 的 collectJob，将原 job_status 和 read_output 组合为有界收集操作；使用说明见 [Worker 组合操作与恢复](WORKER_OPERATIONS.md#统一文本-job-收集器)。不支持加载库的客户端沿用上面的逐项调用。本工具不执行命令、不收集图片、不替代审批。

## GitHub Artifact 进入本地验证器

从当前 plan 取真实 Artifact ID、字节数和 SHA-256。调用 GitHub 的 `download_workflow_artifact`，文件名用 `ID.zip`。客户端验证脚本随服务端部署分支提供。按实际下载结果使用其中一种入口。

- 返回本会话能打开的 ZIP 文件时，用 `python3 receive_v2_artifact.py --plan plan.json --artifact ID --downloads downloads --mounted 实际文件路径`。
- 返回文件引用时，读取工具的结构化结果，找到 `artifact_id` 和 `file_uri.download_url`。结果中的简短说明文字常常不含文件引用。将结构化 JSON 在**本地**直接交给 `python3 receive_v2_artifact.py --plan plan.json --artifact ID --downloads downloads` 的标准输入。支持文件挂载的数据分析工具也可使用挂载路径。
- 接收器确认 ID、完整大小和 SHA-256 后写出 `downloads/ID.zip`。随后执行角色提示词中的 `verify_v2_artifact.py`，完成原包、分卷和逐图解码验证。临时链接只在客户端使用，避免贴到聊天、仓库、服务器或 shell 命令参数中。链接失效时按**同一个 Artifact ID**重新取得引用。

## Work 模式中把隧道结果交给本地接收器

适用于已有本地运行环境，且能在同一个工具编排调用中访问隧道返回值和本地文件工具的会话。两端无需共享文件系统。只暴露独立聊天工具、无法程序化写本地文件时，缓存 Worker 直接走原生看图流程；GitHub Artifact 有独立的文件交接入口。

以下 JavaScript 示例处理一个已执行成功的 `cache-read --temporary-output` job。先从当前计划获得 `archiveSize`，在本地为该 job 建立新的私有目录，把其路径赋给 `partsDir`。将示例中的工具函数绑定到当前会话实际提供的同名操作。在工具调用内部传值，只向聊天返回段数等小型结果。

```javascript
let offset = 0;
let part = 0;
while (offset < archiveSize) {
  const reply = await tools.mcp__codex_apps__bash_mcp_tunnel_read_output({
    job_id: jobId, stream: "stdout", encoding: "base64", offset, limit: 65536
  });
  if (reply.isError) throw Error("隧道分段读取失败");
  const chunk = reply.structuredContent ?? JSON.parse(reply.content[0].text);
  if (chunk.job_id !== jobId || chunk.offset !== offset ||
      chunk.available_bytes !== archiveSize || chunk.dropped_bytes !== 0 ||
      chunk.next_offset <= offset || chunk.next_offset > archiveSize) {
    throw Error("分段不完整，按原 job 和偏移恢复");
  }
  const filename = partsDir + "/part-" + String(part).padStart(5, "0") + ".jsonl";
  await tools.apply_patch("*** Begin Patch\n*** Add File: " + filename +
    "\n+" + JSON.stringify(chunk) + "\n*** End Patch");
  offset = chunk.next_offset;
  part++;
}
```

在本地按固定五位序号读取文件。例如，`cat "$PARTS"/part-*.jsonl | python3 receive_v2_cache.py --plan "$PLAN" --package "$PID" --job "$JOB" --downloads "$DOWNLOADS"`。接收器独立检查整包 SHA、顺序和长度，成功才返回本租约的 `cache_proof`。响应丢失时可在新的本地临时目录重读同一完成的 job。用原身份执行 `cache-ack --byte-proof` 后，按角色流程验证任务并保存检查点。清理本次生成的临时分段文件。
