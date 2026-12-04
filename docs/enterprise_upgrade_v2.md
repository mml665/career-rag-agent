# 企业级 AI 人才智能平台 — 升级方案 v2

## 一、诊断：为什么当前项目"demo 感"强

### 1.1 核心硬伤

| # | 问题 | 代码证据 | 企业级标准 |
|---|---|---|---|
| 1 | **单用户锁死** | `db.py` 中 `candidate_profile` 表 `CHECK (id = 1)` | 多租户 + 角色权限 |
| 2 | **全同步调用** | 简历解析、Embedding、Rerank 全部同步阻塞 | 异步任务队列 + 状态追踪 |
| 3 | **Agent 黑盒** | 无执行日志，工具调用无审计 | 全链路日志 + 工具调用审计 |
| 4 | **无质量闭环** | 匹配结果生成即终态 | 人工审核 + 采纳率统计 |
| 5 | **无部署能力** | 手动 `python uvicorn`，CORS `allow_origins=["*"]` | Docker + CI + 健康检查 |
| 6 | **架构扁平** | 路由直接调 Store，无 Service 层 | 分层架构 + 领域模型 |

### 1.2 现有可复用资产

- RAG 混合检索（向量 + BM25 + RRF + Rerank）— 质量不错，直接复用
- LangChain Tool Calling Agent（8 个工具）— 扩展即可
- Vue3 + TypeScript + Element Plus 前端（7 个页面）— 增量改造
- FastAPI 后端（8 个路由模块）— 加 Service 层
- 8 个测试文件 — 持续维护
- SQLite → 可升级为 PostgreSQL（或先用 SQLite + 多租户字段）

---

## 二、目标架构：五层分层

```
┌─────────────────────────────────────────────────────┐
│  Presentation Layer (Vue3 前端工作台)                  │
│  候选人池 | 招聘看板 | 匹配排名 | Agent日志 | Dashboard  │
├─────────────────────────────────────────────────────┤
│  API Gateway (FastAPI 中间件)                          │
│  JWT Auth | RBAC | Workspace隔离 | RateLimit | 审计     │
├─────────────────────────────────────────────────────┤
│  Service Layer (领域服务)                              │
│  候选人服务 | 匹配引擎 | 流程引擎 | Agent编排 | 通知服务   │
├─────────────────────────────────────────────────────┤
│  Agent & Task Layer (异步任务 + 智能体)                │
│  任务队列 | Agent审计 | 质量反馈 | 通知                  │
├─────────────────────────────────────────────────────┤
│  Data Layer (存储)                                    │
│  PostgreSQL/SQLite | Chroma | Redis | MinIO/S3        │
├─────────────────────────────────────────────────────┤
│  DevOps (部署运维)                                    │
│  Docker Compose | GitHub CI | 健康检查 | 结构化日志      │
└─────────────────────────────────────────────────────┘
```

---

## 三、核心升级模块详细设计

### 模块 1：多租户 + 角色权限

**新增数据表：**

```sql
CREATE TABLE workspaces (
    workspace_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    plan TEXT DEFAULT 'free',  -- free / pro / enterprise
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
    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id),
    user_id TEXT NOT NULL REFERENCES users(user_id),
    role TEXT NOT NULL DEFAULT 'viewer',  -- admin / recruiter / interviewer / viewer
    created_at TEXT NOT NULL,
    UNIQUE(workspace_id, user_id)
);
```

**改造点：**
- 所有现有表增加 `workspace_id` 字段
- `candidate_profile` 去掉 `CHECK(id=1)`，改为 `candidate_id TEXT PRIMARY KEY`
- FastAPI 增加 JWT 中间件 + RBAC 装饰器
- 前端增加登录页 + 工作区选择器

**角色权限矩阵：**

