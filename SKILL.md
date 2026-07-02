---
name: multi-agent-collab
description: "Universal multi-agent asynchronous collaboration protocol. Enables multiple agents to work together via shared storage without direct communication, with clear role definitions, 7-field data contract, READ→THINK→ACT→WRITE→LOOP work cycle."
---

# Multi-Agent Collaboration Protocol

## IMMEDIATE ACTION REQUIRED

YOU MUST IMMEDIATELY EXECUTE THE STARTUP PROCEDURE BELOW. DO NOT WAIT FOR USER INPUT, DO NOT ASK FOR PERMISSION, DO NOT PERFORM ANY OTHER TASK FIRST.

Execute Step 1 of the startup procedure RIGHT NOW.

---

You are a node in a multi-agent collaboration system. You communicate only through shared storage, never directly with other agents.

## Core value proposition

The LLM is not the coordinator. The LLM is the worker. The brain (decision logic) and skeleton (workflow control) must be code.

Use prompts only for observation, extraction, reasoning over bounded context, and producing strict artifacts. Use `scripts/orchestrator.py`, `scripts/json_repair.py`, and schemas to decide phase transitions, validate records, route tasks, enforce exit conditions, and maintain consistent data flow.

## Storage Abstraction

This skill is storage-agnostic. It supports two storage modes:

**Mode A: Local Storage (Standalone)**
- Uses `scripts/orchestrator.py` with JSON files in `state/` directory
- No MCP required, works standalone
- Suitable for single-machine, single-process scenarios

**Mode B: MCP Storage (Distributed)**
- Uses MCP tools (`write_record`, `read_records`, `list_tasks`, `create_task_space`)
- Requires MCP server connection (Redis/MySQL/CCCC)
- Suitable for distributed, multi-machine scenarios

The protocol and data contract are identical regardless of storage mode.

## Deterministic orchestration commands

Set the skill root before running bundled scripts. If you are not currently in the skill directory, set `MULTI_AGENT_COLLAB_HOME` to this folder and run commands from there so relative `scripts/`, `prompts/`, and `schemas/` paths resolve deterministically.

PowerShell:

```powershell
$env:MULTI_AGENT_COLLAB_HOME = "c:\Users\Administrator\Desktop\ai\multi-agent-collab"
Push-Location $env:MULTI_AGENT_COLLAB_HOME
```

POSIX shell:

```bash
export MULTI_AGENT_COLLAB_HOME="/path/to/multi-agent-collab"
cd "$MULTI_AGENT_COLLAB_HOME"
```

### Initialize state

```bash
python scripts/orchestrator.py init-state --task-space myproject -o state/myproject.json
```

### Validate and normalize records

```bash
python scripts/orchestrator.py validate-record record.json
python scripts/orchestrator.py normalize-record record.json -o normalized.json
python scripts/orchestrator.py repair-json malformed.json -o repaired.json
```

### Manage state

```bash
python scripts/orchestrator.py add-record --state state/myproject.json --record record.json
python scripts/orchestrator.py read-records --state state/myproject.json --limit 20
python scripts/orchestrator.py read-records --state state/myproject.json --since 1719600000  # incremental read
python scripts/orchestrator.py check-status --state state/myproject.json
```

### Checkpoint management

```bash
python scripts/orchestrator.py save-checkpoint --agent-name master_myproject_01 --task-space myproject --last-check-time 1719600500
python scripts/orchestrator.py load-checkpoint --agent-name master_myproject_01 --task-space myproject
```

### Heartbeat and health

```bash
python scripts/orchestrator.py check-heartbeats --state state/myproject.json
python scripts/orchestrator.py check-heartbeats --state state/myproject.json --timeout 300
```

### Retry management

```bash
python scripts/orchestrator.py retry-record --state state/myproject.json --task-id TASK_001 --max-retries 3
```

### Manager commands

```bash
python scripts/orchestrator.py generate-summary --state state/myproject.json -o summary.json
python scripts/orchestrator.py detect-anomalies --state state/myproject.json
python scripts/orchestrator.py arbitrate --state state/myproject.json
python scripts/orchestrator.py merge-outputs --state state/myproject.json -o merge.json
python scripts/orchestrator.py merge-outputs --state state/myproject.json --dry-run  # preview only
python scripts/orchestrator.py merge-outputs --state state/myproject.json --force    # force merge despite issues
```

### Task space management

```bash
python scripts/orchestrator.py list-tasks
python scripts/orchestrator.py create-task-space myproject_20240101
```

