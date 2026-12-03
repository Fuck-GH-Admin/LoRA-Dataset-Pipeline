#!/usr/bin/env bash
# Publish only a verified full run using a dedicated Git worktree.
set -euo pipefail
if [ "$#" -ne 3 ]; then
    echo "Usage: $0 REPO EXPORT_DIR PUBLISH_WORKTREE" >&2
    exit 2
fi
repo="$(realpath "$1")"
output="$(realpath "$2")"
worktree="$(realpath -m "$3")"
run_id="$(basename "$output")"
python3 "$repo/scripts/local_tagging/verify_export.py" "$output" --catalog "$repo/metadata/catalog.sqlite"
python3 - "$output/run-manifest.json" <<'PY'
import json,sys
with open(sys.argv[1]) as stream:
    manifest = json.load(stream)
if manifest["sample"] or set(manifest["models"]) != {"pixai_v1", "camie_v2"}:
    raise SystemExit("Publishing requires the full dual-model export")
PY
export GH_PROMPT_DISABLED=1 GIT_TERMINAL_PROMPT=0
git_auth() {
    git -c credential.helper= -c 'credential.helper=!gh auth git-credential' "$@"
}
git_auth -C "$repo" fetch origin refs/heads/main:refs/remotes/origin/main
base="refs/remotes/origin/main"
if [ ! -d "$worktree" ]; then
    git -C "$repo" worktree add --detach "$worktree" "$base"
fi
if [ "$(git -C "$worktree" rev-parse --path-format=absolute --git-common-dir)" != "$(git -C "$repo" rev-parse --path-format=absolute --git-common-dir)" ] ||
   git -C "$worktree" symbolic-ref -q HEAD >/dev/null; then
    echo "Publish worktree must be detached and belong to the source repository" >&2
    exit 1
fi
destination="tags/raw/$run_id"
if git -C "$repo" cat-file -e "$base:$destination/run-manifest.json" 2>/dev/null; then
    for file in "$output/run-manifest.json" "$output"/shard-*.jsonl; do
        git -C "$repo" show "$base:$destination/$(basename "$file")" | cmp - "$file"
    done
    echo "$run_id already published"
    exit 0
fi
if [ -n "$(git -C "$worktree" status --porcelain --untracked-files=all -- . ":(exclude)$destination/")" ]; then
    echo "Unexpected changes outside $destination" >&2
    exit 1
fi
git -C "$worktree" switch --detach "$base"
mkdir -p "$worktree/$destination"
cp -- "$output/run-manifest.json" "$output"/shard-*.jsonl "$worktree/$destination/"
python3 "$repo/scripts/local_tagging/verify_export.py" "$worktree/$destination" --catalog "$repo/metadata/catalog.sqlite"
git -C "$worktree" add -- "$destination"
git -C "$worktree" -c user.name='LoRA Dataset Pipeline' -c user.email='dataset-pipeline@users.noreply.github.com' \
    commit -m "Publish local Pixiv tagger run $run_id"
git_auth -C "$worktree" push origin HEAD:refs/heads/main
git_auth -C "$worktree" fetch origin refs/heads/main:refs/remotes/origin/main
git -C "$worktree" diff --exit-code HEAD "$base" -- "$destination"
