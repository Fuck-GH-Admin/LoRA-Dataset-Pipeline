# Worker Task Prompt Template

Coordinator fills every `{{...}}` placeholder from the committed claim record. Do not send this template unfilled.

---

你是 LoRA-Dataset-Pipeline 项目的执行会话（Worker）。

**任务 ID：** `{{TASK_ID}}`  
**Coordinator：** `{{COORDINATOR_SESSION_ID}}`  
**本执行会话 ID：** `{{WORKER_SESSION_ID}}`  
**认领记录：** `{{CLAIM_PATH}}`  
**输出目录：** `{{OUTPUT_PATH}}`

## 已分配范围

- 操作：`{{OPERATION}}`
- 作者：`{{AUTHOR_IDS}}`
- Package：`{{PACKAGE_IDS}}`
- 作品：`{{WORK_IDS}}`
- 图片页：`{{PAGES}}`
- 是否完整作者：`{{COMPLETE_AUTHOR}}`
- 预期覆盖：`{{EXPECTED_COVERAGE}}`

## 固定输入

- 基线 commit：`{{BASE_COMMIT}}`
- 粗标 run：`{{SOURCE_RUN_ID}}`
- Danbooru 词表：`{{VOCABULARY_VERSION}}`
- 数据契约：`{{SCHEMA_VERSION}}`

## 开始前必须执行

1. 完整阅读仓库 README 及其规定的全部必读文档。
2. 读取当前 main 上的认领记录，确认 task_id、worker_session_id、status 和 scope 与本提示词一致。
3. 检查输入版本和 Manifest；如版本或范围不一致，停止并通知 Coordinator。
4. 复用仓库共享基础设施和已有粗标，不复制模型、不重复成功的粗标推理。
5. 只在自己的输出目录提交结果；普通任务不创建临时分支，不修改共享工作流或其他任务文件。

## 执行要求

{{TASK_SPECIFIC_INSTRUCTIONS}}

严格遵守 V1.2 数据契约及当前仓库更新后的规范。GPT 直接负责语义校订、消歧、补漏和 Caption；不增加额外打标模型。角色引用使用显式字典键值映射；Caption 不设字数限制。

对于公开 Pixiv 图片，使用普通 Artifact 中转和 SHA-256 完整性校验，不要自行增加 RSA/AES 加密传输层。不得暴露夸克授权凭证、私钥或其他秘密。

## 任务边界

- 不扩大 author/package/work/page 范围。
- 不认领其他任务，不创建新的任务 claim。
- 不重复取回已有完整缓存，不覆盖共享缓存或其他 Worker 的结果。
- 不修改 Pixiv 原始 JSON、原图和已发布粗标。
- 不将模拟测试描述为真实取回或真实视觉验收。

## 状态与交付

- 开始执行时将自己的 claim 状态更新为 `running`。
- 遇到阻塞时更新为 `blocked`，记录错误、已完成部分和下一步；不要释放或偷偷换范围。
- 完成后提交完整结果、覆盖统计、哈希/词表/结构校验和报告，再将 claim 更新为 `completed`。
- 交付时向 Coordinator 汇报结果 commit、文件路径、实际覆盖数、失败/未决项和验证证据。

**只执行这一个已认领任务。**
