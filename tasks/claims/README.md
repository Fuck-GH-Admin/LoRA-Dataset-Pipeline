# Task Claims

每个新执行任务必须先由唯一 Coordinator 创建一份 claim JSON，再开始工作。

- JSON Schema：`../schemas/claim.schema.json`
- 提示词渲染：`python scripts/render_worker_prompt.py --claim tasks/claims/<task_id>.json --output /tmp/worker-prompt.md`

- 文件名：`<task_id>.json`
- 格式模板：`../templates/claim.template.json`
- 完整规则：`../../docs/TASK_REGISTRY_SPEC_V1.md`
- 标签保存在 JSON 的 `tags` 数组。
- Coordinator 是唯一的新任务分配者；Worker 只更新自己任务的状态、进度和结果引用，不得改变 scope。
- 状态为 `claimed`、`running`、`blocked` 的任务均参与冲突检查。
- 完成或释放后保留记录，不删除审计历史。

任务认领提交成功前，不得开始取回、精标或其他会产生写入的执行步骤。
