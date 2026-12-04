# SentinelOps — Multi-Agent 智能运维平台设计文档

## 一、项目定位

**一句话**：多智能体协同的 AIOps 平台，内置基础设施模拟器，通过事件驱动架构完成"检测→诊断→查手册→处置→复盘"的故障响应全闭环。

**与当前项目的区别**：推翻现有"求职 Agent"领域，保留 RAG 混合检索能力，重构为事件驱动的多 Agent 协作系统。技术深度从"单 Agent + 同步 API"升级为"多 Agent + 事件总线 + 实时流"。

---

## 二、核心设计决策

### 2.1 为什么不是"又一个聊天 Agent"

| 维度 | 聊天 Agent | SentinelOps |
|---|---|---|
| 交互模式 | 用户问→Agent 答 | 事件触发→多 Agent 协同 |
| Agent 数量 | 1 个 | 5 个专业化 Agent |
| 通信方式 | 同步请求-响应 | 事件总线 + 发布订阅 |
| 数据来源 | 用户输入 | 实时指标流 + 日志流 |
| 人工介入 | 无 | Human-in-the-loop 审批 |
| 可观测性 | 对话历史 | 全链路事件审计 |

### 2.2 为什么需要基础设施模拟器

真实运维场景需要真实的生产系统，但 demo/面试场景不可能搭建一套线上微服务。解法是**内置模拟器**：

- 生成逼真的时序指标（CPU、内存、QPS、P99 延迟、错误率）
- 生成结构化日志（应用日志、访问日志、错误日志）
- 支持注入预设故障场景（DB 连接池耗尽、内存泄漏、依赖超时、流量突增）
- 模拟链路追踪 Span

这让平台**自包含、可演示**，面试时一键启动就能看到完整的多 Agent 协同过程。

### 2.3 为什么用事件总线而不是直接函数调用

```
传统同步调用:     Monitor → Diagnosis → Runbook → Execution → Report
                   （紧耦合，无法异步，难以扩展）

事件驱动:         Monitor → [Event Bus] → Diagnosis → [Event Bus] → Runbook ...
                   （松耦合，可扩展，可审计，可重放）
```

事件总线的价值：
- **解耦**：每个 Agent 只关心自己订阅的事件类型
- **可审计**：所有事件天然落库，形成完整审计链
- **可扩展**：新增 Agent 只需订阅新事件，不改现有代码
- **可重放**：从事件存储回放历史 incident

---

## 三、系统架构

```
┌─────────────────────────────────────────────────────────┐
│  Infrastructure Simulator                               │
│  指标生成器 | 日志生成器 | 故障注入器 | 链路追踪模拟        │
├─────────────────────────────────────────────────────────┤
│  Event Bus (Redis Streams / 内存 Pub-Sub)               │
│  MetricUpdate | Alert | DiagnosisResult |               │
│  RemediationProposed | ActionExecuted | IncidentClosed  │
├─────────────────────────────────────────────────────────┤
│  Multi-Agent Layer                                      │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐                │
│  │ Monitor  │→│ Diagnosis│→│ Runbook  │                │
│  │ Agent    │ │ Agent    │ │ Agent    │                │
│  └──────────┘ └──────────┘ └──────────┘                │
│       ┌──────────┐        ┌──────────┐                  │
│       │Execution │→       │ Report   │                  │
│       │ Agent    │        │ Agent    │                  │
│       └──────────┘        └──────────┘                  │
├─────────────────────────────────────────────────────────┤
│  Knowledge & Data Layer                                 │
│  运维手册RAG | 历史事件库 | 时序数据 | 审计日志            │
├─────────────────────────────────────────────────────────┤
│  Frontend (Vue3 + WebSocket)                            │
│  实时大盘 | 事件时间线 | Agent状态 | 审批面板 | 复盘报告    │
├─────────────────────────────────────────────────────────┤
│  DevOps: Docker Compose | GitHub CI | 日志 | 健康检查     │
└─────────────────────────────────────────────────────────┘
```

---

## 四、5 个 Agent 详细设计

### 4.1 Monitor Agent（监控 Agent）

**职责**：订阅指标流，检测异常，发出 Alert 事件。

**输入**：`MetricUpdate` 事件（指标名、值、时间戳、标签）

**检测策略**：
- 阈值检测：CPU > 80%、P99 > 1000ms、错误率 > 5%
- 趋势检测：连续 N 个点持续上升/下降
- 突变检测：环比变化超过 X%