| 操作 | admin | recruiter | interviewer | viewer |
|---|---|---|---|---|
| 管理工作区 | ✅ | ❌ | ❌ | ❌ |
| 管理候选人 | ✅ | ✅ | ❌ | ❌ |
| 管理岗位 | ✅ | ✅ | ❌ | ❌ |
| 运行匹配分析 | ✅ | ✅ | ✅ | ❌ |
| 查看匹配结果 | ✅ | ✅ | ✅ | ✅ |
| 管理知识库 | ✅ | ✅ | ❌ | ❌ |
| 使用 Agent | ✅ | ✅ | ✅ | ❌ |
| 查看审计日志 | ✅ | ❌ | ❌ | ❌ |

---

### 模块 2：候选人池 + 双向匹配

**新增数据表：**

```sql
CREATE TABLE candidates (
    candidate_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    name TEXT NOT NULL,
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    city TEXT DEFAULT '',
    target_role TEXT DEFAULT '',
    preferred_locations TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    status TEXT DEFAULT 'active',  -- active / archived / hired
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE candidate_evidence (
    evidence_id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(candidate_id),
    category TEXT NOT NULL,  -- education / skill / project / award / availability
    content TEXT NOT NULL,
    title TEXT DEFAULT '',
    source_file TEXT DEFAULT '',
    source_page INTEGER,
    verified INTEGER DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE candidate_files (
    file_id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(candidate_id),
    filename TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_type TEXT DEFAULT 'pdf',
    parsed INTEGER DEFAULT 0,
    uploaded_at TEXT NOT NULL
);

CREATE TABLE candidate_tags (
    tag_id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(candidate_id),
    tag TEXT NOT NULL,
    created_at TEXT NOT NULL
);
```

**双向匹配：**
- **岗位 → 候选人**：给定一个岗位，匹配所有候选人，按分数排序
- **候选人 → 岗位**：给定一个候选人，匹配所有岗位，按分数排序
- 匹配矩阵：岗位 × 候选人的二维分数表

**新增 API：**
- `POST /api/candidates` — 创建候选人
- `POST /api/candidates/{id}/upload` — 上传简历解析
- `GET /api/candidates` — 列表 + 搜索 + 标签筛选
- `POST /api/jobs/{id}/match-all` — 批量匹配岗位对所有候选人
- `GET /api/jobs/{id}/ranking` — 岗位候选人排名
- `POST /api/candidates/{id}/match-all` — 候选人对所有岗位

---

### 模块 3：异步任务队列

**新增数据表：**

```sql
CREATE TABLE agent_tasks (
    task_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    task_type TEXT NOT NULL,  -- parse_resume / parse_jd / build_index / match_job / batch_match
    status TEXT NOT NULL DEFAULT 'pending',  -- pending / running / success / failed
    input_payload TEXT,  -- JSON
    output_payload TEXT,  -- JSON
    error_message TEXT,
    progress INTEGER DEFAULT 0,  -- 0-100
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);
```

**实现方案（轻量）：**
- 使用 Python `asyncio` + 后台任务（不引入 Celery，保持简单）
- FastAPI `BackgroundTasks` 或简单的轮询线程
- 前端通过 `GET /api/tasks/{id}` 轮询状态
- 支持 `POST /api/tasks/{id}/retry` 重试失败任务

**任务类型：**
- `parse_resume` — 解析简历 PDF → 结构化数据
- `parse_jd` — 解析岗位 JD → 提取技能要求
- `build_index` — 知识库重建索引
- `match_job` — 单岗位匹配所有候选人
- `batch_match` — 批量岗位匹配

---

### 模块 4：Agent 执行审计

**新增数据表：**

