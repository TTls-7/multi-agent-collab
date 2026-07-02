 #!/usr/bin/env python3
"""Code-level orchestrator for multi-agent collaboration protocol.

This script does not call an LLM. It validates and routes JSON artifacts produced
by Master/Verifier/Manager nodes so flow control is deterministic instead of prompt-only.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import random
import re
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parents[1]

try:
    from json_repair import loads_repaired as _loads_repaired
    JSON_REPAIR_ENGINE = "bundled-module"
except Exception as exc:
    _json_repair_import_error = str(exc)
    _json_repair_path = ROOT_DIR / "scripts" / "json_repair.py"
    _spec = importlib.util.spec_from_file_location("multi_agent_json_repair", _json_repair_path)
    if _spec and _spec.loader:
        _module = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_module)
        _loads_repaired = getattr(_module, "loads_repaired")
        JSON_REPAIR_ENGINE = "bundled-file"
    else:
        _loads_repaired = None
        JSON_REPAIR_ENGINE = f"fallback:{_json_repair_import_error}"

AUDIT_LOG_LIMIT = 500
MAX_RETRIES = 3

EVENT_TYPES = {
    "task_started",
    "task_pending",
    "task_assigned",
    "task_processing",
    "task_completed",
    "task_failed",
    "task_blocked",
    "task_retrying",
    "task_merged",
    "task_agent_lost",
    "heartbeat",
    "checkpoint",
    "summary",
    "decision",
    "protocol_violation",
    "info",
    "error",
}

VERIFICATION_RESULTS = {"confirmed", "rejected", "partially_confirmed", "blocked"}


def repair_json_text(text: str) -> Any:
    if _loads_repaired is not None:
        return _loads_repaired(text)

    def strip_fences(t: str) -> str:
        t = t.strip()
        t = re.sub(r"^```(?:json)?\s*", "", t, flags=re.I)
        t = re.sub(r"\s*```$", "", t)
        return t.strip()

    def extract(t: str) -> str:
        t = strip_fences(t)
        starts = [i for i in [t.find("{"), t.find("[")] if i != -1]
        if not starts:
            raise ValueError("no JSON object or array start found")
        start = min(starts)
        open_ch = t[start]
        close_ch = "}" if open_ch == "{" else "]"
        depth = 0
        in_string = False
        escape = False
        for i in range(start, len(t)):
            ch = t[i]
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
                    return t[start:i + 1]
        raise ValueError("no balanced JSON object or array found")

    repaired = extract(text.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'"))
    repaired = re.sub(r",\s*([}\]])", r"\1", repaired)
    return json.loads(repaired)


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise SystemExit(f"file not found: {path}")
    except json.JSONDecodeError as exc:
        raise SystemExit(f"invalid json {path}: {exc}")


def dump_json(obj: Any, path: Optional[Path] = None) -> None:
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, text + "\n")
    else:
        print(text)


def atomic_write_text(path: Path, text: str) -> None:
    """Write text atomically to reduce state corruption from interrupted writes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp_name, path)
    finally:
        try:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        except OSError:
            pass


@contextmanager
def state_lock(path: Path, timeout: float = 10.0):
    """Advisory lock for state read-modify-write operations."""
    lock_path = path.with_suffix(path.suffix + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    fd: Optional[int] = None
    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"pid={os.getpid()} timestamp={utc_now()}\n".encode("utf-8"))
            break
        except FileExistsError:
            if stale_lock(lock_path):
                try:
                    os.unlink(lock_path)
                    continue
                except OSError:
                    pass
            if time.monotonic() >= deadline:
                raise SystemExit(f"state lock timeout: {lock_path}")
            time.sleep(0.05 + random.random() * 0.15)
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)
        try:
            os.unlink(lock_path)
        except FileNotFoundError:
            pass


def stale_lock(lock_path: Path, stale_after: float = 300.0) -> bool:
    try:
        text = lock_path.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"pid=(\d+)", text)
        if m and not pid_alive(int(m.group(1))):
            return True
        age = time.time() - lock_path.stat().st_mtime
        return age > stale_after
    except OSError:
        return False


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x1000, False, pid)
            if handle:
                kernel32.CloseHandle(handle)
                return True
            return False
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def append_audit(state: Dict[str, Any], event: str, **details: Any) -> None:
    log = state.setdefault("audit_log", [])
    if isinstance(log, list):
        log.append({"timestamp": utc_now(), "event": event, "details": no_empty(details)})
        if len(log) > AUDIT_LOG_LIMIT:
            del log[:-AUDIT_LOG_LIMIT]