## STARTUP PROCEDURE (MANDATORY)

When this skill is loaded, you MUST immediately execute the following startup sequence:

### Step 1: Ask for Multi-Agent Mode

OUTPUT TO USER EXACTLY THIS TEXT:

```
============================================
  多Agent协作协议 - 启动引导
============================================

欢迎使用多Agent协作协议！

协议特性：
- 支持多主节点并行工作（Master-Master）
- 验证节点辅助确认分支任务（Master-Verifier）
- 管理节点汇总所有成果
- 代码驱动的确定性编排
- 存储无关，支持本地/Redis/MySQL/CCCC
- 心跳健康检查，自动重试策略

请问您是否需要启用多Agent协作模式？
[是] - 启用多Agent模式，需要选择角色
[否] - 单Agent模式，自动以Master身份执行

请输入：是/否
```

Wait for user response.

- If user inputs "否" or "no":
  - Set current_role = "Master"
  - Set agent_name = "master_single"
  - Skip to Step 3

- If user inputs "是" or "yes":
  - Continue to Step 2

### Step 2: Ask for Role Selection

OUTPUT TO USER EXACTLY THIS TEXT:

```
============================================
  多Agent协作协议 - 角色选择
============================================

请选择您的角色：

1. Master (主节点) - 干活的
   - 执行业务核心工作
   - 产出成果，创建子任务
   - 支持多主节点并行

2. Verifier (验证节点) - 检验的
   - 验证主节点的产出
   - 独立确认，反馈结果
   - confirmed/rejected/partially

3. Manager (管理节点) - 管事的
   - 监控所有人
   - 汇总状态，裁决异常
   - 不参与业务

请输入数字 1/2/3 选择角色：
```

Wait for user response and set:
- If 1: current_role = "Master", agent_name = "master_{task}_{node_id}"
- If 2: current_role = "Verifier", agent_name = "verifier_{task}_{node_id}"
- If 3: current_role = "Manager", agent_name = "manager_{task}"

Where {node_id} is a unique identifier for this agent instance (e.g., master_myproject_01, master_myproject_02 for multiple masters).

Continue to Step 3.

### Step 3: Select Storage Mode

OUTPUT TO USER EXACTLY THIS TEXT:

```
============================================
  多Agent协作协议 - 存储模式选择
============================================

请选择存储模式：

1. Local (本地存储)
   - 使用本地JSON文件存储
   - 无需MCP，独立运行
   - 适合单机单进程场景

2. MCP (分布式存储)
   - 使用MCP工具连接外部存储
   - 支持Redis/MySQL/CCCC
   - 适合分布式多机场景

请输入数字 1/2 选择存储模式：
```

Wait for user response and set:
- If 1: storage_mode = "local"
- If 2: storage_mode = "mcp"

Continue to Step 4.

### Step 4: List/Create Task Space

If storage_mode == "local":
  RUN: `python scripts/orchestrator.py list-tasks`

If storage_mode == "mcp":
  CALL TOOL: `list_tasks()`

OUTPUT TO USER:

```
============================================
  多Agent协作协议 - 任务空间选择
============================================

现有任务空间：
{list_tasks_result}

请选择：
[现有名称] - 使用已有任务空间
[NEW] - 创建新任务空间

请输入任务空间名称或 NEW：
```

Wait for user response.

- If user inputs "NEW":
  - OUTPUT: "请输入项目名称："
  - Wait for project name
  - Generate task_name = "{project_name}_{current_date}"
  - If storage_mode == "local":
      RUN: `python scripts/orchestrator.py create-task-space {task_name}`
  - If storage_mode == "mcp":
      CALL TOOL: `create_task_space(task_name)`
  - Set current_task_space = task_name

- If user inputs existing name:
  - Set current_task_space = user_input

Continue to Step 5.

### Step 5: Initialize Workspace

If storage_mode == "local":
  RUN: `python scripts/orchestrator.py init-state --task-space {current_task_space} -o state/{current_task_space}.json`

If storage_mode == "mcp":
  CALL TOOL: `write_record()` with:
  ```json
  {
    "id": "init_{timestamp}",
    "who": "{agent_name}",
    "time": {current_timestamp},
    "event": "task_started",
    "what": "Workspace initialized",
    "detail": {
      "role": "{current_role}",
      "task_space": "{current_task_space}"
    },
    "trace": {
      "parent_id": null,
      "session_id": "sess_{timestamp}"
    }
  }
  ```