```sql
CREATE TABLE agent_runs (
    run_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    user_message TEXT NOT NULL,
    final_answer TEXT,
    success INTEGER DEFAULT 1,
    total_latency_ms INTEGER,
    tool_call_count INTEGER DEFAULT 0,
    model_name TEXT,
    token_usage TEXT,  -- JSON: {prompt_tokens, completion_tokens}
    created_at TEXT NOT NULL
);

CREATE TABLE agent_tool_calls (
    call_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES agent_runs(run_id),
    tool_name TEXT NOT NULL,
    tool_input TEXT,  -- JSON
    tool_output TEXT,  -- JSON
    latency_ms INTEGER,
    error_message TEXT,
    step_index INTEGER NOT NULL,  -- 第几步
    created_at TEXT NOT NULL
);
```

**实现方式：**
- 在 Agent 的工具执行前后插入审计记录
- 前端 Agent 页面增加"运行历史"和"工具调用详情"面板
- 可以按工具名、耗时、成功率做统计分析

---

### 模块 5：质量反馈闭环

**新增数据表：**

```sql
CREATE TABLE match_feedback (
    feedback_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES match_analyses(analysis_id),
    reviewer_id TEXT NOT NULL,
    label TEXT NOT NULL,  -- accurate / partially_accurate / inaccurate
    accepted_suggestions TEXT,  -- JSON array
    rejected_suggestions TEXT,  -- JSON array
    comment TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
```

**Dashboard 指标：**
- 岗位数、候选人数、匹配次数
- 平均匹配分
- 推荐采纳率（accepted / total suggestions）
- 匹配准确率（accurate / total feedback）
- Agent 工具调用成功率
- 任务成功率

---

### 模块 6：招聘流程看板

**新增数据表：**

```sql
CREATE TABLE recruitment_stages (
    stage_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    name TEXT NOT NULL,  -- 简历筛选 / 笔试 / 技术一面 / 技术二面 / HR面 / Offer / 淘汰
    stage_order INTEGER NOT NULL,
    color TEXT DEFAULT '#534AB7'
);

CREATE TABLE candidate_applications (
    application_id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    current_stage_id TEXT NOT NULL REFERENCES recruitment_stages(stage_id),
    status TEXT DEFAULT 'in_progress',  -- in_progress / offered / rejected / withdrawn
    applied_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE stage_events (
    event_id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL REFERENCES candidate_applications(application_id),
    from_stage_id TEXT,
    to_stage_id TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    comment TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
```

**前端 Kanban：**
- 按岗位查看候选人看板
- 拖拽候选人卡片在阶段间流转
- 每次流转自动记录 stage_event
- 支持按阶段筛选、批量操作

---

## 四、分阶段实施计划

### 阶段 1：架构重构 + 多租户（~2天）

**目标：** 打破单用户限制，建立企业级骨架

- [ ] 新增 `workspaces` / `users` / `memberships` 表
- [ ] 所有现有表增加 `workspace_id`
- [ ] `candidate_profile` → `candidates`，去掉 `CHECK(id=1)`
- [ ] 新增 Service 层：`services/candidate_service.py`、`services/job_service.py` 等
- [ ] 路由改为调用 Service，Service 调用 Store
- [ ] FastAPI 增加 JWT 认证中间件
- [ ] 增加 RBAC 权限装饰器
- [ ] 前端增加登录页 + 工作区选择器
- [ ] 修复 CORS 配置（不再 `allow_origins=["*"]`）

### 阶段 2：候选人池 + 双向匹配（~3天）

**目标：** 从"个人简历"升级为"企业候选人管理"

- [ ] 实现 Candidate / CandidateEvidence / CandidateFile / CandidateTag CRUD
- [ ] 简历上传解析支持批量
- [ ] 实现岗位 → 候选人批量匹配
- [ ] 实现候选人 → 岗位批量匹配
- [ ] 匹配结果排序 + 分数矩阵
- [ ] 前端新增候选人池页面
- [ ] 前端新增岗位候选人排名页面
- [ ] Agent 新增工具：`search_candidates`、`batch_match`

### 阶段 3：异步任务 + Agent 审计（~3天）

**目标：** 补齐可观测性和工程化能力

