# LoRA Dataset Pipeline

当前仅包含一个只读的夸克授权范围检查工作流。

## 配置一次性测试凭证

不要把夸克 `config.json` 提交到仓库，也不要发到 Issue、PR 或聊天中。

从本地授权备份提取配置，并直接写入 GitHub Actions Secret：

```bash
tar -xOzf quark_auth_backup_20261201_full.tar.gz \
  quark_full_export/quark-skill/deepseek/config.json \
  | base64 -w0 \
  | gh secret set QUARK_CONFIG_B64 --repo Fuck-GH-Admin/LoRA-Dataset-Pipeline
```

也可以在仓库 Settings → Secrets and variables → Actions 中创建名为 `QUARK_CONFIG_B64` 的 Secret，将上述命令生成的 Base64 内容作为值。不要把值粘贴到聊天或仓库文件中。

## 运行

进入 Actions → **Quark read-only authorization scope check** → Run workflow。

工作流只执行只读目录列表：
- 根目录最多读取 1 个条目；
- 如果该条目是目录，再最多读取该目录 1 个直接子项；
- 不下载文件内容，不上传、移动、重命名或删除任何内容；
- 不上传 Actions Artifact；
- 不打印文件名、FID 或 Token；
- 只有在确认当前 CLI 包含遥测关闭测试开关时才继续运行。

工作流使用 `QK_E2E_ACTIVE=1` 和 `QK_E2E_WPK=0`，不传入 `--session-input`。
