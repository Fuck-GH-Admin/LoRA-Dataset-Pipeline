#!/usr/bin/env python3
"""Render a Worker prompt from one committed task claim (standard library only)."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


PLACEHOLDER = re.compile(r"{{([A-Z0-9_]+)}}")


def _items(value: Any) -> str:
    if not value:
        return "none"
    return ", ".join(str(item) for item in value)


def _pages(value: Any) -> str:
    if not value:
        return "none"
    return ", ".join(
        f"{item['work_id']}:p{item['page']}"
        for item in sorted(value, key=lambda row: (str(row["work_id"]), int(row["page"])))
    )


def render_prompt(claim: dict[str, Any], template: str, claim_path: str) -> str:
    scope = claim["scope"]
    inputs = claim["inputs"]
    values = {
        "TASK_ID": claim["task_id"],
        "COORDINATOR_SESSION_ID": claim["coordinator_session_id"],
        "WORKER_SESSION_ID": claim["worker_session_id"],
        "CLAIM_PATH": claim_path,
        "OUTPUT_PATH": claim["output_path"],
        "OPERATION": claim["operation"],
        "AUTHOR_IDS": _items(scope.get("author_ids")),
        "PACKAGE_IDS": _items(scope.get("package_ids")),
        "WORK_IDS": _items(scope.get("work_ids")),
        "PAGES": _pages(scope.get("pages")),
        "COMPLETE_AUTHOR": "yes" if scope.get("complete_author") else "no",
        "EXPECTED_COVERAGE": claim["expected_coverage"],
        "BASE_COMMIT": inputs["base_commit"],
        "SOURCE_RUN_ID": inputs["source_run_id"],
        "VOCABULARY_VERSION": inputs["vocabulary_version"],
        "SCHEMA_VERSION": inputs["schema_version"],
        "TASK_SPECIFIC_INSTRUCTIONS": (
            claim.get("task_instructions", "").strip()
            or "Follow the assigned scope and global project specification; do not expand the task."
        ),
    }
    found = set(PLACEHOLDER.findall(template))
    unknown = sorted(found - values.keys())
    if unknown:
        raise ValueError("Unknown prompt placeholders: " + ", ".join(unknown))
    rendered = PLACEHOLDER.sub(lambda match: values[match.group(1)], template)
    remaining = PLACEHOLDER.findall(rendered)
    if remaining:
        raise ValueError("Unresolved prompt placeholders: " + ", ".join(sorted(set(remaining))))
    return rendered


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claim", required=True, help="Path to a committed task claim JSON")
    parser.add_argument(
        "--template",
        default="prompts/WORKER_TASK_PROMPT_TEMPLATE.md",
        help="Worker prompt template path",
    )
    parser.add_argument("--output", help="Write the rendered prompt to this path (default: stdout)")
    args = parser.parse_args()

    claim_path = Path(args.claim)
    template_path = Path(args.template)
    try:
        claim = json.loads(claim_path.read_text(encoding="utf-8"))
        template = template_path.read_text(encoding="utf-8")
        rendered = render_prompt(claim, template, claim_path.as_posix())
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"task prompt rendering failed: {exc}", file=sys.stderr)
        return 2

    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
