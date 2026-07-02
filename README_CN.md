**[English](README.md)**
# 多Agent协作协议（Multi-Agent Collaboration Protocol）

> **LLM 是工人，不是协调者。大脑（决策逻辑）和骨架（流程控制）必须是代码。**

一套通用、存储无关的异步协作协议，让多个 LLM Agent 通过共享存储协同工作——不直接通信、代码驱动确定性编排、严格的 7 字段数据契约。

---

## 为什么需要这个项目

当你把多个 LLM Agent 扔向一个复杂任务时，主流做法有两种：

| 方案 | 问题 |
|------|------|
| **让 LLM 自行协调** | 不确定性高，容易幻觉，无法保证一致性。Agent 会遗忘、自相矛盾、死锁。 |
| **硬编码固定流水线** | 不灵活。无法适应任务结构变化、并行分支、部分失败。 |

本项目走第三条路：**LLM 是工人，代码是大脑**。Agent 在有限上下文中观察、推理、产出结果。Python 编排器（`orchestrator.py`）负责验证、阶段转换、冲突仲裁、状态管理——每次都确定性执行。

---

## 核心架构

### 三种角色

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
| **Master（主节点）** | 执行业务 | 产出结果 → 创建子任务 |
| **Verifier（验证节点）** | 独立验证 | 验证 → 反馈（confirmed / rejected / partially） |
| **Manager（管理节点）** | 监控合并 | 监控 → 汇总 → 裁决 → 合并 |

### 五大设计原则

1. **禁止直接通信** — 所有交互通过共享存储，Agent 之间绝不直接对话。
2. **代码驱动编排** — `orchestrator.py` 负责验证、标准化、路由、仲裁，LLM 不参与流程控制。
3. **存储无关** — 同一协议对接本地 JSON 文件或分布式 MCP 存储（Redis / MySQL 等）。
4. **多主节点并行** — 多个 Master 可同时工作，支持流水线、并行、分布式三种模式。
5. **严格数据契约** — 每条记录遵循同一个 7 字段 Schema，写入前必须校验。

---

## 7 字段数据契约

所有写入存储的记录必须遵循此契约（定义在 `schemas/record.schema.json`）：

```json
{
  "id":      "TASK_001",              // 唯一标识
  "who":     "master_pentest_01",     // Agent 名称（角色_任务_节点号）
  "time":    1719600000,              // Unix 时间戳（秒）
  "event":   "task_completed",        // 事件类型（17 种已定义）
  "what":    "扫描完成",              // 一句话描述
  "detail":  {                        // 上下文数据（因事件类型而异）
    "result": "发现3个漏洞"
  },
  "trace": {                          // 可追溯性链路
    "parent_id": null,                // 父任务 ID（根任务为 null）
    "session_id": "sess_1719600000"   // 协作会话标识
  }
}
```

### 事件类型

| 分类 | 事件 |
|------|------|
| **任务生命周期** | `task_started` · `task_pending` · `task_assigned` · `task_processing` · `task_completed` · `task_failed` · `task_blocked` · `task_retrying` · `task_merged` · `task_agent_lost` |
| **健康检查** | `heartbeat` · `checkpoint` |
| **管理事件** | `summary` · `decision` · `protocol_violation` |
| **通用** | `info` · `error` |

### 四道校验关口

记录在写入存储前，必须通过四道校验：

```
LLM 原始输出
    │
    ▼
┌──────────────────┐
│  1. JSON 修复     │  ← 修智能引号、尾逗号、Markdown 代码围栏
└──────────────────┘
    │
    ▼
┌──────────────────┐
│  2. 标准化        │  ← 用安全默认值补全缺失字段
└──────────────────┘
    │
    ▼
┌──────────────────┐
│  3. 契约校验      │  ← 检查 7 字段 + 事件类型枚举
└──────────────────┘
    │
    ▼
┌──────────────────┐
│  4. Schema 校验   │  ← JSON Schema 验证（需安装 jsonschema）
└──────────────────┘
    │
    ▼
  提交到存储
```

---

## 工作循环：READ → THINK → ACT → WRITE → LOOP

每个 Agent 都遵循相同的 5 步循环，但行为因角色而异：

