#!/usr/bin/env python3
"""JSON repair utility for multi-agent collaboration protocol.

This script is bundled and loaded by orchestrator.py when the json_repair package is not available.
"""
from __future__ import annotations

import json
import re
from typing import Any


def loads_repaired(text: str) -> Any:
    """Attempt to repair and parse malformed JSON."""
    text = text.strip()
    
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*```$", "", text)
    
    starts = [i for i in [text.find("{"), text.find("[")] if i != -1]
    if not starts:
        raise ValueError("no JSON object or array start found")
    start = min(starts)
    open_ch = text[start]
    close_ch = "}" if open_ch == "{" else "]"
    
    depth = 0
    in_string = False
    escape = False
    end = start
    
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    
    extracted = text[start:end]
    
    extracted = re.sub(r",\s*([}\]])", r"\1", extracted)
    
    try:
        return json.loads(extracted)
    except json.JSONDecodeError as exc:
        raise ValueError(f"failed to parse repaired JSON: {exc}") from exc


def main() -> None:
    import sys
    if len(sys.argv) < 2:
        print("Usage: python json_repair.py <input_file> [output_file]", file=sys.stderr)
        sys.exit(1)
    
    input_path = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) > 2 else None
    
    try:
        with open(input_path, "r", encoding="utf-8") as f:
            text = f.read()
        
        obj = loads_repaired(text)
        
        if output_path:
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=2)
        else:
            print(json.dumps(obj, ensure_ascii=False, indent=2))
    
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()