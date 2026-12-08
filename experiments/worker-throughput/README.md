# Worker 吞吐量优化：两任务隔离对照实验（2026-12-09）

## 范围与证据口径

基线提交：dead3fd6ca06b7f75c2f2d39b9f499689b44732e（当时 GitHub main；读取了该角色当前 Worker 契约及现有 CLI）。实验分支独立 worktree，未修改部署 checkout、生产 SQLite、真实作者任务、原始资源、生产 GitHub 归档或主分支。

每组使用新建临时 SQLite、两个已经发布的合成作者任务（1 页和 2 页，共 3 页）、真实合成 PNG/ZIP、最小离线词表和本地 bare Git。Worker 的认领、真实 ZIP/图片哈希与解码校验、原生视图渲染、checkpoint、submit、archive、下一 slot 及空池终态使用当前生产代码函数。只将 Manifest、固定词表/缓存路径、生产 DB 防护常量、临时 spool 和 GitHub HTTP 传输替换成隔离测试环境；归档的 Git 对象、tree、commit、ref CAS 与文件回读在本地 Git 中实际执行。Coordinator 粗标输入为 fixture。模型观察以接收并核对合成图片字节模拟，不执行模型推理，不生成真实标注，也不上传测试标注到生产任务池。

基线保持真实历史中已有的 resume+plan+inputs+verify+heartbeat 合并操作，且默认每页已使用批量词表解析（不是刻意按每个 tag 拆 Job）。checkpoint 每页写入，随后 submit 以全部已存记录重传的场景作为对照；尚未确认历史 Worker 是否每次都重传全部记录。另设单词逐个查询的敏感性场景，不计入保守基线。

Job 数是 bench.py 内实际执行的**逻辑服务器调用分组**数量，不是 22 或 13 次真实 MCP 往返；整个实验运行在一个已经审阅的真实隧道 Job 内。image_output 另计 3 次模拟交付。local_ms 是分组内真实函数及本地 Git 操作时间，不含真实客户端、模型推理、真实 GitHub 网络、外层工具往返、完整测试进程初始化/fixture 构建及额外审计查询。request_bytes 只计显式标注/词表 JSON payload，response_bytes 计实际分组返回对象的序列化字节，不含命令参数、MCP 封套和独立 image_output 字节。

## 结果

| 场景 | Job 数 | 图像交付 | 相对基线减少 | 本地操作 ms | 显式请求 B | 返回 B |
|---|---:|---:|---:|---:|---:|---:|
| 基线（已批量查词） | 22 | 3 | 0 | 130.624 | 4791 | 12318 |
| 领取＋准备 | 20 | 3 | 2 | 130.068 | 4791 | 11396 |
| 保存＋图片回收 | 19 | 3 | 3 | 125.965 | 4791 | 12359 |
| 最后一页增量提交 | 20 | 3 | 2 | 128.530 | 2557 | 11436 |
| 提交＋归档＋续领 | 18 | 3 | 4 | 133.842 | 4791 | 12427 |
| 逐词查询敏感性 | 31 | 3 | -9 | 139.907 | 4800 | 13092 |
| 四项组合 | 13 | 3 | 9 | 123.950 | 2557 | 11614 |

全部 7 组均完成 2 作者、2 任务、3 页，获得 no_claimable_task 终态；各作者归档文件 SHA-256 字典完全一致，每组仅更新 2 次本地远端 ref，Git 归档校验/读回未减少。

组合：Job 22→13，减少 40.9%；显式请求 4791→2557 B，减少 46.6%。同一检查点 full resume 1203 B、keys-only 455 B，减少 62.2%。

历史会话 worker-chat-20261208-1627-a71c9e 的 42 个明确关联 Job，预览到开始累计 428.43 秒（均值 10.20 秒/Job）。按该均值作**仅一项延迟的情景估计**，少 9 个 Job 约减少 91.81 秒/3 页。这不是新 Worker 实际运行时间，也不证明整体加速比例；所有历史时间不能归入模型推理。

## 逐项结论及不变量

