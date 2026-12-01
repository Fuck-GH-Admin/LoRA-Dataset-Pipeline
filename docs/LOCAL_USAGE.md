# 本地使用夸克网盘 CLI

本文档说明如何在**本机**使用 `quark-skill` 做上传、下载、管理操作。

> 与仓库里的 `quark-scope-check` 工作流不同，本地 CLI 拥有完整能力（上传/创建/移动/重命名等）。
> 能力边界完全由**你的授权范围**决定。

---

## 一、一次性准备

### 1. 环境变量

CLI 靠环境变量识别 agent 渠道，缺了会报 `code -104`：

```bash
export DSH_HOME="$HOME/.dsh"
export DSH_SESSION_ID="my-quark-cli"
```

写进 `~/.bashrc` 永久生效。

### 2. 国内服务必须直连

夸克和阿里云 OSS 都是国内服务。走代理会导致上传分片 ACK 超时（60 秒窗口传不完 4GB 分片），反复失败。

```bash
export NO_PROXY="localhost,127.0.0.1,::1,.quark.cn,.aliyuncs.com,.aliyun.com,.uc.cn,.ucweb.com,.taobao.com,.alicdn.com"
export no_proxy="$NO_PROXY"
```

### 3. 快捷别名（强烈推荐）

```bash
# 加到 ~/.bashrc
alias qk='node /path/to/quark-skill/scripts/quark-drive.cjs'
export DSH_HOME="$HOME/.dsh"
export DSH_SESSION_ID="my-quark-cli"
```

之后就能用 `qk browse --parent-fid 0` 这种短命令。

---

## 二、授权范围决定能力

**这是最需要注意的一点。**

| 授权范围 | 本地 CLI 能做什么 |
|---|---|
| 全部文件 | 能操作整个网盘（读写） |
| 单个目录 | **只能操作该目录**，其他目录不可见 |

授权范围在夸克 App 里改：
```
夸克 App → 我的 → 登录授权管理 → 其他AI助手授权 → 修改授权范围
```

**本地日常整理/上传建议用「全部文件」授权**；如果要跑 CI 或给别人用，才收窄到单目录。

改范围**不需要重新登录**，但需要等一下生效（或用新授权码重新 login 刷新 token）。

---

## 三、核心概念：FID

夸克用 `FID` 标识文件和目录，不是路径。所以：

- 根目录 FID 是 `"0"`
- 其他目录要先用 `browse` 查出它的 FID，再用该 FID 作为 `--parent-fid`

**FID 长这样**（约 100 字符，含 `|` 分隔符）：
```
~1GSPv9sCzmXYizXwLlTFctebrjyqKLUb2hSTk-u...|xxxx
```

因为太长且含特殊字符，**在 bash 里必须用单引号包住**。

---

## 四、日常操作速查

以下假设已设置 `alias qk='node .../quark-drive.cjs'`。

### 查看账号状态

```bash
qk get-user-info
```
返回 VIP 类型、到期时间、容量使用情况。

### 浏览目录

```bash
# 根目录
qk browse --parent-fid 0 --all

# 某个子目录（先查 FID）
qk browse --parent-fid '~1GSPv9...|xxxx' --all
```

**结果写入 JSONL 文件**，位置在输出里 `data.file_path`。用 Python 读取：

```bash
qk browse --parent-fid 0 --all --task-dir /tmp/qkout
python3 -c "
import json,glob
for f in glob.glob('/tmp/qkout/browse/*.jsonl'):
    for line in open(f):
        o=json.loads(line)
        print(f\"{o.get('size',0)/1e9:8.2f}GB  {o['filename']}\")
"
```

> `--task-dir` 必须是**已存在的目录**，否则报错。

### 搜索

```bash
qk search --keyword "关键词" --stdout-only
```

⚠️ **对中文分词不准**。实测搜 `红辣椒`、`重庆森林` 都可能 0 结果，但文件确实存在。
可靠做法：用 `browse --all` 拉目录再本地 grep。

### 创建文件夹

```bash
qk create-folder --dir-path "新文件夹名"
```

带路径分隔符可建多级：`--dir-path "父目录/子目录"`。

### 上传文件

```bash
# 单文件
qk upload /path/to/file.zip --parent-fid '<目标目录FID>'

# 目录（递归）
qk upload /path/to/folder --parent-fid '<目标目录FID>'
```

**大文件上传注意事项**：
- 上行带宽决定速度。家宽 30 Mbps ≈ 3.5 MB/s
- **不要同时跑 BT 做种**，会把上行占满导致 `ACK timeout`
- 失败会自动重试，遇到 `53000 服务器内部异常` 重试即可，不是本地问题

### 下载

```bash
qk download --fid '<文件FID>' --output-dir ./downloads
```

⚠️ **CLI 单文件下载上限 50MB**（`52428800` 字节）。
大文件用夸克网盘客户端或网页版下载。

### 移动 / 重命名 / 分享