**输出**：`Alert` 事件
```json
{
  "alert_id": "alt_xxx",
  "severity": "P1",
  "metric": "p99_latency",
  "value": 2340,
  "baseline": 200,
  "threshold": 1000,
  "service": "order-service",
  "description": "P99 延迟 2340ms，超过阈值 1000ms",
  "timestamp": "2026-08-12T10:30:00Z"
}
```

**技术实现**：
- 订阅 Event Bus 的 `MetricUpdate` topic
- 维护滑动窗口（最近 60 个数据点）做基线计算
- 不使用 LLM，纯规则引擎（快速、低成本）

### 4.2 Diagnosis Agent（诊断 Agent）

**职责**：收到 Alert 后，关联日志、指标、链路追踪，用 LLM 推理根因。

**输入**：`Alert` 事件

**处理流程**：
1. 根据 Alert 中的 service 和时间窗口，查询相关日志（ERROR 级别）
2. 查询关联指标（同一时间段的其他异常指标）
3. 查询链路追踪（慢 Span、错误 Span）
4. 将所有证据组装成 prompt，调用 LLM 推理根因

**Prompt 设计**：
```
你是运维诊断专家。根据以下告警和关联信息，分析故障根因。

告警信息：{alert}
关联日志（最近5分钟ERROR级）：
{error_logs}
关联指标异常：
{metric_anomalies}
链路追踪异常Span：
{trace_anomalies}

请输出：
1. 根因分析（一句话总结）
2. 置信度（0-100%）
3. 证据链（列出支撑结论的关键证据）
4. 建议下一步动作
```

**输出**：`DiagnosisResult` 事件
```json
{
  "diagnosis_id": "dg_xxx",
  "alert_id": "alt_xxx",
  "root_cause": "数据库连接池耗尽（100/100），order-service 无法获取连接",
  "confidence": 92,
  "evidence": [
    "日志: 'Connection pool exhausted' 出现 47 次",
    "指标: db_connection_count = 100/100",
    "链路: order-service → db 查询 Span 平均耗时 5000ms"
  ],
  "suggested_actions": ["扩容连接池", "重启 order-service"]
}
```

### 4.3 Runbook Agent（运维手册 Agent）

**职责**：RAG 检索运维手册，匹配处置方案。

**输入**：`DiagnosisResult` 事件

**处理流程**：
1. 根据根因描述，构造检索 query
2. 向量检索 + BM25 混合召回（复用现有 RAG 能力）
3. RRF 融合排序 + Rerank
4. 提取手册中的处置步骤

**输出**：`RemediationProposed` 事件
```json
{
  "proposal_id": "rp_xxx",
  "diagnosis_id": "dg_xxx",
  "runbook_id": "rb_db_pool",
  "runbook_title": "数据库连接池耗尽处置手册",
  "retrieval_score": 0.89,
  "steps": [
    {"step": 1, "action": "扩容连接池 max_size 100→200", "risk": "low"},
    {"step": 2, "action": "重启 order-service", "risk": "medium"},
    {"step": 3, "action": "观察 P99 延迟是否恢复", "risk": "none"}
  ],
  "source_chunks": ["chunk_id_1", "chunk_id_2"]
}
```

### 4.4 Execution Agent（执行 Agent）

**职责**：生成可执行的处置动作，提交人工审批，执行安全操作。

**输入**：`RemediationProposed` 事件

**处理流程**：
1. 根据 Runbook 步骤，生成具体的处置动作
2. 评估风险等级（low / medium / high）
3. P3 级别自动执行，P2/P1 需要人工审批
4. 审批通过后，调用模拟器 API 执行处置
5. 观察指标是否恢复

**输出**：
- `RemediationProposed`（提交审批时）
- `ActionExecuted`（执行完成后）

```json
{
  "action_id": "ac_xxx",
  "proposal_id": "rp_xxx",
  "action_type": "scale_connection_pool",
  "parameters": {"service": "order-service", "from": 100, "to": 200},
  "risk_level": "low",
  "status": "completed",
  "result": "连接池已扩容至 200，P99 延迟 180ms，已恢复",
  "latency_ms": 3200
}
```

### 4.5 Report Agent（报告 Agent）

**职责**：汇总事件全链路，生成 Postmortem 报告。

**输入**：`ActionExecuted` 事件（且指标恢复）

**处理流程**：
1. 查询 incident 的所有 agent_events
2. 按时间排序，构建事件时间线
3. 调用 LLM 生成结构化复盘报告

