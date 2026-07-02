#!/usr/bin/env python3
"""Smoke tests for multi-agent collaboration protocol."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]


def run_cmd(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Run a command and return the result."""
    return subprocess.run(cmd, **kwargs, text=True, capture_output=True)


def test_orchestrator_help() -> bool:
    """Test orchestrator help output."""
    result = run_cmd([sys.executable, str(ROOT_DIR / "scripts" / "orchestrator.py"), "--help"])
    if result.returncode != 0:
        print(f"FAIL: orchestrator --help failed: {result.stderr}")
        return False
    print("PASS: orchestrator --help")
    return True


def test_init_state() -> bool:
    """Test state initialization."""
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        output_path = f.name
    
    try:
        result = run_cmd([
            sys.executable, str(ROOT_DIR / "scripts" / "orchestrator.py"),
            "init-state", "--task-space", "test_project", "-o", output_path
        ])
        if result.returncode != 0:
            print(f"FAIL: init-state failed: {result.stderr}")
            return False
        
        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        if data.get("task_space") != "test_project":
            print(f"FAIL: task_space mismatch: {data.get('task_space')}")
            return False
        
        print("PASS: init-state")
        return True
    finally:
        Path(output_path).unlink(missing_ok=True)


def test_validate_record() -> bool:
    """Test record validation."""
    valid_record = {
        "id": "TEST_001",
        "who": "master_test_01",
        "time": 1719600000,
        "event": "task_completed",
        "what": "Test task",
        "detail": {},
        "trace": {"parent_id": None, "session_id": "sess_001"}
    }
    
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w") as f:
        json.dump(valid_record, f)
        input_path = f.name
    
    try:
        result = run_cmd([
            sys.executable, str(ROOT_DIR / "scripts" / "orchestrator.py"),
            "validate-record", input_path
        ])
        if result.returncode != 0:
            print(f"FAIL: validate-record failed: {result.stderr}")
            return False
        
        output = json.loads(result.stdout)
        if not output.get("valid"):
            print(f"FAIL: record should be valid: {output}")
            return False
        
        print("PASS: validate-record")
        return True
    finally:
        Path(input_path).unlink(missing_ok=True)


def test_normalize_record() -> bool:
    """Test record normalization."""
    minimal_record = {"who": "master_test_01", "event": "task_completed"}
    
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w") as f:
        json.dump(minimal_record, f)
        input_path = f.name
    
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        output_path = f.name
    
    try:
        result = run_cmd([
            sys.executable, str(ROOT_DIR / "scripts" / "orchestrator.py"),
            "normalize-record", input_path, "-o", output_path
        ])
        if result.returncode != 0:
            print(f"FAIL: normalize-record failed: {result.stderr}")
            return False
        
        with open(output_path, "r", encoding="utf-8") as f:
            normalized = json.load(f)
        
        required_fields = ["id", "who", "time", "event", "what", "detail", "trace"]
        for field in required_fields:
            if field not in normalized:
                print(f"FAIL: normalized record missing field: {field}")
                return False
        
        print("PASS: normalize-record")
        return True
    finally:
        Path(input_path).unlink(missing_ok=True)
        Path(output_path).unlink(missing_ok=True)


def test_list_tasks() -> bool:
    """Test listing task spaces."""
    result = run_cmd([
        sys.executable, str(ROOT_DIR / "scripts" / "orchestrator.py"),
        "list-tasks"
    ])
    if result.returncode != 0:
        print(f"FAIL: list-tasks failed: {result.stderr}")
        return False
    
    try:
        output = json.loads(result.stdout)
        if "task_spaces" not in output:
            print(f"FAIL: task_spaces missing: {output}")
            return False
    except json.JSONDecodeError:
        print(f"FAIL: invalid JSON output: {result.stdout}")
        return False
    
    print("PASS: list-tasks")
    return True


def test_self_test() -> bool:
    """Run the self-test script."""
    result = run_cmd([
        sys.executable, str(ROOT_DIR / "scripts" / "self_test.py")
    ])
    if result.returncode != 0:
        print(f"FAIL: self_test failed: {result.stderr}")
        print(result.stdout)
        return False
    
    print("PASS: self_test")
    return True


def test_validate_structure() -> bool:
    """Test structure validation."""
    result = run_cmd([
        sys.executable, str(ROOT_DIR / "scripts" / "validate_structure.py")
    ])
    if result.returncode != 0:
        print(f"FAIL: validate_structure failed: {result.stderr}")
        return False
    
    print("PASS: validate_structure")
    return True


def main() -> int:
    tests = [
        test_orchestrator_help,
        test_init_state,
        test_validate_record,
        test_normalize_record,
        test_list_tasks,
        test_self_test,
        test_validate_structure,
    ]
    
    passed = 0
    failed = 0
    
    print("Running smoke tests...\n")
    
    for test in tests:
        if test():
            passed += 1
        else:
            failed += 1
    
    print(f"\nResults: {passed} passed, {failed} failed")
    
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())