```
┌─────────────────────────────────────────────────────────────────┐
│                          工作循环                                │
│                                                                  │
│   ┌──────┐    ┌───────┐    ┌──────┐    ┌──────┐    ┌──────┐   │
│   │ READ │───→│THINK  │───→│ ACT  │───→│WRITE │───→│ LOOP │─┐ │
│   └──────┘    └───────┘    └──────┘    └──────┘    └──────┘ │ │
│      ▲                                                       │ │
│      └───────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

| 阶段 | Master | Verifier | Manager |
|------|--------|----------|---------|
| **READ** | 任务需求、共享知识、任务队列 | 任务队列、父任务上下文 | 全部记录、心跳、异常 |
| **THINK** | 能否并行？需要子任务？ | 验证方法？分支任务？ | 异常？需要裁决？该汇总？ |
| **ACT** | 执行核心业务 | 独立验证或执行分支 | 写告警、裁决、汇总 |
| **WRITE** | 结果 + 子任务 | 验证结论 | summary / decision / protocol_violation |
| **LOOP** | 更新检查点 → 继续 | 更新检查点 → 继续 | 更新检查点 → 继续 |

---

## 存储模式

协议在任何存储后端上都完全一致，只有读写原语不同。

### 模式 A：本地存储（独立运行）

使用 `scripts/orchestrator.py` 和 `state/` 目录下的 JSON 文件。无需 MCP，离线可用。

```bash
# 初始化
python scripts/orchestrator.py init-state --task-space myproject -o state/myproject.json

# 写入记录
python scripts/orchestrator.py normalize-record raw.json -o normalized.json
python scripts/orchestrator.py validate-record normalized.json
python scripts/orchestrator.py add-record --state state/myproject.json --record normalized.json

# 读取记录（支持增量）
python scripts/orchestrator.py read-records --state state/myproject.json --limit 20
python scripts/orchestrator.py read-records --state state/myproject.json --since 1719600000

# Manager 操作
python scripts/orchestrator.py generate-summary --state state/myproject.json -o summary.json
python scripts/orchestrator.py detect-anomalies --state state/myproject.json
python scripts/orchestrator.py arbitrate --state state/myproject.json
python scripts/orchestrator.py merge-outputs --state state/myproject.json -o merge.json
python scripts/orchestrator.py merge-outputs --state state/myproject.json --dry-run  # 仅预览
python scripts/orchestrator.py merge-outputs --state state/myproject.json --force    # 强制合并
```

### 模式 B：MCP 存储（分布式）

使用 MCP 工具（`write_record`、`read_records`、`list_tasks`、`create_task_space`），后端对接 Redis / MySQL 等。

```python
# 写入记录（仍需先标准化+校验）
write_record(normalized_record)

# 读取记录
read_records(filter_who=None, filter_event=None, limit=20)

# 心跳
write_record({event: "heartbeat", who: "master_proj_01", ...})

# Manager 操作
read_records(filter_event="summary")     # 汇总
read_records(filter_event="heartbeat")   # 心跳监控
```

> **⚠️ 性能提示**：MCP 的 `read_records` 不支持服务端时间过滤，每次增量检查实际上是全量扫描 + 客户端过滤。中小规模（数百条记录）可接受，大规模场景下可能性能下降。高吞吐场景建议使用 Local 模式（原生支持 `--since`）或为 MCP 后端添加服务端时间过滤能力。

---

## 可靠性机制

### 1. 心跳协议

每个 Agent 在活跃工作期间每 **2 分钟** 写入一条 `heartbeat` 事件。Manager 持续监控——如果 **5 分钟** 内没有收到某个 Agent 的心跳，就写入 `task_agent_lost` 事件并等待人工介入。

```json
{
  "id": "HB_1719600500",
  "who": "master_pentest_01",
  "time": 1719600500,
  "event": "heartbeat",
  "what": "Heartbeat: master alive",
  "detail": {
    "current_task": "TASK_001",
    "status": "executing",
    "progress": "60% 完成"
  },
  "trace": { "parent_id": null, "session_id": "sess_001" }
}
```

> **注意**：LLM Agent 运行在请求-响应模式下，无法自主定时。心跳依赖外部触发器（如 Claude Code 的 `/loop`、cron 任务、用户交互）。推荐间隔：Master/Verifier 5–10 分钟，Manager 2–5 分钟。

### 2. 重试策略

任务失败时，Agent 在升级为阻塞之前会自动重试：

| 尝试 | 等待 | 动作 |
|------|------|------|
| 原始执行 | — | 执行任务 |
| 重试 1 | ~30s | 写入 `task_retrying` 事件 |
| 重试 2 | ~60s | 写入 `task_retrying` 事件 |
| 超过最大重试 | — | 升级为 `task_blocked`，标记 `requires_human_intervention: true` |

**以下情况不重试**：Schema 校验错误、逻辑错误、权限拒绝、任何确定性失败。

### 3. 增量检查协议

Agent 持久化一个 `last_check_time` 检查点。每次唤醒时，只读取 `time > last_check_time` 的记录：

```
全量扫描：  O(总记录数)     — 每次读取全部记录
增量读取：  O(新增记录数)   — 只读取变化部分 ← 推荐
```

检查点以专用的 `checkpoint` 事件存储（而非混入 `info` 记录），确保运维数据与簿记数据干净分离。

### 4. 原子写入与文件锁

- **`atomic_write_text`**：先写临时文件，再通过 `os.replace()` 原子提交——防止写入中断导致状态损坏。
- **`state_lock`**：建议性文件锁，带 PID 追踪和过期锁检测（5 分钟超时）——防止并发读-改-写竞争。

### 5. JSON 修复

LLM 经常输出畸形 JSON。内置的 `json_repair.py` 处理：

| 问题 | 修复方式 |
|------|----------|
| 智能引号（`""` `''`） | 替换为 ASCII 引号 |
| Markdown 代码围栏（` ```json `） | 剥离围栏 |
| `}` / `]` 前的尾逗号 | 删除 |
| 括号不匹配 | 提取最内层的平衡对象 |