1. **领取＋准备：成立。** 复用原 slot 认领和预检/独立验证。验证超时后同一 slot 恢复，不重复 claim；已验证时不回退 normalization 等后续阶段。组合不是一个跨网络事务，部分成功仍可用 session-state 识别。该原型只测 server-cache 路径；Artifact 需独立客户端取回，不应在服务器伪造证据。
2. **保存＋回收：成立，有条件。** 先保存再按精确 view job/epoch 回收，实际执行原有 ack_view，不跳过图片交付。回收超时后检查点仍保留且可幂等重试；提交最后一页后 ack 超时也不重复 submit。延迟 ack 会提高短时 spool 占用，生产磁盘不足时应保留及时 ack 的能力，不能强制批量延迟清理。
3. **批量词表：已存在，不需新服务。** query.resolve 一次接收多个候选，验证 canonical、alias、重复和未匹配结果与逐词一致。4 候选/页时，3 页由 12 个独立 lookup 变 3 个批量 lookup，Job 31→22；已批量查询的基线不重复计入收益。现有 CLI：python3 scripts/vocab/query.py --db VOCAB_DB resolve TAG1 TAG2 ...
4. **增量检查点和提交：成立。** keys-only 已有；逐页持久化后，最后一页可由 submit 直接写入并完成全覆盖检查；此前已全部保存时可以 records=[] 加 report 提交。提前提交、错误图像 SHA 和过期 epoch 均被拒；重放不重复提交；接管保留已存页及归档内容。实际历史提交是否已采用增量尚未逐份核验。
5. **提交＋归档＋续领：成立。** 按原事务顺序组合，不能声称 SQLite 与 GitHub 跨系统原子提交。模拟远端 ref 更新后响应丢失，原 archive 回读恢复，不发生第二次 ref 更新；归档尚未确认时下一 slot 被拒。若归档后下一任务验证失败，原 next slot/epoch 恢复，不重复归档或认领。不可删除 GitHub 回读校验。
6. **统一等待/续读：原型通过。** wait-job.mjs 只接收已批准执行的 job ID，不执行、不重新提交命令。有限轮询和 transport retry、独立 stdout/stderr offsets、base64 字节拼接、UTF-8 完整解码、EOF/byte count/身份/可选 digest 校验；失败返回非成功，未终态保留原 ID；超预算/截断拒绝。Node 测试包含一份实际真实隧道小型 fixture 的原始 terminal/status + 7 个 read_output 分段（28 字节 stdout、15 字节 stderr），其余故障为模拟。统一收集能减少模型决策回合，但底层 status/read 次数没有凭空消失；尚未接入生产 MCP，也未实现跨聊天中断的持久化读取 cursor。
7. **性能审计：原型通过。** results.json 逐操作记录 start_ms、执行毫秒、请求/返回字节数、操作编号、会话、前后 slot/task/epoch、stage 和错误类型；组合失败即便已经推进到下一 slot，也能识别实际状态。真实生产调用的审计采集尚需接入隧道/应用日志，实验记录不是生产审计数据。

## 测试

- Python 独立实验回归：9/9（含多个优化场景和组合、归档后丢响应、回收丢响应、续领验证失败、错误 SHA、提前提交、接管、词表一致性、性能 trace）。
- Node 异步协议：8/8（包括真实小型隧道回执重放）。
- 现行 Python 完整回归：125/125。
- 合计 142 个测试通过。7 组实际模拟流程对照另计；故障注入与对照测试部分复用同一 fixture，不应理解为 142 次生产 Worker 运行。

## 当前生产风险（只读检查）

本次检查时 /var/lib/bash-mcp、生产 state 和 /tmp 位于同一文件系统：可用 2,933,100,544 字节（约 2.73 GiB），使用率 93%。现行 cache_transfer.FREE_RESERVE=3 GiB，PIPE_RESERVE=32 MiB，原生视图触发阈值至少 3.03125 GiB。低于阈值约 306 MiB，新的图片输出可能触发回收，若无可回收空间则报资源不足。实验对临时 spool 容量检查做了显式 mock，不能证明生产空间充足；未清理任何生产文件，不能将这次检查倒推为此前历史会话停止的原因。

## 复现

在本分支根目录执行（Python 3.11+、Pillow、Git、Node）：

    PYTHONDONTWRITEBYTECODE=1 python3 experiments/worker-throughput/bench.py --json /tmp/worker-throughput-results.json
    PYTHONDONTWRITEBYTECODE=1 python3 experiments/worker-throughput/test_experiment.py
    node --test experiments/worker-throughput/test-wait-job.mjs
    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_*.py'

results.json 为上述基准的一次实测记录；随机领取次序及本地耗时可能变化，但每组任务数量、输出哈希等验收不变量应相同。实验代码仅存在 test 分支，不发布、不合并 main。后续若采用，先将最有效的组合操作做成可自主调用的正式入口，分别接入实际 MCP 与真实模型，进行至少两项真实非生产/获授权任务的对照；不要把逻辑 Job 降幅当作生产吞吐率的提升比例。