```bash
qk move '<FID1>' '<FID2>' --parent-fid '<目标目录>'
qk rename --fids '<FID>' --names '新名字'
qk share '<FID>'
```

完整命令：`qk --help`
各命令详细参数：`quark-skill/references/*.md`

---

## 五、批量上传的可靠模式

生产环境跑过 100+ GB 的批量上传，这套模式验证有效：

```bash
#!/bin/bash
set -u
export PATH="/path/to/node/bin:$PATH"
export DSH_HOME="$HOME/.dsh"
export DSH_SESSION_ID="batch-upload"
export NO_PROXY='*'; export no_proxy='*'

CLI=/path/to/quark-skill/scripts/quark-drive.cjs
TARGET_FID='<目标目录FID>'
SRC=/path/to/source

# 先拉云端现有清单
rm -rf /tmp/cloud_cache; mkdir -p /tmp/cloud_cache
node "$CLI" browse --parent-fid "$TARGET_FID" --all --task-dir /tmp/cloud_cache >/dev/null 2>&1
python3 -c "
import json,glob
d={}
for f in glob.glob('/tmp/cloud_cache/browse/*.jsonl'):
    for line in open(f):
        o=json.loads(line)
        if o.get('filename'): d[o['filename']]=o.get('size',0)
json.dump(d,open('/tmp/cloud_cache/manifest.json','w'))
"

# 逐个上传，跳过已存在的
for f in "$SRC"/*; do
  [ -f "$f" ] || continue
  b=$(basename "$f"); sz=$(stat -c%s "$f")

  # 已存在且大小一致 → 跳过
  if python3 -c "
import json,sys
c=json.load(open('/tmp/cloud_cache/manifest.json'))
sys.exit(0 if c.get(sys.argv[1])==int(sys.argv[2]) else 1)" "$b" "$sz" 2>/dev/null; then
    echo "SKIP $b"; continue
  fi

  # 5 次重试
  ok=0
  for i in 1 2 3 4 5; do
    if node "$CLI" upload "$f" --parent-fid "$TARGET_FID" 2>&1 | grep -q '"code":0'; then
      echo "OK $b (try $i)"; ok=1; break
    fi
    echo "FAIL#$i $b"; sleep 30
  done
  [ "$ok" -eq 0 ] && echo "GIVEUP $b"
done
```

### 关键点

1. **先拉云端清单做跳过判断**（按文件名 + 字节大小双重匹配）
2. **每次上传独立重试 5 次**，间隔 30 秒
3. **后台长任务用 systemd 跑**，不要用会随终端关闭的进程
4. **上传完必须逐文件核对字节大小**再删本地

### systemd 化（长时间批量上传）

```ini
# /etc/systemd/system/quark-upload.service
[Unit]
Description=Quark Upload Batch
After=network-online.target

[Service]
Type=simple
User=youruser
WorkingDirectory=/path/to/quark-skill
Environment=PATH=/path/to/node/bin:/usr/local/bin:/usr/bin:/bin
Environment=HOME=/home/youruser
Environment=DSH_HOME=/home/youruser/.dsh
Environment=DSH_SESSION_ID=batch-upload
Environment=NO_PROXY=*
Environment=no_proxy=*
ExecStart=/bin/bash /path/to/script.sh
Restart=on-failure
RestartSec=60

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl start quark-upload
sudo journalctl -u quark-upload -f
```

---

## 六、常见错误对照

| 错误 | 原因 | 解决 |
|---|---|---|
| `code -104 无法识别当前 Agent 环境` | 缺环境变量 | 设 `DSH_HOME` + `DSH_SESSION_ID` |
| `ACK timeout for batch N` | 走代理 / 上行被占满 | 设 `NO_PROXY` 直连；暂停 BT |
| `53000 服务器内部异常{0}` | 夸克服务端 | 重试 |
| `11005 Read timed out` | 网络抖动 | 重试 |
| 下载报 `52428800` | 超过 50MB 限制 | 用客户端下载 |
| `code 13001` | token 过期 | `qk login --token 'CAC-xxx'` |
| 搜索 0 结果但文件存在 | 中文分词不准 | 用 `browse` 列目录 |
| 上传完云端有 `xxx(1).zip` | 重试导致重复上传 | CLI 无删除命令，用网页版删 |

---

## 七、凭证管理

### 授权码登录

```bash
qk login --token 'CAC-xxxxxxxxxxxxxxxx'
```

- 授权码从夸克 App 获取，**约 30 分钟过期**
- 成功后写入 `quark-skill/deepseek/config.json`
- 返回信息里会说明当前授权范围

### token 有效期

`accessToken` 会过期，`refreshToken` 会自动续期。如果两个都失效，重新走授权码登录。

### 备份

```bash
# 只备份凭证（约 1KB）
tar -czf quark_auth_backup.tar.gz -C quark-skill/deepseek config.json
```

⚠️ 这个包等同于账号密码，别传网盘、别发给别人。