---

## 多主节点架构

多个 Master 节点可以并行工作，每个拥有独立的私有工作区：

### 流水线模式（不同阶段）
```
Master_01: 阶段 1 → Master_02: 阶段 2 → Master_03: 阶段 3
```

### 并行模式（不同分支）
```
Master_01: 分支 A ─┐
                    ├→ Manager: 汇总
Master_02: 分支 B ─┘
```

### 分布式模式（不同任务）
```
Master_01: 任务 X → Master_02: 任务 Y → Manager: 汇总
```

Master 之间绝不直接通信，通过共享存储间接协调，Manager 负责汇总和冲突解决。

---

## 合并与冲突解决

所有任务完成后，Manager 将各 Master 的产出合并为最终交付物：

### 合并前检查

- ✅ 所有 Master 任务都有 `task_completed` 事件
- ✅ 没有未解决的 `task_failed` / `task_blocked`
- ✅ 没有仍在 `task_processing` 的任务

### 内容级解决

编排器对 Master 产出执行三类内容分析：

| 检测类型 | 条件 | 解决方式 |
|----------|------|----------|
| **相同内容** | `detail.result` 文本完全一致 | 去重，优先保留验证为 `confirmed` 的版本 |
| **冲突内容** | 相同任务前缀，不同结果 | 优先选验证为 `confirmed` 的；其次选时间戳最新的 |
| **重叠内容** | 一个结果是另一个的子串 | 保留更完整的（更长的）版本 |

### 合并输出示例

```json
{
  "id": "MERGE_1719600600",
  "event": "task_merged",
  "detail": {
    "source_tasks": ["TASK_001", "TASK_002"],
    "verification_status": {"TASK_001": "confirmed", "TASK_002": "unverified"},
    "overlaps": [
      {"tasks": ["TASK_001", "TASK_002"], "type": "identical", "kept": "TASK_001"}
    ],
    "conflicts": [],
    "merge_order": ["TASK_001"],
    "deduped_from": ["TASK_002"],
    "status": "delivered"
  }
}
```

---

## 工作区隔离

| 区域 | 用途 | Master | Verifier | Manager |
|------|------|--------|----------|---------|
| 私有工作区 | 独占读写 | ✅ 仅自己的 | ✅ 仅自己的 | ❌ |
| 汇总区 | 聚合报告 | ❌ | ❌ | ✅ 仅写 |
| 共享知识区 | 输入数据 | ✅ 仅读 | ✅ 仅读 | ✅ 仅读 |
| 任务队列 | 待处理/进行中/已完成 | ✅ 读写 | ✅ 读 | ✅ 读 |

**硬性约束**：任何 Agent 不得写入其他 Agent 的私有工作区。违规行为会被检测并记录为 `protocol_violation` 事件。

---

## 快速开始

### 环境要求

- Python 3.8+
- （可选）`jsonschema>=4.20` 用于完整的 JSON Schema 校验

### 1. 安装依赖

```bash
pip install -r requirements.txt   # 可选：只有 jsonschema
```

### 2. 创建任务空间

```bash
python scripts/orchestrator.py create-task-space myproject_20260702
```

### 3. 初始化状态

```bash
python scripts/orchestrator.py init-state --task-space myproject -o state/myproject.json
```