**输出**：`IncidentClosed` 事件 + Postmortem 报告

```json
{
  "incident_id": "inc_xxx",
  "timeline": [...],
  "root_cause": "数据库连接池配置不足，高流量下耗尽",
  "resolution": "扩容连接池至 200，重启服务",
  "mttd": "3s",
  "mttr": "15s",
  "lessons": "建议将连接池 max_size 与 QPS 关联，动态扩容",
  "report_markdown": "# Postmortem: DB连接池耗尽..."
}
```

---

## 五、数据模型

```sql
-- 工作区与用户（多租户）
CREATE TABLE workspaces (
    workspace_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE users (
    user_id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE memberships (
    membership_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'viewer',
    created_at TEXT NOT NULL
);

-- 事件
CREATE TABLE incidents (
    incident_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    title TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    root_cause TEXT,
    summary TEXT,
    mttd_ms INTEGER,
    mttr_ms INTEGER,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

-- Agent 事件审计（核心表）
CREATE TABLE agent_events (
    event_id TEXT PRIMARY KEY,
    incident_id TEXT,
    workspace_id TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload TEXT,
    latency_ms INTEGER,
    token_usage TEXT,
    created_at TEXT NOT NULL
);

-- 指标快照
CREATE TABLE metric_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    value REAL NOT NULL,
    labels TEXT,
    timestamp TEXT NOT NULL
);

CREATE INDEX idx_metrics_lookup ON metric_snapshots(workspace_id, metric_name, timestamp);

-- 日志
CREATE TABLE log_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id TEXT NOT NULL,
    service TEXT NOT NULL,
    level TEXT NOT NULL,
    message TEXT NOT NULL,
    metadata TEXT,
    timestamp TEXT NOT NULL
);

CREATE INDEX idx_logs_lookup ON log_entries(workspace_id, service, level, timestamp);

-- 运维手册
CREATE TABLE runbooks (
    runbook_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    content TEXT NOT NULL,
    tags TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 处置动作
CREATE TABLE remediation_actions (
    action_id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    action_type TEXT NOT NULL,
    description TEXT NOT NULL,
    parameters TEXT,
    risk_level TEXT NOT NULL DEFAULT 'low',
    status TEXT NOT NULL DEFAULT 'pending',
    proposed_by TEXT NOT NULL,
    approved_by TEXT,
    result TEXT,
    created_at TEXT NOT NULL,
    executed_at TEXT
);

-- Postmortem 报告
CREATE TABLE postmortems (
    postmortem_id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    timeline TEXT NOT NULL,
    root_cause TEXT NOT NULL,
    resolution TEXT NOT NULL,
    lessons TEXT,
    report_markdown TEXT NOT NULL,
    created_at TEXT NOT NULL
);
```

---

## 六、事件总线设计

### 6.1 事件类型

| 事件类型 | 发布者 | 订阅者 | 说明 |
|---|---|---|---|
| `MetricUpdate` | Simulator | Monitor Agent | 指标更新 |
| `LogEntry` | Simulator | Diagnosis Agent | 新日志产生 |
| `Alert` | Monitor Agent | Diagnosis Agent | 检测到异常 |
| `DiagnosisResult` | Diagnosis Agent | Runbook Agent | 根因分析完成 |
| `RemediationProposed` | Runbook Agent | Execution Agent | 处置方案就绪 |
| `ApprovalRequired` | Execution Agent | Frontend (WS) | 需要人工审批 |
| `Approved` | Frontend | Execution Agent | 审批通过 |
| `ActionExecuted` | Execution Agent | Report Agent | 处置执行完成 |
| `IncidentClosed` | Report Agent | Frontend (WS) | 事件关闭 |

### 6.2 实现方案

**第一版（轻量）**：Python `asyncio.Queue` 内存实现
- 每个 Agent 是一个 async task
- 通过 asyncio.Queue 传递事件
- 适合单机演示，不需要 Redis

**第二版（进阶）**：Redis Streams
- 支持持久化、多消费者组
- 支持回放历史事件
- 适合展示分布式能力

---

## 七、前端设计

### 7.1 页面规划

