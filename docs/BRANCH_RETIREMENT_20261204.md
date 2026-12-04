# Branch retirement — 2026-12-04

Only main is active for ordinary dataset tasks. The following branches are CLOSED/RETIRED for new work; do not dispatch their obsolete encrypted workflows or write new results there. Physical deletion is not available to the current connector. The original heads are retained for audit; no history rewritten.

| Branch | Original head | Disposition |
|---|---|---|
| feat/quark-package-export-action | 86671b730c9152c7b00e1d71c4106334662af0d1 | PR #1 merged (d33dd9b); retired |
| results/ask-gpt-refine-v1.2-20261204 | fa7615cb01a8d494998d5910f911231d014323d0 | results copied to main; retired |
| results/ray-gpt-refine-20261203 | 0dd98eb51d14795a31eb68f9d4491d979d28def7 | results copied to main; retired |
| test/full-author-ask-v1.2-20261204 | d8780559f4f36fa756844e3c1c0e5d14322e8db9 | historic test evidence only; retired |
| test/full-author-posuka-20261204 | b5d7c0bcbbc49aabb5f5bb68a8fef13520fcc6c5 | historic test evidence and preflight retained; 1007 retry logic incorporated; retired |
| test/full-author-ray-20261203 | f4b12cd83f1555f02608384d6ed8299d74abfb15 | historic test evidence only; retired |

Historical results are not newly validated by this copy. ASK and Ray are excluded from Round 01 to avoid duplicate work. Posuka preflight is not a completed visual result. No original image files or credentials copied.

## 干净重置后的有效状态（2026-12-05）

上文是 12 月 4 日早期处置记录，不代表当前成果仍在 main。以重置提交 9849ed0a8a87971bc145b5f78e0f10db827606a1 为准：旧 Round 01—03 plan、claims、锁、结果、checkpoint、请求与活动登记已清空，历史 Git 提交保留。现在只允许 main 新轮运行；禁止复用旧 task_id、旧 plan、旧 Worker 提示词和历史任务成果。

目前九条非 main 远端分支均退役，包括此前已登记的六条与新增 feat/resource-first-worker-dispatch-v1-2、fix/hagi-volume-artifact-transfer、fix/retry-specific-quark-volume。核对时九条分支均指向 46d2c38f61badb7a78c846378dfb3fd516965400；不再修改这些分支，不用它们触发 Action，不将其视为活跃开发分支。连接器没有物理删除分支或 Actions Artifact 的操作；本次不伪造删除、不改写历史。

旧 Actions Artifact 仍可能存在且未过期；它们不在空的 package-cache 中，不构成已就绪资源。Coordinator 只能按当前 Manifest/输入版本重新下载并校验有效普通资源后登记复用。历史试点输出不得作为新轮结果。保留 datasets/pixiv-20261201-500 早期样本导出的原始 JSON/Manifest 和其附属历史标签，避免误删来源资料；整目录排除当前生产输入。当前原始输入以 metadata/、tags/raw/、vocab/ 为准。