### 4. 运行自测

```bash
python scripts/self_test.py
```

### 5. 验证项目结构

```bash
python scripts/validate_structure.py
```

---

## 项目结构

```
multi-agent-collab/
├── SKILL.md                          # 协议规范（Claude Code 技能定义）
├── README.md                         # 本文件
├── README_CN.md                      # 中文文档
├── requirements.txt                  # Python 依赖
│
├── schemas/
│   └── record.schema.json            # 7 字段数据契约（JSON Schema）
│
├── prompts/
│   ├── master-workflow.md            # Master 角色提示词
│   ├── verifier-workflow.md          # Verifier 角色提示词
│   └── manager-workflow.md           # Manager 角色提示词
│
├── scripts/
│   ├── orchestrator.py               # 确定性编排引擎
│   ├── json_repair.py                # LLM JSON 输出修复工具
│   ├── self_test.py                  # 自测套件
│   └── validate_structure.py         # 项目结构验证
│
└── state/
    └── example.json                  # 示例状态文件
```

---

## 编排器命令参考

| 命令 | 说明 |
|------|------|
| `init-state` | 初始化新的协作状态 |
| `validate-record` | 校验记录是否符合 7 字段契约 + JSON Schema |
| `normalize-record` | 用安全默认值补全缺失字段 |
| `repair-json` | 修复畸形 JSON（智能引号、代码围栏、尾逗号） |
| `add-record` | 将校验通过的记录添加到状态（带文件锁） |
| `read-records` | 读取记录，支持过滤和增量读取 |
| `generate-summary` | 生成全局状态报告 |
| `detect-anomalies` | 检测格式错误、超时、协议违规 |
| `arbitrate` | 仲裁冲突记录（时间戳最新者胜） |
| `merge-outputs` | 合并已完成的 Master 产出（去重 + 冲突解决） |
| `list-tasks` | 列出可用的任务空间 |
| `create-task-space` | 创建新的任务空间 |
| `check-status` | 检查协作状态（阶段、Agent、汇总） |

---

## 使用场景

### 渗透测试
- **Master_01**：网络扫描 → **Verifier_01**：验证发现 → **Manager**：合并报告

### 代码审查
- **Master_01**：主审查 → **Verifier_01**：生成单元测试 → **Manager**：汇总反馈

### 研究任务
- **Master_01**：主要研究 → **Master_02**：文献调研 → **Verifier_01**：交叉验证 → **Manager**：综合报告

### 任何并行工作流
- 将工作拆分给多个 Master，用 Verifier 验证，用 Manager 汇总

---

## 设计决策

### 为什么用共享存储，而不是直接消息？

LLM 之间的直接通信是不确定且不可观测的。共享存储提供了：
- **可审计性**：每次交互都是带时间戳的持久化记录
- **解耦**：Agent 不需要知道彼此的存在
- **可恢复**：任何 Agent 都可以重启后通过增量读取追上进度

### 为什么代码驱动编排，而不是提示词驱动？

提示词是建议，不是保证。LLM 可能：
- 跳过校验直接写畸形记录
- 忘记检查冲突就写入
- 自行发明新的事件类型，破坏下游消费者

`orchestrator.py` 用代码机械地执行这些规则。LLM 专注它擅长的事——在有限上下文中推理、产出结构化结果。

### 为什么用 7 字段契约？

一个少量、明确定义字段的固定 Schema：
- 让校验变得简单快速
- 防止 Agent 间的 Schema 漂移
- 使通用工具（聚合、仲裁、合并）可以跨领域工作

### 为什么把 Verifier 和 Master 分开？

独立验证能发现自我审查无法捕获的错误。Verifier 不得信任 Master 的结论——它用自己的方法验证，报告实际发现的结果。

---

## 已知限制

| 问题 | 状态 | 变通方案 |
|------|------|----------|
| MCP `read_records` 缺少服务端时间过滤 | 当前限制 | 高吞吐场景使用 Local 模式，或为 MCP 后端添加时间过滤 |
| 心跳依赖外部触发器（`/loop` / cron） | 设计如此 | Manager 配置 `/loop 3m`，Master/Verifier 配置 `/loop 5m` |
| 内容级合并使用文本比较，非语义理解 | 当前限制 | 编排器处理结构级去重；基于 LLM 的语义合并是未来增强方向 |
| 建议性文件锁在网络文件系统上可能无法完全防止并发写入竞争 | 当前限制 | 真正的并发控制请使用数据库后端的 MCP 模式 |

---