| 页面 | 功能 | 技术要点 |
|---|---|---|
| 实时大盘 | 指标曲线 + 日志流 + 服务状态 | ECharts + WebSocket |
| 事件时间线 | Incident 从检测到关闭的完整链路 | 时间线组件 + Agent 状态卡片 |
| Agent 状态 | 5 个 Agent 的实时状态、最后动作 | 状态机可视化 |
| 审批面板 | 待审批的处置动作 | 表单 + 风险评估展示 |
| 运维手册 | 手册管理 + RAG 问答 | 复用现有知识库页面 |
| 历史事件 | Incident 列表 + Postmortem 查看 | 列表 + 详情页 |
| Dashboard | MTTR、事件数、Agent 成功率统计 | 图表 |

### 7.2 实时通信

- WebSocket 连接 `/ws/stream`
- 推送：MetricUpdate、LogEntry、AgentEvent、ApprovalRequired
- 前端按类型分发到对应组件

---

## 八、故障场景库

预设故障场景，每个场景包含：
- 故障类型 + 描述
- 受影响服务
- 指标变化模式
- 日志特征
- 预期根因
- 推荐处置

| 场景 | 类型 | 指标特征 | 日志特征 |
|---|---|---|---|
| DB 连接池耗尽 | database | P99飙升、QPS骤降 | "pool exhausted" |
| 内存泄漏 | application | 内存持续上升 | OutOfMemoryError |
| 依赖服务超时 | network | 延迟升高、错误率上升 | "timeout calling downstream" |
| 流量突增 | traffic | QPS飙升、CPU升高 | "rate limit triggered" |
| 磁盘满 | infrastructure | 磁盘使用率100% | "No space left on device" |
| 慢查询 | database | DB查询耗时高 | "slow query detected" |

---

## 九、技术栈

| 层级 | 技术 | 说明 |
|---|---|---|
| 前端 | Vue3 + TypeScript + Element Plus + ECharts | 实时大盘需要图表 |
| 后端 | FastAPI + Pydantic + WebSocket | 异步 + 实时通信 |
| Agent | LangChain + 自研事件驱动框架 | 多 Agent 编排 |
| LLM | DashScope qwen 系列 | 复用现有配置 |
| Embedding | DashScope | 复用现有 RAG |
| 检索 | Chroma + BM25 + RRF + Rerank | 复用现有混合检索 |
| 事件总线 | asyncio.Queue（v1）/ Redis Streams（v2） | 渐进式 |
| 数据库 | SQLite（v1）/ PostgreSQL（v2） | 渐进式 |
| 部署 | Docker Compose + GitHub Actions CI | 工程化 |

---

## 十、分阶段实施计划

### 阶段 1：基础设施模拟器 + 事件总线（~3天）

- [ ] 指标生成器：CPU/内存/QPS/P99/错误率，正弦波 + 随机噪声
- [ ] 日志生成器：按服务生成结构化日志，支持 ERROR 注入
- [ ] 故障注入器：6 种预设场景，一键触发
- [ ] 链路追踪模拟：Span 树生成
- [ ] 事件总线：asyncio.Queue 实现 + 事件落库
- [ ] 基础数据表创建

### 阶段 2：5 个 Agent 核心逻辑（~4天）

- [ ] Monitor Agent：阈值 + 趋势检测
- [ ] Diagnosis Agent：LLM 根因推理 + 证据关联
- [ ] Runbook Agent：RAG 检索运维手册（复用现有 RAG）
- [ ] Execution Agent：处置动作生成 + 人工审批流
- [ ] Report Agent：Postmortem 报告生成
- [ ] Agent 事件审计表 + 全链路记录

### 阶段 3：前端实时工作台（~3天）

- [ ] WebSocket 实时推送
- [ ] 实时大盘页面（指标曲线 + 日志流）
- [ ] 事件时间线页面（Agent 协同全过程）
- [ ] Agent 状态面板
- [ ] 审批面板（Human-in-the-loop）
- [ ] 运维手册管理 + RAG 问答

### 阶段 4：部署 + 完善（~2天）

- [ ] Dashboard 统计页面（MTTR、事件数、成功率）
- [ ] 历史事件 + Postmortem 查看
- [ ] Dockerfile + docker-compose.yml
- [ ] GitHub Actions CI
- [ ] 结构化日志 + 健康检查
- [ ] 完整测试覆盖
- [ ] README + 面试问答文档

---

## 十一、项目目录结构

