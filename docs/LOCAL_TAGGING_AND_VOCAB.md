# 本地粗标与 Danbooru 词表

## 全量粗标

输入使用 `metadata/catalog.sqlite` 和对应的原始图片目录。当前正式 catalog 有 32,065 个图片页，其中 R18 有 1,062 页，R18G 有 21 页。两个模型各处理一次全部图片。GIF 以首帧参与，Ugoira 原始帧 ZIP 单独保留。

| 模型 | 权重大小 | 输入 | 原生标签数 |
| --- | ---: | ---: | ---: |
| [PixAI v1](https://huggingface.co/pixai-labs/pixai-tagger-v1.0) | 1.95 GB | 1008 × 1008 | 30,877 |
| [Camie v2](https://huggingface.co/Camais03/camie-tagger-v2) | 572 MB | 512 × 512 | 70,527 |

需要支持显卡的 PyTorch 和配套 torchvision，并安装 NumPy、Pillow、Transformers、safetensors 和 timm。此处实测为 AMD RX 6800、PyTorch ROCm、FP16、timm 1.0.31。先在已配置好的 ROCm Python 环境里执行以下命令。下载器使用固定 revision 和 SHA-256，HTTPS 连接显式直连。若 Hugging Face 主站直连不通，可给下载器附加 `--base https://hf-mirror.com`。

```bash
state="${XDG_STATE_HOME:-$HOME/.local/state}/pixiv-local-tagging"
images="/path/to/pixiv_downloads"
run_id=pixiv-dual-20261203

python scripts/local_tagging/download.py --output "$state/models"
python scripts/local_tagging/run.py doctor

export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
python scripts/local_tagging/run.py scan \
  --input "$images" --catalog metadata/catalog.sqlite \
  --models-dir "$state/models" --state "$state/$run_id" --run-id "$run_id"
```

用独立状态目录和 `--sample 12` 可先抽查两种原始分级和普通图片。当前 12 张实图在双模型上全部成功，包含一张 R18 和一张 R18G。扫描先运行 Camie 再运行 PixAI，默认批量分别为 16 和 3，显存不足时自动降低批量。CPU 在推理期间预读和准备下一批图片，默认使用 4 个准备线程，可用 `--workers` 调整。状态保存在 SQLite，原命令可直接续跑。源盘离线时，重新挂载后续跑。对恢复后的源文件，可用同一命令加 `--retry-errors` 重试错误。

```bash
python scripts/local_tagging/run.py status --state "$state/$run_id"
python scripts/local_tagging/run.py export --state "$state/$run_id" \
  --output "$state/export/$run_id"
python scripts/local_tagging/verify_export.py "$state/export/$run_id" --catalog metadata/catalog.sqlite
```

工作目录里的 `.npy` 保留 FP16 分数向量，索引与标签顺序保存在进度库和 `*-labels.json`。当前全量向量约 6.5 GB。每个模型的正常记录含原生阈值候选、各非评级类别最多 8 个低分候选和 4 个评级分数。失败记录附错误码、尝试次数及可获得的图片信息。JSONL 分片目标上限为 16 MiB，运行清单记录模型权重哈希、源 catalog 哈希、状态统计和分片哈希。

正式发布使用已验证的分片与运行清单。完整预测上传到 `tags/raw/<run_id>/`。模型、原图、完整分数向量保存在本地。

```bash
scripts/local_tagging/publish.sh "$PWD" "$state/export/$run_id" "$state/publish-worktree"
```

## Danbooru 词表

数据库文件随仓库 Release 发布，压缩包与解压后的 SQLite 各有 SHA-256。固定版本、构建输入及覆盖度见 [版本清单](../vocab/manifest.json) 和 [社区来源锁定文件](../vocab/sources.json)。

```bash
repo=Fuck-GH-Admin/LoRA-Dataset-Pipeline
tag="$(jq -r .release_tag vocab/manifest.json)"
asset="$(jq -r .asset.name vocab/manifest.json)"

gh release download "$tag" --repo "$repo" --pattern "$asset"
jq -r '.asset.sha256 + "  " + .asset.name' vocab/manifest.json | sha256sum -c -
zstd -dc "$asset" > danbooru.sqlite
jq -r '.sqlite.sha256 + "  danbooru.sqlite"' vocab/manifest.json | sha256sum -c -

python scripts/vocab/query.py --db danbooru.sqlite check
python scripts/vocab/query.py --db danbooru.sqlite resolve scenery china_dress sole_female 'wide shot'
python scripts/vocab/query.py --db danbooru.sqlite search 'mountain range'
```

批量解析返回原候选、词表版本、匹配状态和去重的规范词。查询支持精确名称、有效别名链、前缀和多关键词。蕴含关系可直接查 `tag_implications`，用于辅助判断。公开版 Wiki 正文覆盖为零。仓库内的构建器支持有权限的本地 Wiki 快照。对于发布词表未命中的词，记录为当前快照未命中。

本地 HTTP 与 GitHub Actions 使用同一个 SQLite 查询实现。

```bash
python scripts/vocab/query.py --db danbooru.sqlite serve --port 8768
curl --noproxy '*' -fsS http://127.0.0.1:8768/v1/resolve \
  -H 'Content-Type: application/json' \
  -d '{"tags":["scenery","china_dress","sole_female","wide shot"]}'
```

服务监听 `127.0.0.1`。兼容接口 `/tags.json`、`/tag_aliases.json`、`/tag_implications.json`、`/wiki_pages.json` 接受精确的 `search[name_matches]`、`search[antecedent_name_matches]` 或 `search[title]`。在 GitHub 运行 **Offline Danbooru vocabulary lookup**，提交标签 JSON 数组，结果在 `danbooru-lookup` Artifact 内。

### 从固定快照重建

`vocab/sources.json` 指定两个社区文件。下载每项 `https://huggingface.co/datasets/<dataset>/resolve/<revision>/<file>`，核对 SHA-256 后交给构建器。4 月核心快照保留长尾、空词和废弃状态，12 月 2 日的日表补近期高频词和计数，该表门槛为 50 个帖。可用官方 API 将目录和关系补到同一批次的实际抓取时间。更新程序每秒至多发起一次请求，网络中断后用同一路径续跑。

此外核对了 [deepghs/site_tags](https://huggingface.co/datasets/deepghs/site_tags/tree/main/danbooru.donmai.us) 的 2025 年 9 月 Danbooru 目录和 [Jannchie/danbooru_metadata](https://huggingface.co/datasets/Jannchie/danbooru_metadata) 的采集代码。前者缺蕴含表，后者公开目录未提供可以直接下载并锁定版本的 SQLite。最终采用包含三张源表的 hlibr 核心库，再用日表和官方更新补近期变化。

```bash
python scripts/vocab/sync_api.py api.sqlite --tags-since 2026-04-08
python scripts/vocab/build.py \
  --baseline booru_snapshot.sqlite --daily danbooru-2026-12-02.csv \
  --api api.sqlite --version MY_DANBOORU_VERSION --output danbooru.sqlite
```

源数据来自 [hlibr 核心快照](https://huggingface.co/datasets/hlibr/danbooru-tag-metadata-snapshot)（MIT）、[HDiffusion 日表](https://huggingface.co/datasets/HDiffusion/historical-danbooru-tag-counts)（Apache-2.0）和 [Danbooru 公开元数据 API](https://safebooru.donmai.us/wiki_pages/help:api)。构建器保留标签、分类、计数、废弃状态、别名和蕴含关系，舍去关系说明和 Wiki 正文。