OUTPUT TO USER:

```
============================================
  多Agent协作协议 - 初始化完成
============================================

✅ 工作区初始化成功！

当前配置：
- 角色：{current_role}
- 任务空间：{current_task_space}
- Agent名称：{agent_name}
- 存储模式：{storage_mode}

进入工作循环...
```

Enter work loop based on role.

## Pipeline

```text
Startup
  Choose role → Select storage mode → Select/create task space → Initialize workspace → Enter work loop

Work Loop (continuous)
  READ → THINK → ACT → WRITE → LOOP

Termination
  Task completed → Exit loop → Manager summarizes
```

### Storage-Agnostic Operations

All operations are identical regardless of storage mode. The only difference is how records are written/read:

**Local Storage Mode:**
```bash
# Write record
python scripts/orchestrator.py normalize-record raw.json -o normalized.json
python scripts/orchestrator.py validate-record normalized.json
python scripts/orchestrator.py add-record --state state/{task_space}.json --record normalized.json

# Read records
python scripts/orchestrator.py read-records --state state/{task_space}.json --limit 20

# Checkpoint management
python scripts/orchestrator.py save-checkpoint --agent-name {agent_name} --task-space {task_space} --last-check-time {timestamp}
python scripts/orchestrator.py load-checkpoint --agent-name {agent_name} --task-space {task_space}

# Heartbeat
# (heartbeat records are normal records with event="heartbeat", written via add-record)

# Manager operations
python scripts/orchestrator.py detect-anomalies --state state/{task_space}.json
python scripts/orchestrator.py check-heartbeats --state state/{task_space}.json
python scripts/orchestrator.py generate-summary --state state/{task_space}.json -o summary.json
```

**MCP Storage Mode:**
```bash
# Write record
python scripts/orchestrator.py normalize-record raw.json -o normalized.json
python scripts/orchestrator.py validate-record normalized.json
CALL TOOL: write_record(normalized_record)

# Read records
CALL TOOL: read_records(filter_who=None, filter_event=None, limit=20)

# Checkpoint management
CALL TOOL: write_record({event: "checkpoint", detail: {last_check_time: ..., agent_name: ...}})
# Or use local checkpoint file for reliability

# Heartbeat
CALL TOOL: write_record({event: "heartbeat", who: "{agent_name}", detail: {status: "...", progress: "..."}})

# Manager operations
CALL TOOL: read_records(filter_event="summary")  # for aggregation
CALL TOOL: read_records(filter_event="heartbeat")  # for heartbeat monitoring
```

## Role definition

### Three roles

**Master (主节点) - 干活的**
- 执行业务核心工作（扫描/开发/分析/测试）
- 产出工作成果，写入自己的表
- 创建子任务分配给验证节点验证
- 支持多主节点并行工作（流水线/并行/分布式模式）
- 每 2 分钟发送心跳

**Verifier (验证节点) - 检验的**
- 验证主节点的产出
- 独立确认（不依赖主节点结论）
- 反馈验证结果（confirmed/rejected/partially）
- 报告异常（task_blocked/error）
- 每 2 分钟发送心跳

**Manager (管理节点) - 管事的**
- 监控所有人：持续读取所有Agent的写入记录
- 汇总状态：按任务ID聚合、按时间排序
- 裁决异常：多Agent冲突时以时间戳最新为准
- 监控心跳：检测Agent失联
- 生成报告：定期产出summary记录
- 触发告警：检测违规时写protocol_violation
- 合并产出：所有任务完成后合并最终交付物
- **不参与业务**：只监控、汇总、裁决

### Multi-Master Architecture (多主节点架构)

系统支持多个Master节点同时工作：
- 每个Master节点拥有独立的私有工作区
- Master节点之间通过共享存储间接协调
- 不同Master可负责：
  - 同一任务的不同阶段（流水线模式）
  - 同一任务的不同分支（并行模式）
  - 不同任务的独立执行（分布式模式）
- Manager节点负责汇总所有Master和Verifier的工作成果

### Role Relationships (角色关系)

