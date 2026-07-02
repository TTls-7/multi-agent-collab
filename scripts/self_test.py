#!/usr/bin/env python3
"""Self-test script for multi-agent collaboration protocol."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[0]))

from orchestrator import (
    validate_record,
    normalize_record,
    aggregate_records,
    arbitrate_conflict,
    detect_anomalies,
    generate_summary,
    load_record_schema,
)


def test_validate_record() -> bool:
    record = {
        "id": "TEST_001",
        "who": "master_test_01",
        "time": 1719600000,
        "event": "task_completed",
        "what": "Test task completed",
        "detail": {"result": "success"},
        "trace": {"parent_id": None, "session_id": "sess_001"}
    }
    errors = validate_record(record)
    if errors:
        print(f"FAIL: validate_record returned errors: {errors}")
        return False
    print("PASS: validate_record")
    return True


def test_normalize_record() -> bool:
    record = {"who": "master_test_01", "event": "task_completed"}
    normalized = normalize_record(record)
    
    required_fields = ["id", "who", "time", "event", "what", "detail", "trace"]
    for field in required_fields:
        if field not in normalized:
            print(f"FAIL: normalize_record missing field: {field}")
            return False
    
    if "parent_id" not in normalized["trace"] or "session_id" not in normalized["trace"]:
        print("FAIL: normalize_record trace missing fields")
        return False
    
    print("PASS: normalize_record")
    return True


def test_aggregate_records() -> bool:
    records = [
        {"id": "TASK_001", "who": "master_01", "time": 1719600001, "event": "task_completed"},
        {"id": "TASK_001", "who": "verifier_01", "time": 1719600002, "event": "task_completed"},
        {"id": "TASK_002", "who": "master_01", "time": 1719600003, "event": "task_completed"},
    ]
    
    aggregated = aggregate_records(records)
    
    if len(aggregated) != 2:
        print(f"FAIL: aggregate_records expected 2 groups, got {len(aggregated)}")
        return False
    
    if "TASK_001" not in aggregated or len(aggregated["TASK_001"]) != 2:
        print("FAIL: aggregate_records TASK_001 group incorrect")
        return False
    
    print("PASS: aggregate_records")
    return True


def test_arbitrate_conflict() -> bool:
    records = [
        {"id": "TASK_001", "time": 1719600001, "who": "master_01"},
        {"id": "TASK_001", "time": 1719600002, "who": "master_02"},
    ]
    
    winner = arbitrate_conflict(records)
    
    if winner.get("who") != "master_02":
        print(f"FAIL: arbitrate_conflict expected master_02, got {winner.get('who')}")
        return False
    
    print("PASS: arbitrate_conflict")
    return True


def test_detect_anomalies() -> bool:
    records = [
        {"id": "TASK_001", "who": "master_01", "time": 1719600000, "event": "task_processing"},
        {"id": "TASK_002", "who": "verifier_01", "time": 1719600000, "event": "summary"},
    ]
    
    anomalies = detect_anomalies(records)
    
    violation_count = sum(1 for a in anomalies if a["type"] == "protocol_violation")
    if violation_count != 1:
        print(f"FAIL: detect_anomalies expected 1 protocol_violation, got {violation_count}")
        return False
    
    print("PASS: detect_anomalies")
    return True


def test_generate_summary() -> bool:
    records = [
        {"id": "TASK_001", "who": "master_01", "time": 1719600001, "event": "task_completed",
         "what": "Task 1 completed", "detail": {}, "trace": {"parent_id": None, "session_id": "sess_001"}},
        {"id": "TASK_002", "who": "master_02", "time": 1719600002, "event": "task_processing",
         "what": "Task 2 processing", "detail": {}, "trace": {"parent_id": None, "session_id": "sess_001"}},
        {"id": "TASK_003", "who": "verifier_01", "time": 1719600003, "event": "task_failed",
         "what": "Task 3 failed", "detail": {}, "trace": {"parent_id": "TASK_001", "session_id": "sess_001"}},
    ]
    
    summary = generate_summary(records, "sess_001")
    
    if summary.get("event") != "summary":
        print(f"FAIL: generate_summary event should be 'summary', got {summary.get('event')}")
        return False
    
    detail = summary.get("detail", {})
    if len(detail.get("completed_tasks", [])) != 1:
        print(f"FAIL: generate_summary expected 1 completed task, got {len(detail.get('completed_tasks', []))}")
        return False
    
    if len(detail.get("active_tasks", [])) != 1:
        print(f"FAIL: generate_summary expected 1 active task, got {len(detail.get('active_tasks', []))}")
        return False
    
    print("PASS: generate_summary")
    return True


def test_load_schema() -> bool:
    try:
        schema = load_record_schema()
        if "properties" not in schema or "required" not in schema:
            print("FAIL: load_record_schema missing required fields")
            return False
        print("PASS: load_record_schema")
        return True
    except Exception as e:
        print(f"FAIL: load_record_schema error: {e}")
        return False


def main() -> int:
    tests = [
        test_validate_record,
        test_normalize_record,
        test_aggregate_records,
        test_arbitrate_conflict,
        test_detect_anomalies,
        test_generate_summary,
        test_load_schema,
    ]
    
    passed = 0
    failed = 0
    
    print("Running self-tests...\n")
    
    for test in tests:
        if test():
            passed += 1
        else:
            failed += 1
    
    print(f"\nResults: {passed} passed, {failed} failed")
    
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())