def no_empty(value: Any) -> Any:
    """Replace empty strings/None with stable unknown values."""
    if value is None:
        return "unknown"
    if isinstance(value, str):
        return value if value.strip() else "unknown"
    if isinstance(value, list):
        return [no_empty(v) for v in value]
    if isinstance(value, dict):
        return {str(k): no_empty(v) for k, v in value.items()}
    return value


def validate_record(record: Dict[str, Any]) -> List[str]:
    """Validate a record against the 7-field data contract."""
    errors = []
    required_fields = ["id", "who", "time", "event", "what", "detail", "trace"]
    
    for field in required_fields:
        if field not in record:
            errors.append(f"missing required field: {field}")
    
    if "event" in record and record["event"] not in EVENT_TYPES:
        errors.append(f"invalid event type: {record['event']}")
    
    if "trace" in record and isinstance(record["trace"], dict):
        if "parent_id" not in record["trace"]:
            errors.append("trace.parent_id is required")
        if "session_id" not in record["trace"]:
            errors.append("trace.session_id is required")
    
    if "detail" in record and isinstance(record["detail"], dict):
        if "verification_result" in record["detail"]:
            if record["detail"]["verification_result"] not in VERIFICATION_RESULTS:
                errors.append(f"invalid verification_result: {record['detail']['verification_result']}")
    
    return errors


def normalize_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a record to conform to the data contract."""
    obj = no_empty(dict(record))
    
    obj.setdefault("id", f"REC_{int(time.time())}")
    obj.setdefault("who", "unknown_agent")
    obj.setdefault("time", int(time.time()))
    obj.setdefault("event", "info")
    obj.setdefault("what", "")
    obj.setdefault("detail", {})
    obj.setdefault("trace", {"parent_id": None, "session_id": f"sess_{int(time.time())}"})
    
    if isinstance(obj["trace"], dict):
        obj["trace"].setdefault("parent_id", None)
        obj["trace"].setdefault("session_id", f"sess_{int(time.time())}")
    
    return obj


def load_record_schema() -> Dict[str, Any]:
    """Load the record schema from schemas/record.schema.json."""
    schema_path = ROOT_DIR / "schemas" / "record.schema.json"
    return load_json(schema_path)


def validate_schema_object(obj: Dict[str, Any]) -> List[str]:
    """Validate a record against JSON schema."""
    try:
        from jsonschema import Draft202012Validator
    except Exception as exc:
        return [f"jsonschema dependency unavailable: {exc}"]
    
    schema = load_record_schema()
    validator = Draft202012Validator(schema)
    return [f"{'/'.join(map(str, err.absolute_path)) or '<root>'}: {err.message}" 
            for err in sorted(validator.iter_errors(obj), key=lambda e: list(e.absolute_path))]


def parse_agent_name(name: str) -> Dict[str, str]:
    """Parse agent name into role, task, and node_id."""
    match = re.match(r"(master|verifier|manager)_([^_]+)(?:_(\d+))?", name)
    if match:
        return {
            "role": match.group(1),
            "task": match.group(2),
            "node_id": match.group(3) or "01"
        }
    return {"role": "unknown", "task": "unknown", "node_id": "01"}


def aggregate_records(records: List[Dict[str, Any]], task_id: Optional[str] = None) -> Dict[str, Any]:
    """Aggregate records by task ID and sort by time."""
    if task_id:
        records = [r for r in records if r.get("id") == task_id or 
                   (isinstance(r.get("detail"), dict) and r["detail"].get("parent_id") == task_id)]
    
    aggregated = {}
    for record in records:
        rid = record.get("id", "unknown")
        if rid not in aggregated:
            aggregated[rid] = []
        aggregated[rid].append(record)
    
    for rid in aggregated:
        aggregated[rid].sort(key=lambda r: r.get("time", 0), reverse=True)
    
    return aggregated


def arbitrate_conflict(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Arbitrate conflicting records - return the one with latest timestamp."""
    if not records:
        return {}
    return max(records, key=lambda r: r.get("time", 0))