```
SentinelOps/
├── simulator/              # 基础设施模拟器
│   ├── __init__.py
│   ├── metrics.py          # 指标生成器
│   ├── logs.py             # 日志生成器
│   ├── traces.py           # 链路追踪模拟
│   └── scenarios.py        # 故障场景库
├── event_bus/              # 事件总线
│   ├── __init__.py
│   ├── bus.py              # 事件总线实现
│   └── events.py           # 事件类型定义
├── agents/                 # 多 Agent 层
│   ├── __init__.py
│   ├── base.py             # Agent 基类
│   ├── monitor.py          # Monitor Agent
│   ├── diagnosis.py        # Diagnosis Agent
│   ├── runbook.py          # Runbook Agent
│   ├── execution.py        # Execution Agent
│   └── report.py           # Report Agent
├── knowledge/              # 知识库（复用现有 RAG）
│   ├── __init__.py
│   ├── rag.py              # 混合检索（复用）
│   └── runbooks/           # 运维手册文档
│       ├── db_pool_exhausted.md
│       ├── memory_leak.md
│       └── ...
├── api/                    # FastAPI 后端
│   ├── __init__.py
│   ├── main.py
│   ├── routes/
│   │   ├── incidents.py
│   │   ├── metrics.py
│   │   ├── logs.py
│   │   ├── agents.py
│   │   ├── runbooks.py
│   │   ├── approvals.py
│   │   └── auth.py
│   └── ws/
│       └── stream.py       # WebSocket 实时推送
├── models/                 # 数据模型
│   ├── __init__.py
│   ├── db.py               # 数据库连接
│   ├── schema.sql          # 建表脚本
│   └── store.py            # 数据访问层
├── frontend/               # Vue3 前端
│   ├── src/
│   │   ├── views/
│   │   │   ├── Dashboard.vue
│   │   │   ├── IncidentTimeline.vue
│   │   │   ├── AgentStatus.vue
│   │   │   ├── ApprovalPanel.vue
│   │   │   ├── Runbooks.vue
│   │   │   └── History.vue
│   │   ├── components/
│   │   │   ├── MetricChart.vue
│   │   │   ├── LogStream.vue
│   │   │   └── AgentCard.vue
│   │   └── stores/
│   └── ...
├── tests/
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
└── README.md
```

---

## 十二、简历项目描述

> 设计并实现 SentinelOps——基于多智能体协同的 AIOps 智能运维平台。系统内置基础设施模拟器，可生成逼真的时序指标、结构化日志和链路追踪数据，并支持一键注入 DB 连接池耗尽、内存泄漏、依赖超时等故障场景。平台采用事件驱动架构，5 个专业化 Agent（Monitor / Diagnosis / Runbook / Execution / Report）通过事件总线协同完成"异常检测→根因诊断→手册检索→处置审批→自动复盘"的故障响应全闭环。

> 技术上，前端使用 Vue3 + TypeScript + ECharts + WebSocket 构建实时运维工作台；后端使用 FastAPI + asyncio 实现事件驱动架构；Agent 层基于 LangChain + 自研事件框架实现多智能体编排；知识库复用向量检索 + BM25 + RRF + Rerank 的混合检索方案。平台支持 Human-in-the-loop 安全审批、全链路事件审计、MTTR 统计和 Postmortem 自动生成，并通过 Docker Compose 容器化部署。

---

## 十三、面试讲解要点

1. **业务定位**：不是聊天 Agent，是多智能体协同的 AIOps 平台，解决运维场景下"检测→处置"的自动化问题。

2. **架构设计**：事件驱动 + 发布订阅，5 个 Agent 松耦合协作，通过 Event Bus 传递事件，天然可审计、可扩展。

3. **基础设施模拟器**：面试时最常被问"没有真实系统怎么展示"——内置模拟器生成逼真指标和日志，支持故障注入，让整个系统自包含可演示。

4. **多 Agent 协作**：每个 Agent 有明确职责边界，Monitor 用规则引擎（快、低成本），Diagnosis 和 Report 用 LLM（需要推理），Runbook 用 RAG（需要检索），Execution 需要人工审批（安全可控）。

5. **RAG 复用**：运维手册检索复用了向量 + BM25 + RRF + Rerank 的混合检索方案，从求职领域迁移到运维领域，证明检索架构的通用性。

6. **Human-in-the-loop**：不是全自动黑盒，处置动作需要人工审批，体现企业级系统的安全意识。

7. **全链路审计**：每个事件都落库，前端可回放完整时间线，面试时可以讲可观测性。

8. **工程化**：Docker 容器化、CI 自动化测试、结构化日志、健康检查、WebSocket 实时通信。