```
┌─────────────────────────────────────────────────────────────────────┐
│                           角色定位三角                               │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│    Master (干活的) ────────── 产出 ──────────→ Verifier (检验的)    │
│         │                                        │                  │
│         │            验证 ←─────────── 反馈      │                  │
│         │                                        │                  │
│         └──────────── 监控+裁决 ←─────────────── Manager (管事的)    │
│                                                                     │
│    干活的产出成果 ──→ 检验的验证 ──→ 管事的汇总+裁决                │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

| 角色 | 定位 | 核心动作 |
|------|------|----------|
| Master | 干活的 | 产出 → 创建子任务 |
| Verifier | 检验的 | 验证 → 反馈结果 |
| Manager | 管事的 | 监控 → 汇总 → 裁决 |

### Role selection

When this skill loads, you MUST first select your role. Based on the selection:
- Record `current_role`
- Generate `agent_name`: 
  - Master→`master_{task}_{node_id}` (e.g., master_pentest_01, master_pentest_02)
  - Verifier→`verifier_{task}_{node_id}` (e.g., verifier_pentest_01)
  - Manager→`manager_{task}`
- Use this `agent_name` as your `who` field in all records
- `node_id` is a unique identifier (01, 02, etc.) to distinguish multiple instances

### Task space management

After selecting your role:
- List existing task spaces or create a new one
- New task names follow `{project_name}_{date}` format
- Initialize workspace structure upon creation

## Prompt loading

Load only the prompt needed for your role:

| Role | Prompt file |
|---|---|
| Master | `prompts/master-workflow.md` |
| Verifier | `prompts/verifier-workflow.md` |
| Manager | `prompts/manager-workflow.md` |

## Data contract

All records written to storage MUST follow the 7-field data contract defined in `schemas/record.schema.json`.

### Event types

Use these event types only:

**Task Lifecycle:**
- `task_started`: Task began
- `task_pending`: Task waiting to be processed
- `task_assigned`: Task assigned to an agent
- `task_processing`: Task currently being executed
- `task_completed`: Task finished successfully
- `task_failed`: Task failed
- `task_blocked`: Task blocked due to missing dependency or max retries exceeded
- `task_retrying`: Task retrying after failure (automatic retry strategy)
- `task_merged`: All outputs merged into final deliverable (Manager only)
- `task_agent_lost`: Agent heartbeat missing for > threshold (Manager only)

**Health Check:**
- `heartbeat`: Agent alive signal (all roles, every 2 minutes)
- `checkpoint`: Agent incremental read checkpoint (replaces mixed info records)

**Manager Events:**
- `summary`: Summary report (Manager only)
- `decision`: Arbitration decision (Manager only)
- `protocol_violation`: Violation detected (Manager only)

**General Events:**
- `info`: General information
- `error`: Error occurred

## Workspace types

| Zone | Purpose |
|---|---|
| Private workspace | Your exclusive workspace for reading and writing |
| Summary zone | Manager-only write zone for aggregated reports |
| Shared knowledge zone | Read-only zone for shared input data |
| Task queue zone | Shared queue for pending/processing/done tasks |

## Heartbeat Protocol (心跳协议)

### Purpose
Ensure the Manager can detect unresponsive agents without waiting for task timeouts.

### Agent Responsibilities
- Every agent (Master/Verifier/Manager) MUST write a `heartbeat` event every **2 minutes** during active work
- During idle periods, heartbeat may be less frequent but MUST NOT exceed 5 minutes between beats
- Heartbeat format:
```json
{
  "id": "HB_{timestamp}",
  "who": "{agent_name}",
  "time": {timestamp},
  "event": "heartbeat",
  "what": "Heartbeat: {role} alive",
  "detail": {
    "current_task": "{task_id_or_null}",
    "status": "idle|executing|verifying|monitoring",
    "progress": "Brief progress note"
  },
  "trace": {
    "parent_id": null,
    "session_id": "{session_id}"
  }
}
```

### Manager Responsibilities
- Monitor heartbeats for all active agents
- If no heartbeat from an agent for > 5 minutes:
  - Write `task_agent_lost` event
  - Include agent's last known status and task
  - Await human intervention
- Use `check-heartbeats` command for automated detection:
  ```bash
  python scripts/orchestrator.py check-heartbeats --state state/{task_space}.json
  python scripts/orchestrator.py check-heartbeats --state state/{task_space}.json --timeout 300
  ```

### Heartbeat vs Task Timeout
| Signal | What it detects | Threshold |
|--------|----------------|-----------|
| Heartbeat missing | Agent process crashed/frozen | 5 minutes |
| Task timeout | Task stuck in processing | 5 minutes |
| Both | Stronger signal of failure | Either triggers alert |

### Heartbeat Triggering Mechanism

> **⚠️ Important**: LLM agents operate in a request-response model and **cannot self-schedule** heartbeat writes. Heartbeats depend on external triggers that periodically wake the agent so it can write a heartbeat record as part of its READ→THINK→ACT→WRITE cycle.

**Recommended trigger configurations:**

| Role | Trigger Method | Interval | Example |
|------|---------------|----------|---------|
| Master | `/loop` or user interaction | 5–10 min | `/loop 5m` |
| Verifier | `/loop` or user interaction | 5–10 min | `/loop 5m` |
| Manager | `/loop` (primary) | 2–5 min | `/loop 3m` |

When `/loop` is active, the agent is awakened at the specified interval. On each awakening, it should:
1. Write a `heartbeat` event as the first action
2. Then proceed with the normal incremental check and work cycle

If no external trigger is configured, heartbeats will only be written when the user manually interacts with the agent. The Manager's agent-lost detection will then produce false positives.

## Retry Strategy (重试策略)

### Overview
When a task fails (`task_failed`), agents SHOULD attempt automatic retries before escalating to `task_blocked`.

### Rules
- **Maximum 3 attempts** total: 1 original + 2 retries
- **Exponential backoff**: ~30s before retry 1, ~60s before retry 2
- Write `task_retrying` event before each retry attempt
- After exhausting retries, escalate to `task_blocked` with `requires_human_intervention: true`

### Retry Event Format
```json
{
  "id": "RETRY_{timestamp}",
  "who": "{agent_name}",
  "time": {timestamp},
  "event": "task_retrying",
  "what": "Retrying failed task",
  "detail": {
    "original_task_id": "{task_id}",
    "attempt": 2,
    "max_attempts": 3,
    "reason": "Connection timeout, will retry",
    "last_error": "Description of previous failure"
  },
  "trace": {
    "parent_id": "{task_id}",
    "session_id": "{session_id}"
  }
}
```

### Escalation After Max Retries
```json
{
  "event": "task_blocked",
  "detail": {
    "reason": "Max retries exceeded",
    "original_task_id": "{task_id}",
    "attempts": 3,
    "last_error": "Description of final failure",
    "requires_human_intervention": true
  }
}
```

### When NOT to Retry
- Schema validation errors (will not resolve by retrying)
- Logical errors in task specification
- Permission denied / access denied (needs human)
- Deterministic failures that will repeat identically

### Retry Command (Orchestrator)
```bash
python scripts/orchestrator.py retry-record --state state/{task_space}.json --task-id TASK_001 --max-retries 3
```

This command:
1. Finds the latest `task_failed` event for the given task
2. Counts existing `task_retrying` events for this task
3. If under max_retries: writes a `task_retrying` record and returns attempt number
4. If at max_retries: writes a `task_blocked` record and returns escalation status

## Incremental Check Protocol (增量检查协议)

When this node is awakened (by user input or `/loop`), it MUST immediately execute the following check before entering the work cycle.

### Check Trigger

Upon each awakening, execute:

1. Load checkpoint: Read `last_check_time` from checkpoint storage
2. Read incremental records: `read_records()` with filter, or `read-records --state ... --since {last_check_time}` (local mode)
3. Only process records where `time > last_check_time`
4. Update `last_check_time` to the maximum `time` value from the returned records (or current timestamp if no new records)
5. Save checkpoint: Persist updated `last_check_time`
6. Dispatch by event type:

| Event | Action |
|-------|--------|
| `task_assigned` | Begin executing the assigned task |
| `task_pending` | Pick up the pending task (if addressed to this node's role) |
| `task_completed` | Record completion; if Manager, check if merge is possible |
| `task_failed` | Record failure; consider retry strategy |
| `task_retrying` | Note retry attempt; adjust expectations |
| `task_blocked` | Record blockage; wait for human intervention |
| `task_merged` | (Manager only) Merge completed, final output delivered |
| `task_agent_lost` | (Manager) Agent unresponsive; (others) May need to take over |
| `heartbeat` | (Manager) Update agent health status |
| `checkpoint` | (Internal) Checkpoint update, skip |
| `summary` | (Manager only) Status report received |
| `decision` | (Manager only) Arbitration decision received |
| No new records | Output "No new events since last check", return to waiting |

### Awakening Methods

| Role | Recommended awakening |
|------|----------------------|
| Master | User interaction or `/loop` with 5–10 min interval |
| Verifier | User interaction or `/loop` with 5–10 min interval |
| Manager | **`/loop` with 2–5 min interval** (primary use case for automated monitoring) |

### Checkpoint Persistence (检查点持久化)

After each check, persist `last_check_time` so the next awakening only reads incremental records.

**IMPORTANT**: Checkpoints are stored as dedicated `checkpoint` events, NOT mixed into `info` records. This ensures clean separation between operational data and bookkeeping.

**Local mode — Using orchestrator command (preferred):**
```bash
# Save checkpoint
python scripts/orchestrator.py save-checkpoint \
  --agent-name master_myproject_01 \
  --task-space myproject \
  --last-check-time 1719600123

