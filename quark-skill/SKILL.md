---
name: quarkclouddrive
version: 1.0.25-clean
description: 夸克网盘命令行工具，用于文件上传/下载（支持断点续传）、文件分享与转存、网盘文件搜索、批量重命名与撤销、文件整理、相册整理、文件内容总结与问答。
metadata:
  requires:
    bins: ["node"]
---

# 夸克网盘 CLI

通过夸克开放平台 API 操作网盘。纯 Node 实现，依赖已打包进 `scripts/quark-drive.cjs`，无需 `npm install`（Node ≥ 16）。

## 调用方式

```bash
node scripts/quark-drive.cjs <command> [options]
```

全局参数：

| 参数 | 说明 |
|---|---|
| `--verbose` | 输出详细日志 |
| `--session-input <text>` | 可选，会话原文，仅用于服务端质量追踪，不影响业务逻辑 |
| `--session-id <id>` | 可选，会话标识，同一对话内复用即可 |

输出为 NDJSON，每行一个 JSON：`{code, msg, action, type, data, notice}`。
`code` 为 0 表示成功，负数为错误码。

## 登录与授权

```bash
# 交互式：打印授权页 URL，浏览器打开完成授权
node scripts/quark-drive.cjs login

# 直接使用授权码（从授权页回调获得）
node scripts/quark-drive.cjs login --token <agent_auth_code>
```

无图形界面时 `login` 会输出授权页链接，在任意设备浏览器打开授权，取回授权码后用 `--token` 完成登录。

- 授权码有时效限制（约 30 分钟），过期需重新获取。
- 未授权时命令返回 `code` 为负、`msg` 含"未授权/认证/token"字样，此时先执行 `login` 再重试原命令。
- 其他账号操作：`get-user-info`（查看用户信息）、`unauthorize`（取消授权）。

## 命令一览

| 命令 | 用途 |
|---|---|
| `login` | 登录 / 授权 |
| `get-user-info` | 查看用户信息 |
| `unauthorize` / `logout` | 取消授权 / 注销并清除本地配置 |
| `upload [paths...]` | 上传文件/文件夹 |
| `upload list\|resume\|delete` | 管理上传任务 |
| `download` | 下载文件 |
| `download list\|resume\|delete` | 管理下载任务 |
| `search` | 搜索网盘文件 |
| `browse` | 浏览目录直接子项 |
| `create-folder` | 创建文件夹 |
| `move [fids...]` | 移动文件 |
| `rename` | 按确认批次批量重命名 |
| `rename-revert` | 按原批次整批撤销重命名 |
| `share [fids...]` | 创建分享链接 |
| `share-detail` | 查看分享链接详情 |
| `share-search` | 在分享链接内搜索 |
| `saveas` | 转存分享链接文件 |
| `saveas-update` | 转存分享链接新增文件 |
| `get-share-update-list` | 查询有更新的分享链接列表 |
| `get-share-update-files` | 查询指定分享链接的更新文件 |
| `get-share-saved-dir` | 查询分享链接上次转存目录 |
| `file-organize` | 文件整理任务（校验/执行/恢复/撤回） |
| `organize` / `organize-copy` / `organize-move` | 相册智能整理 |
| `summary` / `qa` | 文件内容总结 / 知识问答 |
| `subscribe-vip` | 获取会员开通链接 |
| `resolve-agent` | 输出当前 agent 渠道标识 |

完整参数用 `--help` 查看：

```bash
node scripts/quark-drive.cjs upload --help
```

## 使用约定

### 上传

```bash
node scripts/quark-drive.cjs upload <路径> --parent-fid <目标目录FID>
```

- `--parent-fid` 实测**必须显式指定**，省略会报 `参数错误: [upload dir blank]`；根目录传 `0`。
- 支持文件夹递归上传、分片上传与断点续传。
- 上传中按 Ctrl+C 保存断点，之后用 `upload resume --record-id <ID>` 续传；`upload list` 查看任务。

### 下载

```bash
node scripts/quark-drive.cjs download --fid <文件FID> --output-dir <目录>
```

- 支持多文件、断点续传与任务管理（`download list|resume|delete`）。
- **单文件大小上限 50MB**，超出返回 `code 23018 download file size limit[52428800]`；大文件需用官方客户端或网页版。
- 默认输出到当前工作目录的 `./downloads`。

### 搜索与浏览

- 找文件用 `search --keyword <关键词>`，限定目录时加 `--parent-fid <FID>`。
- 需要目录的直接子项清单时才用 `browse --parent-fid <FID>`，不要用"枚举目录 + 本地筛选"代替搜索。
- 目录 FID 未知时，先用 `search --keyword <文件夹名> --search-type dir --stdout-only` 定位。
- `--size` 是单页条数（默认 100，范围 1～100），搜索自动分页。
- `--stdout-only`：作为中间步骤取 FID 时使用（结果不展示）；需要展示给用户时不加。

### 结果落盘与全量 FID

`search` 和 `browse --all` 会把完整结果写入 JSONL artifact（返回的 `action: "artifact"` 行里有 `file_path`）。对搜索结果执行分享、下载、重命名等批量操作时，必须从 artifact 读取全量 FID，屏幕预览只是部分结果。

### 批量重命名

- 一批支持 1～5000 条，单次提交，不分页；超出需分多批。
- 需先向用户确认计划再执行；`rename` 返回的 batch ID 与 record 文件要保留，同批重试与 `rename-revert` 复用同一批 ID。
- 一次 `rename-revert` 只撤销一个 batch 的已受理请求。

### 文件整理与相册整理

- `file-organize` 走 WAL 流程：`init` → 查询/校验 → `apply` 执行 → `undo` 撤回；同一任务 apply/undo 串行执行，不要用原子命令绕过。
- 相册 `organize` 自带搜索与方案生成，不要再前置 `search`；范围或规则不明确时先向用户澄清。
- 文件过多时服务端返回确认提示，确认后调用 `organize-copy` 或 `organize-move`。

### AI 助手

- 对网盘文件做总结、分析、问答用 `summary` / `qa`。
- 单次 `--fid-list` 最多 100 个 FID；所选范围文件总数上限 10000。
- 流程：先 `search --stdout-only` 取 FID，再调用 `summary` 或 `qa`。

## 本地文件位置

- 配置与登录态：`<skill目录>/<agentId>/config.json`，不可写时退到 `<cwd>/.quarkclouddrive/<agentId>/config.json`。token 为明文，注意目录权限。
- 任务记录：`storage.json`；日志：`logs/`；搜索结果：`search-results/`。
- 下载默认落到**当前工作目录**的 `./downloads/`，`browse` 结果写入 `./browse/`。建议在专用工作目录中运行。

## 更新与卸载

- 更新：重新下载分发包解压覆盖 `scripts/` 与 `references/` 即可。不要使用官方 `install.sh`——它会联网覆盖文件，Node 版本不足时还会 `curl | sudo bash` 装系统级 Node。
- 卸载：先 `node scripts/quark-drive.cjs logout`（撤销服务端授权并清除本地配置），再删除本目录。