- [ ] 实现 `agent_tasks` 表 + 后台任务执行器
- [ ] 简历解析、JD 解析、知识库入库改为异步任务
- [ ] 批量匹配改为异步任务
- [ ] 实现 `agent_runs` / `agent_tool_calls` 审计记录
- [ ] Agent 执行时自动记录工具调用链
- [ ] 前端新增任务中心页面
- [ ] 前端新增 Agent 运行日志页面
- [ ] 支持任务重试

### 阶段 4：质量闭环 + 部署工程化（~2天）

**目标：** 形成可评估、可部署的完整系统

- [ ] 实现 `match_feedback` 人工标注
- [ ] 实现 Dashboard 统计接口
- [ ] 前端新增 Dashboard 页面（匹配数、采纳率、准确率）
- [ ] 招聘流程看板（Kanban + 拖拽流转）
- [ ] Dockerfile + docker-compose.yml
- [ ] GitHub Actions CI（测试 + compileall + 前端 build）
- [ ] 结构化日志（JSON 格式）
- [ ] `/health` 健康检查接口
- [ ] 完善 Swagger API 文档

---

## 五、技术选型建议

| 组件 | 当前 | 升级后 | 理由 |
|---|---|---|---|
| 数据库 | SQLite | SQLite + workspace_id（或 PostgreSQL） | 先用 SQLite 加字段，后续可平滑迁移 |
| 任务队列 | 无 | asyncio + BackgroundTasks | 不引入 Celery，保持轻量 |
| 认证 | 无 | JWT (PyJWT) | 轻量，不引入 OAuth2 全家桶 |
| 缓存 | 无 | 可选 Redis（后期） | 第一版可以不做 |
| 文件存储 | 本地磁盘 | 本地磁盘（或 MinIO） | Docker 化后用 volume 挂载 |
| 日志 | print/logging | structlog 或 JSON logging | 结构化日志便于检索 |
| CI | 无 | GitHub Actions | 自动跑测试 + lint + build |

---

## 六、升级后的简历项目描述

> 设计并实现企业级 AI 人才智能平台，围绕企业招聘全流程构建候选人管理、岗位需求解析、双向人岗匹配、招聘流程看板、Agent 多工具编排和质量反馈闭环。系统采用 Vue3 + TypeScript + FastAPI 前后端分离架构，支持多租户工作区与角色权限控制（管理员/招聘负责人/面试官），使用 SQLite/Chroma 分别管理业务数据和向量索引，基于 DashScope、LangChain Tool Calling、BM25、RRF 和 Rerank 实现混合检索与多步 Agent 编排。平台补齐异步任务队列、Agent 执行审计（工具调用链/耗时/Token 消耗）、匹配质量人工反馈和招聘 Kanban 看板，并通过 Docker Compose 容器化部署、GitHub Actions CI 和结构化日志提升工程化落地能力。

---

## 七、面试讲解要点升级

1. **业务定位**：不是个人求职工具，是企业招聘智能体平台，支持多租户和角色权限。
2. **架构分层**：前端 → API Gateway（JWT+RBAC）→ Service 层 → Agent & Task 层 → Data 层，职责清晰。
3. **候选人池**：从单候选人升级为批量候选人管理，支持简历批量解析、标签筛选和语义搜索。
4. **双向匹配**：岗位→候选人和候选人→岗位双向匹配，输出排序列表和匹配矩阵。
5. **异步任务**：简历解析、JD 解析、批量匹配改为异步任务，支持状态追踪和失败重试。
6. **Agent 审计**：每次 Agent 运行记录完整工具调用链（输入/输出/耗时/异常），支持回溯和性能分析。
7. **质量闭环**：匹配结果支持人工反馈标注，统计采纳率和准确率，形成"生成→审核→优化"闭环。
8. **工程化**：Docker 容器化部署、CI 自动化测试、结构化日志、健康检查、完整 API 文档。
