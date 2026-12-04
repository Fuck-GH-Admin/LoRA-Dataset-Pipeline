# Round 02 Worker result — round02-04-shirabi-02

## Checkpoint 1/2

- Worker: `worker-round02-04-shirabi-02-gpt62-20261204-1823`
- Author: しらび (`216403`)
- Work: `89115945` — 86ーエイティシックスー
- Scope: pages 0–7 (8 static images); only this work is processed.
- Current checkpoint: pages 0–4 refined; pages 5–7 remain.

## Resource and integrity verification

- Reused Coordinator Package Artifact `quark-package-216403-5f59f1f68a7c-0001-47309112576` (run `47309112576`, artifact `15828152987`).
- Outer artifact SHA-256: `a8615a45855d9e7f7a6d67541ed3bcc4a593243f46dbd87802d97e8ec291630a`; inner image archive SHA-256: `785406e84bb8c666a03b347fe7388dacbb055c4d9eacdb4f2c69c3df45f4de31`.
- Package recovery verified the 24-page image ZIP, manifest volume list and ZIP CRC. All eight assigned images match their shared-input SHA-256 and decode successfully.
- Reused shared inputs artifact `15765180092` and offline vocabulary `15763043373`.
- Both existing rough-tagging models succeeded on all eight pages. No model was rerun.

## Page-level annotation

| Page | Identity | Page-specific focus |
|---:|---|---|
| 0 | Shinei Nouzen + Vladilena Milizé | Two-person horizontal split portrait; scarf, tears, central series logo |
| 1 | Kujo Nico (Sirius) | Dark skin, long braid, undercut, sideways glance |
| 2 | Kaie Taniya (Kirschblüte) | High ponytail, camouflage jacket, pink honeycomb card |
| 3 | Daiya Irma (Black Dog) | Blonde hair, green eyes, black high-neck layer |
| 4 | Haruto Keats (Falke) | Short reddish-brown hair, grin, left-ear earpiece, camouflage jacket |

## Important coarse-tag corrections

- Page 1: rejected Camie `tamada_tamaki` and `avatar:_the_last_airbender`; the printed call sign/name maps to Kujo Nico.
- Page 2: rejected Camie `idolmaster_cinderella_girls` and `shingeki_no_kyojin`; the printed call sign/name maps to Kaie Taniya.
- Page 3: rejected Camie `idolmaster_cinderella_girls` / `idolmaster`; the printed call sign/name maps to Daiya Irma.
- Page 4: rejected Camie `gran_(granblue_fantasy)`, `granblue_fantasy` and `danganronpa_(series)`; the printed call sign/name maps to Haruto Keats.
- Page 0: retained the 86 series attribution and added Shinei Nouzen, which was only a low-confidence Camie extra candidate but is visually and source-tag confirmed.

Names were cross-checked against the [A-1 Pictures official 86 work/cast listing](https://a1p.jp/works/eightysix/). The image's visible Personal Name labels supply the callsigns; character identities were not inferred from appearance alone.

## Files at this checkpoint

- `refined.jsonl`, `normalized.jsonl`, `search_zh.jsonl`, `coarse-review.jsonl`, and `captions-export.jsonl`: pages 0–4.
- `task.json`, `source-provenance.json`, `image-verification.json`, and this report: full scope/provenance, with progress recorded.
- `checkpoint.json`: exact resume point is page 5.

This is a resumable checkpoint, not final submission.
