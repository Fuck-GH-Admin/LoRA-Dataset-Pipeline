# 水印独立标注与专项复核规范 V1

- 适用范围：所有静态图片页
- Round 02：逐页水印初筛
- Round 03：large / obstructive / unresolved 项的独立专项复核
- 核心原则：水印是独立质量/来源元数据，不是训练内容标签；保留原图，不自动删除。

## 1. 标注对象与边界

识别并记录：
- 作者签名、作者 ID / handle；
- 署名 Logo、品牌 Logo；
- 覆盖式文字水印；
- 平台叠加水印；
- 其他明确用于标识来源/版权的叠加元素。

不要自动把下列内容判成水印：
- 画面中的路牌、招牌、屏幕 UI、场景文字；
- 海报/封面原生排版、作品标题、日期和设计文字；
- 作为原始设计组成部分的出版信息或版权署名。

判断其是否为覆盖式来源标记，而不是只看它是否包含文字。边界不清时标记 unresolved，说明原因；不猜测。

## 2. Round 02：逐页初筛

每个 Worker 对 claim 范围内的每个 `(work_id,page)` 做一次独立水印检查，输出 `watermark_review.jsonl`。每页恰好一行，包括无水印的图片。缺少行不能代表无水印。

字段结构：

```json
{
  "schema_version": "1.0",
  "review_stage": "round02_primary",
  "work_id": 123456789,
  "page": 0,
  "filename": "123456789_p0.png",
  "image_sha256": "<实际原图 SHA-256>",
  "review_status": "reviewed",
  "watermark": {
    "present": true,
    "kind": "artist_signature",
    "scale": "small",
    "position": ["bottom_right"],
    "coverage_ratio_estimate": 0.012,
    "obstructive": false,
    "affected_regions": ["none"],
    "decision": "pass",
    "confidence": 0.95,
    "notes": "Small artist signature in the lower-right corner."
  }
}
```

### 字段定义

| 字段 | 允许值/含义 |
|---|---|
| `review_status` | `reviewed` / `unresolved` |
| `present` | `true` / `false`；若无法确认且 review_status=unresolved，可为 null |
| `kind` | `artist_signature` / `logo` / `text_overlay` / `platform_overlay` / `other` / `unknown` / null |
| `scale` | `none` / `small` / `medium` / `large` / `unknown` |
| `position` | `top_left`、`top_center`、`top_right`、`center_left`、`center`、`center_right`、`bottom_left`、`bottom_center`、`bottom_right`、`edge_multiple`、`unknown`；可多选 |
| `coverage_ratio_estimate` | 0–1 的粗略覆盖比例；无法估算填 null，不要求精确测量 |
| `obstructive` | 是否遮挡主体或关键视觉信息 |
| `affected_regions` | `main_subject`、`face`、`body`、`key_detail`、`background`、`text`、`none`、`unknown` |
| `decision` | `pass` / `flag_large_watermark` / `flag_obstructive` / `unresolved` |
| `confidence` | 0–1；无法判断填 null |
| `notes` | 简短说明识别依据和不确定性 |

无水印记录必须明确写为：`review_status=reviewed`、`present=false`、`kind=null`、`scale=none`、`position=[]`、`obstructive=false`、`affected_regions=["none"]`、`decision=pass`。

`refined.jsonl` 每页的 `watermark` 对象与 `watermark_review.jsonl` 对应记录保持一致；后者是独立筛选、统计和后续 Round 03 的权威来源。水印信息不得混入 `normalized_tags`、`danbooru_tags`、英文/中文 Caption 或普通中文检索标签。

## 3. 大水印标记原则

- small：通常为不明显的角落签名/小 Logo，不遮挡主体。
- medium：较明显，但未明显覆盖主体或关键细节。
- large：视觉上显著、覆盖范围大，或明显改变画面可用区域。
- obstructive：不论覆盖面积，只要遮挡主体、面部或关键细节，就应标记。

不设未经用户确认的固定百分比阈值。覆盖比例是辅助量，不是唯一裁决标准。Large 或 obstructive 项必须标记为 `flag_large_watermark` 或 `flag_obstructive`。无法判断则 `unresolved`，不得默认 pass。

## 4. Round 03：大水印专项复核

Round 02 全部任务验收后，Coordinator 合并各任务 `watermark_review.jsonl`，生成 `tasks/rounds/round02-watermark-index.json`。必须核对：
- 每个 Round 02 page key 恰好一条水印记录；
- 总记录数等于 130（以当轮 plan 的实际覆盖数为准）；
- 缺失、重复、SHA 不匹配数量为 0；
- present / small / medium / large / obstructive / unresolved 计数可追溯。

Coordinator 将所有 `scale=large`、`obstructive=true` 或 `review_status=unresolved` 的图片纳入 `tasks/rounds/round03-watermark-plan.json`，供独立水印专项复核。Round 03 只复核水印的来源、位置、范围和对画面的影响，不重复普通语义标签、角色或 Caption 标注。未被标记的普通图片不进入 Round 03。Round 03 Worker 将复核结果写入 `large_watermark_review.jsonl`，每个 flagged page key 恰好一条，`review_stage=round03_large_watermark_followup`；继续使用同一份 `schemas/watermark-review-v1.schema.json` 校验。Coordinator 合并后保留原始 Round 02 初筛记录，并把二次复核结果作为独立字段/文件关联，不覆盖初筛证据。

Round 03 复核不自动删除图片、不自动决定训练排除。最终保留/过滤策略由后续用户确认的训练集整理规则决定。

## 5. 原图保护

禁止擦除水印、修补、裁切、重绘或覆盖原图。只记录元数据和证据。任何水印处理/去除实验必须是另行授权的派生图像任务，绝不能覆盖原始资产。
