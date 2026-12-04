# 企业级招聘 Agent 升级方案

## 目标定位

当前项目已经具备前后端分离、RAG、Tool Calling、岗位库、履历证据、匹配分析、简历定制和投递记录。要让它从“个人求职工具”升级为“企业级应用”，重点不是继续堆模型能力，而是补齐企业业务系统常见的可管理、可追踪、可评估和可部署能力。

推荐升级方向：

```text
智能求职 Agent
-> 企业级招聘智能体平台
-> 面向 HR / 招聘团队 / 面试官的人岗匹配与招聘运营系统
```

## 当前项目显得 demo 的原因

- 业务主体偏个人：当前以单个候选人的求职流程为核心，企业场景感不足。
- 缺少组织维度：没有 workspace、团队、角色、权限等企业应用常见对象。
- 缺少任务化处理：简历解析、JD 解析、向量入库、批量匹配目前更像同步功能，不像生产系统里的任务流水线。
- 缺少可观测性：Agent 调用了哪些工具、耗时多少、失败原因是什么、模型输出是否被采纳，这些没有形成审计数据。
- 缺少质量闭环：匹配结果没有人工反馈、采纳率、误召回、漏召回等评估数据。

## 建议新增模块

### 1. 企业工作区与角色权限

新增对象：

- `Workspace`：企业或团队空间。
- `User`：系统用户。
- `Role`：管理员、招聘负责人、面试官、只读成员。
- `Membership`：用户在工作区内的角色。

价值：

- 项目从个人工具变成企业系统。
- 面试时可以讲权限边界、数据隔离和业务协作。

第一版可以先做轻量实现：

- 后端接口预留 `workspace_id`。
- 数据表增加 `workspace_id` 字段。
- 前端增加工作区选择器。

### 2. 候选人池

将当前 `CandidateProfile` 扩展为企业候选人池：

- `Candidate`：候选人基本信息。
- `CandidateEvidence`：候选人履历证据。
- `CandidateFile`：原始简历文件。
- `CandidateTag`：候选人标签。

价值：

- 从“我维护自己的简历”升级为“企业批量管理候选人”。
- 能支持一个岗位匹配多个候选人，一个候选人匹配多个岗位。

### 3. 异步解析与批量匹配任务

新增任务表：

```text
agent_tasks
- task_id
- workspace_id
- task_type: parse_resume / parse_jd / build_index / match_job / batch_match
- status: pending / running / success / failed
- input_payload
- output_payload
- error_message
- created_at
- updated_at
```

价值：

- 简历解析、Embedding、Rerank、批量匹配都可能耗时，任务化后更接近企业后端设计。
- 可以展示任务状态、失败重试、错误日志。

### 4. 招聘流程看板

新增对象：

- `RecruitmentPipeline`：招聘流程。
- `PipelineStage`：简历筛选、笔试、技术一面、技术二面、HR 面、Offer、淘汰。
- `CandidateApplication`：候选人在某个岗位下的流程状态。
- `StageEvent`：阶段流转记录。

价值：

- 让项目从“生成分析结果”变成“支持真实招聘运营”。
- 前端可以做 Kanban 看板，展示企业应用质感。

### 5. Agent 执行审计

新增对象：

```text
agent_runs
- run_id
- user_id
- workspace_id
- user_message
- final_answer
- success
- latency_ms
- created_at

agent_tool_calls
- call_id
- run_id
- tool_name
- tool_input
- tool_output
- latency_ms
- error_message
- created_at
```

价值：

- 企业级 Agent 不能只看最终回答，必须能追踪每一步工具调用。
- 面试时可以讲可观测性、排障、质量分析。

### 6. 匹配质量反馈

新增对象：

```text
match_feedback
- feedback_id
- analysis_id
- reviewer_id
- label: accurate / partially_accurate / inaccurate
- accepted_suggestions
- rejected_suggestions
- comment
- created_at
```

价值：

- 形成“模型输出 -> 人工审核 -> 反馈优化”的闭环。
- 可以统计推荐采纳率、匹配准确率、误判原因。

### 7. 部署与工程化

建议补充：

- `Dockerfile`
- `docker-compose.yml`
- `.env.example`
- `/health` 健康检查接口
- 结构化日志
- API 文档截图
- 基础 CI：单元测试、compileall、前端 build

价值：

- 简历里可以写“具备本地容器化部署能力”。
- 面试官会更容易判断你不是只会调 API。

## 推荐实施顺序

### 第一阶段：低成本提升项目定位

目标：1 天内完成。

- 修改项目名称和 README 表述。
- 新增企业招聘业务说明文档。
- 将简历项目描述改成企业级招聘智能体平台。
- 新增 `workspace_id`、`candidate_id` 的数据模型设计文档。

### 第二阶段：补业务厚度

目标：2-4 天完成。

- 将单候选人档案升级为候选人池。
- 支持一个岗位对多个候选人批量匹配。
- 新增岗位维度的候选人匹配排序列表。
- 前端增加“候选人池”和“岗位候选人排名”页面。

### 第三阶段：补企业工程能力

目标：3-5 天完成。

- 增加异步任务表。
- 将简历解析、JD 解析、知识库入库包装为任务。
- 增加 Agent 执行日志和工具调用日志。
- 前端增加“任务中心”和“Agent 运行日志”页面。

### 第四阶段：补质量闭环

目标：2-3 天完成。

- 增加匹配结果人工反馈。
- 统计匹配结果采纳率和驳回原因。
- 增加基础 Dashboard：岗位数、候选人数、匹配次数、平均匹配分、采纳率。

## 最推荐先做的三个功能

优先级最高：

1. 候选人池：直接改变项目业务定位。
2. 批量人岗匹配：比单个岗位分析更像企业招聘系统。
3. Agent 执行审计：最能体现 Agent 工程化能力。

这三个做完后，简历项目就可以从“求职 Agent demo”升级为“企业级招聘智能体平台”。

## 简历中不要提前写的内容

下面这些如果没有真正实现，不建议写成已完成：

- 多租户权限。
- Docker 生产部署。
- 异步任务队列。
- 大规模并发。
- 线上监控告警。
- 准确率提升百分比。

可以写成“设计了扩展方案”或“预留了扩展点”，但不要写成项目成果。
