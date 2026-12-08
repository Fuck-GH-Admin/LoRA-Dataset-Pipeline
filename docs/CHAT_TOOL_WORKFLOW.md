# 在聊天会话中运行 Coordinator 与 Worker

聊天客户端负责调用连接器并阅读其返回的 JSON 和图片。服务器可以在 Bash-MCP-Tunnel 的命令作业里运行 Python。Worker 按实际可用的取回和看图能力选择领取来源。客户端不提供 Shell、文件挂载或 Pillow 时，已在服务器上的完整小包仍可使用下述流程。

## 执行服务器命令

在本会话的当前工具目录中查找 Bash-MCP-Tunnel 的 `preview_command`、`execute_plan`、`job_status`、`read_output` 及 `image_output`。在代码模式中按连接器和操作名查找这几项；聊天直接提供连接器时可逐项调用。连接器前缀与命名形式可能随客户端而变，以本会话展示的操作为准。

每条命令使用服务器 cwd `/srv/lora-dataset-pipeline/source`，先预览并审阅该次返回的完整命令和目录，再用原 `plan_id`、`sha256`、`confirm=true` 和审阅说明执行。记录 job ID。同一操作响应丢失时查询原 job，只有新操作才创建新预览。JSON 回执用 `read_output`，按 `next_offset` 读到 `eof=true`。作业已有非零退出码时读 stderr 并结合当前任务定位故障。

直接运行角色提示词中的真实 `state`、`session-state` 或恢复命令。能列出工具时即可用于当前任务，没有必要先准备测试 ZIP、创建测试租约或发起合成图片测试。遇到明确的安全检查拒绝，停止该操作并按角色提示词记录受影响范围，保留其余可以完成的工作。

## 缓存 Worker 的原图核验与观察

使用 Worker 提示词中的 `--source server-cache` 认领或恢复缓存任务。下列大写字段替换为刚获得的实际值。先运行 `resume --keys-only` 和 `inputs`，需要控制每次输出时用 `inputs --work WORK`。从作品元数据、两份粗标行、页键和已有检查点恢复上下文。

1. 让本 Worker 的独立校验进程在现有服务器上读取整份任务的原始包。

       /opt/ppt-slide-extract/venv/bin/python3 scripts/worker_cache_chat.py verify --round ROUND --task TASK --session SESSION --epoch EPOCH

   等到退出码为 0，核对 `status=resource_verified`、`task_id`、`epoch`、`scope_pages` 和 `verification_method=worker_server_cache`。程序核对原始 ZIP 长度与 SHA、各卷长度与 SHA、ZIP CRC、Manifest 页集合、每页 SHA、尺寸及实际解码，形成当前租约的证据并用标准 Worker 验收。这条路径的 ZIP 始终保存在服务器，客户端随后接收具体页的真实图像。

2. 按未完成页键运行以下单条命令。独立建一个作业，保留命令、空格、参数顺序、解释器、cwd 及空 stdin，使该作业可以回收。记下视图 job ID。

       /opt/ppt-slide-extract/venv/bin/python3 scripts/worker_cache_chat.py view --round ROUND --task TASK --session SESSION --epoch EPOCH --work WORK --page PAGE --temporary-output

   确认该 job 已完成、退出码为 0，调用 Bash-MCP-Tunnel 的 **image_output(job_id)**。直接工具调用会返回原生图片；在代码模式下，将结果中的 image 内容通过会话提供的图像输出函数交给模型查看。只有实际看到该页才作视觉精标。任务范围、原包和页哈希均在服务器核验，Worker 的输出记录引用原图 SHA。该端点的 PNG/JPEG 上限为 1 MiB，能容纳的原 PNG/JPEG 按原字节呈现，大图提供等比例视图。若画面已成功显示，确需辨认小字、水印或人物细节，可以按原图坐标在上述命令的 `--temporary-output` 前追加 `--crop LEFT TOP RIGHT BOTTOM`。右、下边界不包含在裁切内。每个裁切也有独立的视图 job。

   带有 `ALL_TOOLS`、`tools`、`image` 的代码模式可直接使用以下片段。此前先核实 job 成功，替换 `JOB_ID`，按需使用实际工具前缀。

   ```javascript
   const op = ALL_TOOLS.find(t => t.name.endsWith("__image_output") && /bash.*tunnel/i.test(t.name));
   const result = await tools[op.name]({job_id: "JOB_ID"});
   const content = result.content ?? result.result?.content ?? [];
   const picture = content.find(item => item.type === "image");
   if (picture) image(picture);
   else text(content.filter(item => item.type === "text").map(item => item.text));
   ```

3. 原生图片交接完成后，按其 job ID 确认并回收本次临时图像输出；明确被拒绝且已记录的查看也可回收。只有成功看图才把该页计入观察台账。

       python3 scripts/worker_cache_chat.py ack-view --round ROUND --task TASK --session SESSION --epoch EPOCH --job JOB_ID

   核对 `status=view_output_released`。确认响应丢失可按原身份与 job 重放。回收保留原包、作业身份和审计记录。未收到原生图片时，原图的哈希、服务器成功渲染及临时输出回收均不能代替观察。若客户端明确拒绝该页的安全检查，不重试、转码、裁切或改走其他工具显示同一页，使用原有未完成释放或内容复核流程。

4. 用 Worker 原提示词的心跳、词表查询、检查点、提交和归档操作继续。观察结果和小型 JSON 可直接用隧道的标准输入提交，无须本地文件。若用 heredoc，选用不会出现在正文中的分隔符并给分隔符加单引号。按服务器实际回执恢复本会话和下一 slot。

## Actions 资源

可取得 GitHub Artifact 并运行客户端校验时，按角色提示词执行原有 Artifact 下载、整包或分卷校验。Coordinator 对照请求的 run 和 Artifact，处理批次内已经齐备的作者，持续跟踪其余请求。Worker 只领取自己具备完整取回、验证和逐页观察能力的资源组合。GitHub 响应中的挂载路径、下载链接或 Artifact 摘要须由能访问实际文件的运行环境处理。缓存原生看图入口只接受与当前 Worker 租约匹配的服务器小包。

## 异步隧道 Job 的完成条件

隧道执行是异步的。`execute_plan` 返回 `queued` 或 `running` 只表示 Job 已提交，不表示命令已经执行完成。必须保留原 `job_id`，对同一个 Job 反复调用 `job_status`，直到 `finished`、`failed` 或 `cancelled` 等终态。不得因收到 `queued`、`running` 或一次空输出而结束角色任务。

到达终态后，核对 `exit_code`、`error`、stdout/stderr 字节数；分别用 `read_output` 从 offset 0 读取 stdout 和 stderr，按各自的 `next_offset` 续读，直到 `eof=true`。`eof=false` 即使当前 `available_bytes=0` 也表示输出可能尚未齐备。不要为同一操作创建新 Job 来替代尚未结束的原 Job；响应丢失时先查询原 Job。

只有命令自身完成且返回内容被完整读取、业务回执满足验收条件，才算该步骤完成。命令失败时保留原错误与 Job ID，由 Agent 判断是否重试、恢复、释放当前任务或改走其他路径。GET 查询可由 Coordinator CLI 对已识别的瞬时 HTTP 错误执行有限重试；GitHub 写操作不做盲目自动重放，必须先核对远端是否已生效。