def detect_anomalies(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Detect anomalies: timeout, format errors, state conflicts, violations."""
    anomalies = []
    current_time = int(time.time())
    timeout_threshold = 300
    
    for record in records:
        errors = validate_record(record)
        if errors:
            anomalies.append({
                "type": "format_error",
                "record_id": record.get("id"),
                "agent": record.get("who"),
                "errors": errors
            })
        
        if record.get("event") == "task_processing":
            task_time = record.get("time", 0)
            if current_time - task_time > timeout_threshold:
                anomalies.append({
                    "type": "timeout",
                    "record_id": record.get("id"),
                    "agent": record.get("who"),
                    "task_time": task_time,
                    "timeout_seconds": current_time - task_time
                })
        
        agent_name = record.get("who", "")
        parsed = parse_agent_name(agent_name)
        if parsed["role"] == "verifier":
            if record.get("event") == "summary":
                anomalies.append({
                    "type": "protocol_violation",
                    "record_id": record.get("id"),
                    "agent": agent_name,
                    "reason": "Verifier wrote to summary zone"
                })
    
    return anomalies


def generate_summary(records: List[Dict[str, Any]], session_id: Optional[str] = None) -> Dict[str, Any]:
    """Generate a summary report from records."""
    if session_id:
        records = [r for r in records if isinstance(r.get("trace"), dict) and r["trace"].get("session_id") == session_id]
    
    aggregated = aggregate_records(records)
    
    agent_status = {}
    for rid, recs in aggregated.items():
        latest = recs[0]
        who = latest.get("who", "")
        event = latest.get("event", "")
        agent_status[who] = event
    
    completed = [rid for rid, recs in aggregated.items() if recs[0].get("event") == "task_completed"]
    failed = [rid for rid, recs in aggregated.items() if recs[0].get("event") == "task_failed"]
    blocked = [rid for rid, recs in aggregated.items() if recs[0].get("event") == "task_blocked"]
    active = [rid for rid, recs in aggregated.items() if recs[0].get("event") == "task_processing"]
    
    anomalies = detect_anomalies(records)
    
    return {
        "id": f"SUMMARY_{int(time.time())}",
        "who": "manager_aggregator",
        "time": int(time.time()),
        "event": "summary",
        "what": "Global status report",
        "detail": {
            "active_tasks": active,
            "completed_tasks": completed,
            "failed_tasks": failed,
            "blocked_tasks": blocked,
            "agent_status": agent_status,
            "total_records": len(records),
            "anomalies": anomalies,
            "next_action": "continue" if active else "complete"
        },
        "trace": {
            "parent_id": None,
            "session_id": session_id or "global"
        }
    }


@dataclass
class CollaborationState:
    """State container for multi-agent collaboration."""
    task_space: str = "default"
    session_id: str = ""
    records: List[Dict[str, Any]] = field(default_factory=list)
    agent_status: Dict[str, str] = field(default_factory=dict)
    phase: str = "init"
    next_action: str = "wait"
    audit_log: List[Dict[str, Any]] = field(default_factory=list)
    
    @property
    def master_nodes(self) -> List[str]:
        return [name for name in self.agent_status if name.startswith("master_")]
    
    @property
    def verifier_nodes(self) -> List[str]:
        return [name for name in self.agent_status if name.startswith("verifier_")]


def load_state(path: Path) -> CollaborationState:
    """Load collaboration state from JSON file."""
    data = load_json(path)
    return CollaborationState(
        task_space=data.get("task_space", "default"),
        session_id=data.get("session_id", ""),
        records=data.get("records", []),
        agent_status=data.get("agent_status", {}),
        phase=data.get("phase", "init"),
        next_action=data.get("next_action", "wait"),
        audit_log=data.get("audit_log", [])
    )


def save_state(state: CollaborationState, path: Path) -> None:
    """Save collaboration state to JSON file."""
    data = {
        "task_space": state.task_space,
        "session_id": state.session_id,
        "records": state.records,
        "agent_status": state.agent_status,
        "phase": state.phase,
        "next_action": state.next_action,
        "audit_log": state.audit_log,
        "_meta": {
            "version": "1.0",
            "timestamp": utc_now()
        }
    }
    dump_json(data, path)


def cmd_init_state(args: argparse.Namespace) -> None:
    """Initialize a new collaboration state."""
    session_id = f"sess_{int(time.time())}"
    state = CollaborationState(
        task_space=args.task_space or f"project_{datetime.now().strftime('%Y%m%d')}",
        session_id=session_id,
        phase="active",
        next_action="start_agents"
    )
    append_audit(state.__dict__, "init_state", task_space=state.task_space, session_id=session_id)
    save_state(state, Path(args.output))
    dump_json({
        "status": "initialized",
        "task_space": state.task_space,
        "session_id": session_id,
        "phase": state.phase
    })


def cmd_validate_record(args: argparse.Namespace) -> None:
    """Validate a record against the data contract."""
    record = load_json(Path(args.input))
    contract_errors = validate_record(record)
    schema_errors = validate_schema_object(record)
    
    if contract_errors or schema_errors:
        result = {
            "valid": False,
            "contract_errors": contract_errors,
            "schema_errors": schema_errors
        }
        if args.output:
            dump_json(result, Path(args.output))
        else:
            dump_json(result)
        raise SystemExit(1)
    
    dump_json({"valid": True, "contract_errors": [], "schema_errors": []}, 
              Path(args.output) if args.output else None)


def cmd_normalize_record(args: argparse.Namespace) -> None:
    """Normalize a record to conform to the data contract."""
    record = load_json(Path(args.input))
    normalized = normalize_record(record)
    dump_json(normalized, Path(args.output) if args.output else None)


def cmd_repair_json(args: argparse.Namespace) -> None:
    """Repair malformed JSON."""
    raw = Path(args.input).read_text(encoding="utf-8-sig")
    obj = repair_json_text(raw)
    dump_json(obj, Path(args.output) if args.output else None)


def cmd_add_record(args: argparse.Namespace) -> None:
    """Add a record to the collaboration state."""
    record = load_json(Path(args.record))
    normalized = normalize_record(record)
    
    state_path = Path(args.state)
    with state_lock(state_path):
        state = load_state(state_path)
        state.records.append(normalized)
        
        who = normalized.get("who", "")
        event = normalized.get("event", "")
        state.agent_status[who] = event
        
        append_audit(state.__dict__, "add_record", record_id=normalized.get("id"),
                     agent=who, agent_event=event)
        save_state(state, state_path)
    
    dump_json({"added": True, "record_id": normalized.get("id")})


def cmd_read_records(args: argparse.Namespace) -> None:
    """Read records from the collaboration state."""
    state = load_state(Path(args.state))
    records = state.records

    if args.since is not None:
        records = [r for r in records if r.get("time", 0) > args.since]
    if args.filter_who:
        records = [r for r in records if r.get("who") == args.filter_who]
    if args.filter_event:
        records = [r for r in records if r.get("event") == args.filter_event]
    if args.limit:
        records = records[:args.limit]

    records.sort(key=lambda r: r.get("time", 0), reverse=True)
    dump_json(records)


def cmd_generate_summary(args: argparse.Namespace) -> None:
    """Generate a summary report from records."""
    state = load_state(Path(args.state))
    summary = generate_summary(state.records, args.session_id)
    dump_json(summary, Path(args.output) if args.output else None)


def cmd_detect_anomalies(args: argparse.Namespace) -> None:
    """Detect anomalies in records."""
    state = load_state(Path(args.state))
    anomalies = detect_anomalies(state.records)
    dump_json({"anomalies": anomalies, "count": len(anomalies)})


def cmd_arbitrate(args: argparse.Namespace) -> None:
    """Arbitrate conflicting records."""
    state = load_state(Path(args.state))

    records = state.records
    if args.task_id:
        records = [r for r in records if r.get("id") == args.task_id]
    
    aggregated = aggregate_records(records)
    decisions = {}
    
    for rid, recs in aggregated.items():
        if len(recs) > 1:
            winner = arbitrate_conflict(recs)
            decisions[rid] = {
                "winner": winner,
                "candidates": len(recs),
                "rationale": "latest timestamp"
            }
    
    dump_json({"decisions": decisions, "total_conflicts": len(decisions)})


def cmd_list_tasks(args: argparse.Namespace) -> None:
    """List available task spaces."""
    state_dir = ROOT_DIR / "state"
    task_spaces = []
    
    if state_dir.exists():
        for file in state_dir.glob("*.json"):
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                task_spaces.append(data.get("task_space", file.stem))
            except:
                task_spaces.append(file.stem)
    
    dump_json({"task_spaces": list(set(task_spaces))})


def cmd_create_task_space(args: argparse.Namespace) -> None:
    """Create a new task space."""
    task_name = args.task_name
    output_path = ROOT_DIR / "state" / f"{task_name}.json"
    
    session_id = f"sess_{int(time.time())}"
    state = CollaborationState(
        task_space=task_name,
        session_id=session_id,
        phase="active",
        next_action="start_agents"
    )
    append_audit(state.__dict__, "create_task_space", task_space=task_name)
    save_state(state, output_path)
    
    dump_json({
        "success": True,
        "task_space": task_name,
        "session_id": session_id,
        "path": str(output_path)
    })


def cmd_check_status(args: argparse.Namespace) -> None:
    """Check the status of the collaboration."""
    state = load_state(Path(args.state))

    summary = generate_summary(state.records, state.session_id)

    dump_json({
        "task_space": state.task_space,
        "session_id": state.session_id,
        "phase": state.phase,
        "next_action": state.next_action,
        "master_nodes": state.master_nodes,
        "verifier_nodes": state.verifier_nodes,
        "total_records": len(state.records),
        "summary": summary["detail"]
    })


def cmd_merge_outputs(args: argparse.Namespace) -> None:
    """Merge completed Master outputs into a final deliverable.

    Pre-merge checks:
    - All Master tasks must have task_completed events
    - No outstanding task_failed / task_blocked without resolution
    - (Verification check is advisory only at code level; LLM judges quality)
    """
    state_path = Path(args.state)
    with state_lock(state_path):
        state = load_state(state_path)
        records = state.records

    # --- Collect completed Master tasks ---
    completed_masters: Dict[str, Dict[str, Any]] = {}
    failed_tasks: List[str] = []
    blocked_tasks: List[str] = []
    processing_tasks: List[str] = []

    for rec in records:
        event = rec.get("event", "")
        rid = rec.get("id", "")
        who = rec.get("who", "")

        if event == "task_completed" and who.startswith("master_"):
            completed_masters[rid] = rec
        elif event == "task_failed":
            failed_tasks.append(rid)
        elif event == "task_blocked":
            blocked_tasks.append(rid)
        elif event == "task_processing" and who.startswith("master_"):
            processing_tasks.append(rid)

    # --- Pre-merge validation ---
    errors = []
    if processing_tasks:
        errors.append(f"Tasks still processing: {processing_tasks}")
    if blocked_tasks:
        errors.append(f"Tasks blocked: {blocked_tasks}")

    # Allow --force to skip validation
    if errors and not args.force:
        result = {
            "merge_possible": False,
            "errors": errors,
            "completed_masters": list(completed_masters.keys()),
            "failed_tasks": failed_tasks,
            "blocked_tasks": blocked_tasks,
            "processing_tasks": processing_tasks,
            "hint": "Use --force to merge anyway, or resolve blocking issues first"
        }
        dump_json(result, Path(args.output) if args.output else None)
        return

    # --- Sort completed tasks by id for deterministic ordering ---
    sorted_task_ids = sorted(completed_masters.keys())
    ordered_outputs = [completed_masters[tid] for tid in sorted_task_ids]

    # --- Collect Verifier verification results ---
    verification_results: Dict[str, str] = {}
    for rec in records:
        if rec.get("event") == "task_completed" and rec.get("who", "").startswith("verifier_"):
            parent_id = rec.get("trace", {}).get("parent_id", "")
            vresult = rec.get("detail", {}).get("verification_result", "unknown")
            if parent_id:
                verification_results[parent_id] = vresult

    # --- Content-level overlap / conflict detection ---
    overlaps: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, Any]] = []
    deduped_task_ids: List[str] = list(sorted_task_ids)  # will shrink on dedup

    result_map: Dict[str, str] = {}
    for tid in sorted_task_ids:
        result_text = str(completed_masters[tid].get("detail", {}).get("result", ""))
        result_map[tid] = result_text

    checked_pairs: set = set()
    for i, tid_a in enumerate(sorted_task_ids):
        for tid_b in sorted_task_ids[i + 1:]:
            pair_key = (tid_a, tid_b)
            if pair_key in checked_pairs:
                continue
            checked_pairs.add(pair_key)

            text_a = result_map.get(tid_a, "")
            text_b = result_map.get(tid_b, "")

            if not text_a or not text_b:
                continue

            # Identical content → deduplicate
            if text_a == text_b:
                # Keep the one verified as confirmed; otherwise keep earlier id
                keep = tid_a
                drop = tid_b
                va = verification_results.get(tid_a, "unverified")
                vb = verification_results.get(tid_b, "unverified")
                if vb == "confirmed" and va != "confirmed":
                    keep, drop = tid_b, tid_a
                overlaps.append({
                    "tasks": [tid_a, tid_b],
                    "type": "identical",
                    "resolution": f"deduplicated, kept {keep}",
                    "kept": keep,
                    "dropped": drop,
                })
                if drop in deduped_task_ids:
                    deduped_task_ids.remove(drop)

            # Conflicting content (same task, different masters via same id prefix)
            elif tid_a.split("_")[0] == tid_b.split("_")[0] and text_a != text_b:
                va = verification_results.get(tid_a, "unverified")
                vb = verification_results.get(tid_b, "unverified")
                # Prefer verified-as-confirmed version
                if va == "confirmed" and vb != "confirmed":
                    winner, loser = tid_a, tid_b
                elif vb == "confirmed" and va != "confirmed":
                    winner, loser = tid_b, tid_a
                else:
                    # Fall back to latest timestamp
                    ta = completed_masters[tid_a].get("time", 0)
                    tb = completed_masters[tid_b].get("time", 0)
                    winner, loser = (tid_a, tid_b) if ta >= tb else (tid_b, tid_a)
                conflicts.append({
                    "tasks": [tid_a, tid_b],
                    "type": "conflicting",
                    "resolution": f"prefer {winner} (verified={verification_results.get(winner, 'unverified')})",
                    "winner": winner,
                    "loser": loser,
                })
                if loser in deduped_task_ids:
                    deduped_task_ids.remove(loser)

            # Overlapping content (one is substring of another → keep more complete)
            elif text_a in text_b or text_b in text_a:
                longer = tid_b if len(text_b) > len(text_a) else tid_a
                shorter = tid_a if longer == tid_b else tid_b
                overlaps.append({
                    "tasks": [tid_a, tid_b],
                    "type": "overlapping",
                    "resolution": f"kept more complete version {longer}",
                    "kept": longer,
                    "dropped": shorter,
                })
                if shorter in deduped_task_ids:
                    deduped_task_ids.remove(shorter)

    # Rebuild ordered outputs from deduped list
    final_task_ids = [tid for tid in sorted_task_ids if tid in deduped_task_ids]
    final_outputs = [completed_masters[tid] for tid in final_task_ids]

    # --- Build merge record ---
    merge_record = {
        "id": f"MERGE_{int(time.time())}",
        "who": "manager_merge",
        "time": int(time.time()),
        "event": "task_merged",
        "what": "Final deliverable merged from all Master outputs",
        "detail": {
            "source_tasks": sorted_task_ids,
            "source_masters": list({completed_masters[tid].get("who", "") for tid in sorted_task_ids}),
            "verification_status": {
                tid: verification_results.get(tid, "unverified") for tid in sorted_task_ids
            },
            "overlaps": overlaps,
            "conflicts": conflicts,
            "overlap_resolved": len(overlaps),
            "conflicts_resolved": len(conflicts),
            "merge_order": final_task_ids,
            "deduped_from": [tid for tid in sorted_task_ids if tid not in deduped_task_ids],
            "output_location": "summary zone",
            "forced": bool(errors and args.force),
            "status": "delivered",
            "outputs": [
                {
                    "task_id": rec.get("id"),
                    "master": rec.get("who"),
                    "result_summary": rec.get("detail", {}).get("result", "")[:200],
                }
                for rec in final_outputs
            ]
        },
        "trace": {
            "parent_id": None,
            "session_id": records[0].get("trace", {}).get("session_id", "global") if records else "global"
        }
    }

    # --- Write merge record back to state ---
    if not args.dry_run:
        with state_lock(state_path):
            state = load_state(state_path)
            state.records.append(merge_record)
            state.phase = "merged"
            state.next_action = "deliver"
            append_audit(state.__dict__, "merge_outputs",
                         source_tasks=sorted_task_ids, forced=bool(errors and args.force))
            save_state(state, state_path)

    dump_json(merge_record, Path(args.output) if args.output else None)


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-Agent Collaboration Orchestrator")
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    subparsers.add_parser("version", help="Show version")
    
    p_init = subparsers.add_parser("init-state", help="Initialize collaboration state")
    p_init.add_argument("--task-space", help="Task space name")
    p_init.add_argument("-o", "--output", required=True, help="Output state file path")
    
    p_validate = subparsers.add_parser("validate-record", help="Validate a record")
    p_validate.add_argument("input", help="Input record JSON file")
    p_validate.add_argument("-o", "--output", help="Output validation results")
    
    p_normalize = subparsers.add_parser("normalize-record", help="Normalize a record")
    p_normalize.add_argument("input", help="Input record JSON file")
    p_normalize.add_argument("-o", "--output", help="Output normalized record")
    
    p_repair = subparsers.add_parser("repair-json", help="Repair malformed JSON")
    p_repair.add_argument("input", help="Input file with malformed JSON")
    p_repair.add_argument("-o", "--output", help="Output repaired JSON")
    
    p_add = subparsers.add_parser("add-record", help="Add a record to state")
    p_add.add_argument("--state", required=True, help="State file path")
    p_add.add_argument("--record", required=True, help="Record JSON file")
    
    p_read = subparsers.add_parser("read-records", help="Read records from state")
    p_read.add_argument("--state", required=True, help="State file path")
    p_read.add_argument("--filter-who", help="Filter by agent name")
    p_read.add_argument("--filter-event", help="Filter by event type")
    p_read.add_argument("--since", type=int, help="Only return records with time > this unix timestamp (incremental read)")
    p_read.add_argument("--limit", type=int, help="Maximum records to return")
    
    p_summary = subparsers.add_parser("generate-summary", help="Generate summary report")
    p_summary.add_argument("--state", required=True, help="State file path")
    p_summary.add_argument("--session-id", help="Filter by session ID")
    p_summary.add_argument("-o", "--output", help="Output summary file")
    
    p_anomalies = subparsers.add_parser("detect-anomalies", help="Detect anomalies")
    p_anomalies.add_argument("--state", required=True, help="State file path")
    
    p_arbitrate = subparsers.add_parser("arbitrate", help="Arbitrate conflicts")
    p_arbitrate.add_argument("--state", required=True, help="State file path")
    p_arbitrate.add_argument("--task-id", help="Task ID to arbitrate")
    
    p_list = subparsers.add_parser("list-tasks", help="List task spaces")
    
    p_create = subparsers.add_parser("create-task-space", help="Create task space")
    p_create.add_argument("task_name", help="Task space name")
    
    p_status = subparsers.add_parser("check-status", help="Check collaboration status")
    p_status.add_argument("--state", required=True, help="State file path")

    p_merge = subparsers.add_parser("merge-outputs", help="Merge completed Master outputs into final deliverable")
    p_merge.add_argument("--state", required=True, help="State file path")
    p_merge.add_argument("-o", "--output", help="Output merge record file")
    p_merge.add_argument("--force", action="store_true", help="Force merge even with blocked/processing tasks")
    p_merge.add_argument("--dry-run", action="store_true", help="Preview merge without writing to state")
    
    args = parser.parse_args()
    
    if args.command == "version":
        print("multi-agent-collab orchestrator v1.0")
        return
    
    commands = {
        "init-state": cmd_init_state,
        "validate-record": cmd_validate_record,
        "normalize-record": cmd_normalize_record,
        "repair-json": cmd_repair_json,
        "add-record": cmd_add_record,
        "read-records": cmd_read_records,
        "generate-summary": cmd_generate_summary,
        "detect-anomalies": cmd_detect_anomalies,
        "arbitrate": cmd_arbitrate,
        "list-tasks": cmd_list_tasks,
        "create-task-space": cmd_create_task_space,
        "check-status": cmd_check_status,
        "merge-outputs": cmd_merge_outputs,
    }
    
    if args.command in commands:
        commands[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()