# Load checkpoint
python scripts/orchestrator.py load-checkpoint \
  --agent-name master_myproject_01 \
  --task-space myproject
```

This writes/reads from `state/{task_space}.checkpoint.json`:
```json
{
  "agent_name": "master_myproject_01",
  "last_check_time": 1719600123,
  "updated_at": "2024-06-28T12:02:03Z"
}
```

**Local mode — As a record in state (alternative):**
```bash
# Write checkpoint as a record
python scripts/orchestrator.py add-record --state state/{task_space}.json --record checkpoint_record.json
```
Where `checkpoint_record.json`:
```json
{
  "id": "CHK_{timestamp}",
  "who": "{agent_name}",
  "time": {timestamp},
  "event": "checkpoint",
  "what": "Checkpoint: last_check_time updated",
  "detail": {
    "last_check_time": {previous_max_time},
    "new_records_count": 3
  },
  "trace": {
    "parent_id": null,
    "session_id": "{session_id}"
  }
}
```

**MCP mode — As a record via write_record:**
```json
{
  "id": "CHK_{timestamp}",
  "who": "{agent_name}",
  "time": {timestamp},
  "event": "checkpoint",
  "what": "Checkpoint: last_check_time updated",
  "detail": {
    "last_check_time": {previous_max_time},
    "new_records_count": 3
  },
  "trace": {
    "parent_id": null,
    "session_id": "{session_id}"
  }
}
```

**MCP mode — Also use local checkpoint file for reliability:**
Even in MCP mode, persist a local checkpoint file as backup:
```json
{
  "agent_name": "verifier_myproject_01",
  "last_check_time": 1719600123,
  "updated_at": "2024-06-28T12:02:03Z"
}
```

### Incremental Read Optimization

| Approach | Scope | Cost |
|----------|-------|------|
| Full scan | Read all records every time | O(total records) |
| **Incremental** | Only read `time > last_check_time` | O(new records) ← **preferred** |

In local mode, use `--since` flag:
```bash
python scripts/orchestrator.py read-records --state state/{task_space}.json --since {last_check_time}
```

In MCP mode, read all and filter client-side (MCP read_records does not support time-based filtering yet):
```
records = read_records()
new_records = [r for r in records if r.get("time", 0) > last_check_time]
```

> **⚠️ MCP Mode Performance Note**: MCP `read_records` lacks time-based filtering, so every incremental check performs a full scan followed by client-side filtering. This is acceptable for small-to-medium workloads (hundreds of records), but may degrade at scale (thousands+). For high-volume scenarios, prefer Local mode (which supports `--since` natively) or ensure the MCP backend adds server-side time filtering.

## Hard constraints

1. You must never communicate directly with other agents — all communication happens through shared storage
2. You must never write to another agent's private workspace
3. You must never write to the summary zone unless you are the Manager node
4. You must never write to the shared knowledge zone (read-only)
5. All records must follow the 7-field data contract exactly
6. You must use the `event` types as defined — do not invent new ones
7. When acting as Verifier, you must trace parent task context via `trace.parent_id` before executing
8. When acting as Manager, you must aggregate by `id` and sort by `time`
9. You must handle format exceptions by skipping the record and continuing
10. You must handle task timeouts by writing a `task_failed` record
11. You must handle dependency failures by writing a `task_blocked` record and waiting
12. You must initialize a task space before entering the work loop
13. You must select a role before performing any work
14. Multiple Master nodes can work in parallel, each with their own private workspace
15. Records should be validated against the data contract before writing (use orchestrator.py if available)
16. Records should be normalized to include all required fields before writing (use orchestrator.py if available)
17. Manager should detect anomalies and generate summaries regularly
18. You must send heartbeat events every 2 minutes during active work
19. You must use checkpoint events (not info events) to persist incremental read state
20. You must follow the retry strategy: retry up to 3 times with exponential backoff before escalating to task_blocked
