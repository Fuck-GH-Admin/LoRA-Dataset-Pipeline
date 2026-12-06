# Worker visual-refinement report

Task: c1206-q7h4nc-pkg-40125022-1
Round: round-20261206-0906-k8m2qv
Worker session: worker-mxc002lg-zbqtl3njbqq
Epoch: 1
Author: KKnico (40125022)
Coverage: 1/1 page (142799752:0), 1/1 work. Remaining: 0.

## Evidence
- Protocol pinned at cb99b5c0371f1b2b9ce4a138252baf144d37a126.
- Preflight artifact 15979992473, package artifact 15980585910, vocabulary artifact 15949459080; actual ZIP byte counts and SHA-256 match published records; all ZIP CRC tests pass. Scoped preflight passes, even though batch-wide report includes blocked tasks outside this scope.
- Archive recovered using the repository recovery entry script and recovery-only functions copied from pinned dependency source. Manifest and volume evidence match; original archive CRC and SHA verified. Sole original image decoded at 3000×5000 and its SHA-256 matches coarse prediction. Image inspected as full-frame 960×1600 preview.
- Both existing coarse models available, not rerun. Fixed vocabulary database compressed/uncompressed SHA-256 and SQLite integrity checked. 54 unique normalized descriptive/meta tags and 3 separate identity/copyright names checked against the actual fixed database (categories 0, 5, 4, 3 respectively; non-deprecated).

## Visual result
Rossi (洛茜), confirmed by original Pixiv title/tags and PixAI. Character-focused portrait of a wolf-eared girl in a red hood with a luminous blue dripping apple. Corrected Camie's Little Red Riding Hood identity, red apple, tears, braid and other unsupported candidates. No large obstructive watermark. English/Chinese captions with explicit c1 mapping, Chinese search tags separately retained. No unresolved character identity; precise gaze and costume classification omitted as unconfirmed.

## Coverage and limitations
Only this assigned page processed. No new retrieval, model inference, other tasks, or Coordinator actions. The batch preflight Artifact contains other authors but only scoped data was used. Recovery dependency was a recovery-only source excerpt rather than a complete local checkout; original image and archive hash/CRC and decode verified independently. Protocol stage writes experienced transient contention/tool-call-limit errors and were retried with ownership checked.
