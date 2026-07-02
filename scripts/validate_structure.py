#!/usr/bin/env python3
"""Validate the multi-agent-collab skill file structure."""
from __future__ import annotations

import json
import py_compile
import sys
from pathlib import Path

REQUIRED = [
    "SKILL.md",
    "requirements.txt",
    "schemas/record.schema.json",
    "prompts/master-workflow.md",
    "prompts/verifier-workflow.md",
    "prompts/manager-workflow.md",
    "scripts/orchestrator.py",
    "scripts/json_repair.py",
]


def must_contain(root: Path, rel: str, tokens: list[str]) -> str | None:
    text = (root / rel).read_text(encoding="utf-8").lower()
    for token in tokens:
        if token.lower() not in text:
            return f"{rel} missing token: {token}"
    return None


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    missing = [p for p in REQUIRED if not (root / p).is_file()]
    if missing:
        print("Missing required files:")
        for item in missing:
            print(f"- {item}")
        return 1

    skill = (root / "SKILL.md").read_text(encoding="utf-8")
    if not skill.startswith("---\nname: multi-agent-collab"):
        print("Invalid SKILL.md frontmatter")
        return 1

    checks = [
        ("SKILL.md", [
            "scripts/orchestrator.py",
            "validate-record",
            "normalize-record",
            "generate-summary",
            "detect-anomalies",
            "arbitrate",
            "READ→THINK→ACT→WRITE→LOOP",
            "7-field data contract",
            "Master", "Verifier", "Manager"
        ]),
        ("prompts/master-workflow.md", [
            "You are the Master node",
            "Execute core business",
            "Create sub-tasks",
            "task_pending"
        ]),
        ("prompts/verifier-workflow.md", [
            "You are the Verifier node",
            "Verify Master's output",
            "confirmed", "rejected", "partially_confirmed"
        ]),
        ("prompts/manager-workflow.md", [
            "You are the Manager node",
            "DO NOT participate in business",
            "monitor", "aggregate", "detect", "alert"
        ]),
        ("scripts/orchestrator.py", [
            "validate_record",
            "normalize_record",
            "generate_summary",
            "detect_anomalies",
            "arbitrate_conflict",
            "aggregate_records",
            "CollaborationState"
        ]),
    ]
    for rel, tokens in checks:
        err = must_contain(root, rel, tokens)
        if err:
            print(err)
            return 1

    for rel in [
        "scripts/orchestrator.py",
        "scripts/json_repair.py",
    ]:
        try:
            py_compile.compile(str(root / rel), doraise=True)
        except py_compile.PyCompileError as exc:
            print(f"{rel} compile failed: {exc}")
            return 1

    try:
        json.loads((root / "schemas/record.schema.json").read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"schemas/record.schema.json invalid: {exc}")
        return 1

    print("multi-agent-collab structure OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())