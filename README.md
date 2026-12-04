# Career RAG Agent

基于 **Vue 3 + FastAPI + RAG + Tool Calling** 的智能求职工作台，采用**双空间架构**：候选人空间覆盖个人求职全流程（维护履历证据、一键导入岗位 JD、分析匹配度、生成定制简历、记录投递进度、面试题库、AI 模拟面试、实时提词），面试官空间供面试官管理候选人、组织结构化面试并生成评估报告；另设岗位雷达自动聚合开放岗位源，投递包一键打包求职材料。

> 提供两种启动方式：**Docker Compose 一键启动**（推荐）与**本地环境启动**。所有依赖版本已固定，通过 **154 项单元测试**验证。

## 项目亮点

- **前后端分离**：Vue 3 + TypeScript + Element Plus 构建工具型工作台，FastAPI 提供 REST API。
- **RAG 资料库**：支持 PDF / Markdown / TXT 上传，文档切分后写入 Chroma，并通过来源片段支撑回答。
- **混合检索**：向量检索结合 BM25 中文关键词检索，使用 RRF 融合排序，并支持相似度阈值与 rerank。
- **Tool Calling Agent**：智能助手可自主调用岗位、履历、匹配分析、简历定制、资料库问答等工具。
- **简历定制闭环**：基于已确认履历证据和目标岗位生成定制表述，支持保存版本并导出 Word / PDF。
- **岗位一键导入**：粘贴招聘页 URL 自动抓取正文并用大模型解析为结构化岗位，或粘贴 JD 文本智能解析，LLM 不可用时启发式降级。
- **双空间架构**：候选人空间与面试官空间分离。面试官空间通过口令门禁（`INTERVIEWER_PASSCODE`，token 由口令 SHA256 派生）进入，可查看候选人概览、创建结构化面试会话、逐轮记录问答并打分、结束后自动生成 AI 综合评估报告。
- **岗位雷达**：自动抓取开放岗位源（RemoteOK、WeWorkRemotely、V2EX 远程工作节点），按订阅关键词过滤并去重，攒成候选池后一键转入岗位库。
- **半自动投递包**：一键聚合岗位详情、匹配分析、定制简历、求职信与投递清单，方便复制粘贴到目标招聘网站完成投递（不做全自动投递，避免账号风控风险）。
- **面试训练闭环**：面试题库 + 作答复盘 + AI 模拟面试（5 种面试类型、难度配置、逐轮证据深挖追问、四维评分、参考答案、综合报告、成长趋势分析），支持**语音面试**与**实时提词器**，模型不可用时自动降级，离线也能用。
- **实时提词器**：面试中输入（或说出）面试官的问题，秒级返回可口述的回答要点、关键词与注意事项，RAG 检索资料库与履历证据作为依据。
- **求职材料生成**：基于岗位 JD + 简历版本 + 履历证据生成求职信与跟进邮件草稿，自动存入投递事件。
- **ATS 关键词缺口报告**：JD 关键词对照简历与履历证据，输出命中/缺口清单、覆盖率与优化建议。
- **投递流程追踪**：投递看板 + 日历视图 + 状态流转 + 事件时间线 + 投递后自动生成 3/7/14 天跟进提醒 + Offer 对比 + 逾期高亮。
- **数据可迁移**：全量 JSON 导入导出、投递 CSV 导出，数据不锁死在 SQLite。
- **求职数据看板**：投递漏斗、趋势、匹配分、面试分、反馈采纳率、Agent 成功率。
- **工程化存储**：业务数据使用 SQLite，RAG 向量数据使用 Chroma，保留 JSON 迁移脚本。
- **可测试**：覆盖 RAG、DashScope Embedding、岗位导入与解析、Agent、面试引擎、语音引擎、面试官空间、岗位雷达、工作区 API 等 154 项测试。

## 技术栈

| 层级 | 技术 |
|---|---|
| 前端 | Vue 3、TypeScript、Vite、Element Plus、Pinia、Vue Router、Axios、marked |
| 后端 | FastAPI、Pydantic、Uvicorn |
| Agent | LangChain Tool Calling、ReAct 多步工具调用 |
| 面试训练 | interview_engine（出题/证据深挖追问/四维评分/参考答案/趋势报告）、voice_engine（语音转写与播报） |
| 岗位导入 | job_import（URL 抓取 + HTML 正文提取 + LLM 结构化解析 + 启发式降级） |
| 岗位雷达 | job_radar（RemoteOK / WWR / V2EX 开放源聚合抓取 + 关键词过滤 + URL 去重） |
| LLM | DashScope OpenAI 兼容接口，默认 `qwen3.8-2.4t-a95b` |
| Embedding | DashScope `text-embedding-v4`（768 维） |
| 语音 | `qwen3.5-omni-plus`（全模态，语音进出）、`qwen-audio-3.1-asr-flash-streaming`（流式 ASR） |
| 检索 | Chroma、BM25、jieba、RRF、DashScope Rerank |
| 存储 | SQLite、JSON 迁移兼容 |
| 导出 | python-docx、reportlab |
| 测试 | unittest、mock |

## 系统架构

```mermaid
flowchart LR
  Candidate["候选人"] --> Vue["Vue 3 前端<br/>档案 / 岗位 / 匹配 / 简历<br/>投递 / 面试 / 提词 / 工作台<br/>岗位雷达"]
  Interviewer["面试官（口令门禁）"] --> Vue
  Vue --> API["FastAPI 后端"]

  API --> Store["CareerStore<br/>SQLite"]
  API --> RAG["RagAssistant"]
  API --> Agent["CareerAgent<br/>Tool Calling"]
  API --> Interview["InterviewEngine<br/>出题 / 追问 / 评分 / 报告"]
  API --> Voice["VoiceEngine<br/>Omni 语音 / 流式 ASR"]
  API --> JobImport["JobImport<br/>URL 抓取 + JD 解析"]
  API --> Radar["JobRadar<br/>开放岗位源聚合"]
  API --> InterviewerAPI["/interviewer/*<br/>候选人管理 / 结构化面试评分"]

  RAG --> Chroma["Chroma 向量库"]
  RAG --> BM25["BM25 / jieba"]
  RAG --> DashScope["DashScope<br/>Chat / Embedding / Rerank"]

  Interview --> Evidence["履历证据上下文"]
  Interview --> LLM["聊天模型（不可用时规则降级）"]
  Voice --> DashScope
  JobImport --> LLM
  Radar --> Sources["RemoteOK / WWR / V2EX<br/>JSON / RSS"]

  Agent --> Tools["工具集合"]
  Tools --> Store
  Tools --> RAG
```

## 功能模块

### 个人档案

- 维护姓名、电话、邮箱、城市、求职意向、个人简介等基础信息。
- 维护教育背景、专业技能、项目经历、奖项成果、求职意向等履历证据。
- 支持上传简历文件并自动解析回填，用户确认后再进入匹配和定制流程。

### 岗位库

- **快速导入**：粘贴招聘页 URL，自动抓取页面正文并用大模型解析为结构化岗位（公司/岗位/地点/技能要求）。
- 支持手动录入 JD、粘贴 JD 文本智能解析，或上传 PDF / Markdown / TXT 岗位文件。
- 自动提取公司、岗位、地点、必备技能、加分技能、实习要求；解析失败时启发式规则兜底。
- 保留原始 JD，便于后续复核和重新分析。
- **ATS 关键词缺口报告**：JD 关键词对照简历版本与履历证据，输出命中/缺口清单、覆盖率与优化建议。

### 岗位雷达

- **开放岗位源聚合**：自动抓取 RemoteOK（JSON API）、WeWorkRemotely（RSS）、V2EX 远程工作节点（RSS），无需任何账号或 API Key。
- **订阅关键词过滤**：维护多组关键词（岗位名、技术栈等），只保留命中的岗位，并按 URL 去重。
- **候选池管理**：查看抓取到的岗位摘要（公司、地点、薪资、标签），可跳转原文链接、移除或批量刷新。
- **一键转入岗位库**：选中的雷达岗位自动写入岗位库，进入正常的匹配分析 / 简历定制流程。

### 匹配分析

- 关键词基线分析：必备技能与加分技能分开计算。
- 语义增强分析：结合已确认履历证据，生成语义匹配分数和解释。
- 履历变化后保留旧分析作为历史，并标记需要重新计算。

### 简历定制

- 基于目标岗位和选中的履历证据生成定制表述。
- 输出适配判断、证据依据、缺口提示和推荐表述。
- 支持保存定制版本，并导出 Word / PDF。

### 投递记录

- 管理岗位投递状态、使用的简历版本、投递时间和备注。
- 事件时间线：记录状态流转、面试轮次、跟进提醒、Offer 和求职信，前端以时间线展示。
- **自动跟进提醒**：投递状态变为「已投递」时自动生成 3 天感谢信 / 7 天跟进 / 14 天深度跟进三条提醒，逾期标红。
- **AI 求职信与跟进邮件**：基于岗位 JD + 简历版本 + 履历证据一键生成，自动存入事件，支持复制。
- **半自动投递包**：一键聚合岗位详情、匹配分析、定制简历、求职信与投递前检查清单（求职信优先复用已生成版本），复制粘贴到目标招聘网站即可完成投递。

### 面试题库

- 手动录入或 AI 批量生成面试题，按题型（技术/行为/项目/HR/情景）、难度和标签分类。
- 沉淀作答记录与自评，支持 AI 四维评估（内容/逻辑/证据/相关性）与**参考答案**示范，以及复盘笔记。
- 面试资料目录 `面试问答/` 同时作为 RAG 默认参考资料源。

### 模拟面试

- **类型与难度可配置**：技术面 / 行为面 / 项目深挖 / 情景面 / HR 面 / 英文面，难度简单 / 中等 / 困难 / 混合。
- 选定岗位后 AI 自动出题，逐轮作答；每轮生成针对性追问、四项评分与**参考答案**。
- **追问基于履历证据深挖**：把已验证的项目/技能证据注入 Prompt，要求围绕具体细节（技术选型、量化结果、个人贡献）追问。
- 完成后生成综合报告：总分、维度得分、优势、短板、改进建议与录用倾向。
- **成长趋势报告**：跨会话得分趋势、四维累计均分、短板维度定位与改进提示、分类型均分。
- **文字 / 语音双模式**：麦克风录音 → 自动转写 → 评分 → 语音播报追问；面试官题目也可语音播放。
- 复用项目已有的 DashScope 配置；模型不可用时自动降级为规则题库与评分，离线可用。

### 实时提词器

- 面试中把面试官的问题打字输入或**直接说出来**（流式 ASR 转写）。
- 秒级返回可口述的回答要点、关键词、开场白与注意事项，并展示依据来源。
- 要点基于履历证据 + 资料库 RAG 检索生成，资料库不可用时仅用履历证据，不阻塞提词。

### 面试官空间

- **口令门禁**：侧栏顶部切换到面试官身份后需输入口令（`INTERVIEWER_PASSCODE`，默认在 `.env.example` 中提供示例），token 由口令 SHA256 派生并通过 `X-Interviewer-Token` 请求头校验。
- **候选人概览**：汇总所有候选人（模拟面试参与记录）的会话数、最近活动与平均分。
- **结构化面试会话**：面试官创建会话、逐轮记录候选人问答、按四维打分，也支持调用 AI 自动评估。
- **面试报告**：会话结束自动生成综合评估（总分、维度得分、优势短板、录用建议），并回写候选人平均分。

### 求职工作台

- **投递看板**：按状态分列，展示投递天数、匹配分，逾期 7 天以上自动高亮。
- **日历视图**：汇总投递时间、面试轮次、跟进提醒、Offer 日期。
- **Offer 对比**：横向对比公司、岗位、地点、薪资、入职日期与回复截止。
- **数据看板**：投递漏斗、近 30 天趋势、匹配分/面试分、反馈采纳率、Agent 成功率。
- **导入导出**：全量 JSON 备份/恢复（按主键去重）、投递数据 CSV 导出。

### 参考资料库

- 支持资料上传、删除、重建索引。
- 支持资料问答、检索调试、摘要生成和历史记录管理。
- 回答必须基于检索片段，资料中没有的信息会明确提示未找到。

### 智能助手

- 通过自然语言调用工具完成求职任务。
- 支持查询个人档案、列出岗位、分析匹配度、检索资料库、定制简历。
- 支持多步工具调用，并在前端展示工具执行过程。

## 效果截图

| 页面 | 截图 |
|---|---|
| 个人档案 | ![个人档案](docs/screenshots/profile.png) |
| 岗位库（URL 快速导入） | ![岗位库](docs/screenshots/jobs.png) |
| 匹配分析 | ![匹配分析](docs/screenshots/analysis.png) |
| 简历定制 | ![简历定制](docs/screenshots/resume.png) |
| 投递记录（事件/ATS/求职信） | ![投递记录](docs/screenshots/applications.png) |
| 半自动投递包（清单/简历/求职信） | ![投递包](docs/screenshots/application-package.png) |
| 面试题库 | ![面试题库](docs/screenshots/interview.png) |
| 模拟面试（类型/难度配置） | ![模拟面试](docs/screenshots/mock-interview.png) |
| 实时提词器 | ![实时提词器](docs/screenshots/live-assist.png) |
| 岗位雷达（开放岗位源聚合） | ![岗位雷达](docs/screenshots/job-radar.png) |
| 面试官空间（口令门禁） | ![面试官空间](docs/screenshots/interviewer-space.png) |
| 求职工作台 | ![求职工作台](docs/screenshots/workspace.png) |
| 参考资料库 | ![参考资料库](docs/screenshots/library.png) |
| 智能助手 | ![智能助手](docs/screenshots/agent.png) |

## 快速开始

### 方式一：Docker Compose（推荐，一键启动前后端）

前置条件：安装 Docker 与 Docker Compose v2。

```bash
# 1. 准备配置（填写 DASHSCOPE_API_KEY）
cp .env.example .env

# 2. 一键构建并启动
docker compose up -d --build

# 3. 查看状态
docker compose ps
```

- 前端页面：<http://127.0.0.1:5173/>
- 后端 API 文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/health>

端口可通过 `.env` 中的 `BACKEND_PORT` / `FRONTEND_PORT` 修改。详细命令见 `Makefile`（`make help`）。

### 方式二：本地环境启动

前置条件：Python 3.10+、Node.js 20+。

```bash
# 1. 创建虚拟环境并安装依赖
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. 准备配置
cp .env.example .env               # Windows: copy .env.example .env
# 编辑 .env，填入 DASHSCOPE_API_KEY

# 3. 启动后端（终端 1）
python -m uvicorn api.main:app --reload --port 8000

# 4. 启动前端（终端 2）
cd frontend
npm install
npm run dev
```

- 前端页面：<http://127.0.0.1:5173/>
- 后端 API 文档：<http://127.0.0.1:8000/docs>

若使用 conda，可将虚拟环境步骤替换为 `conda create -n Agent python=3.10` 并 `conda activate Agent`；这不是必须项。

## 使用流程

推荐按照下面顺序体验：

```text
岗位雷达 -> 岗位库(URL导入/ATS报告) -> 匹配分析 -> 简历定制 -> 投递记录(自动跟进/求职信/投递包)
                  |                                      |
                  v                                      v
               参考资料库                 面试题库 -> 模拟面试 -> 实时提词器
                  |                                      |
                  v                                      v
               智能助手 <---------------------------- 复盘与报告

面试官（另一身份）：口令进入面试官空间 -> 查看候选人 -> 结构化面试记录与打分 -> AI 面试报告
```

1. 在个人档案中录入或导入履历，并确认履历证据。
2. 在岗位雷达订阅关键词并抓取开放岗位源，把合适的岗位一键转入岗位库；也可直接粘贴招聘链接导入。
3. 在岗位库中查看 JD 与 ATS 关键词缺口报告，必要时手动录入 / 上传岗位文件。
4. 在匹配分析中查看能力覆盖、缺口和优化建议。
5. 在简历定制中选择岗位和证据，生成定制表述并保存版本。
6. 在投递记录中记录投递状态；状态变为「已投递」后自动生成跟进提醒，可用「求职信」按钮生成求职信与跟进邮件，投递前打开「投递包」一键复制全部材料。
7. 在面试题库中生成或录入题目，作答后查看 AI 评估、参考答案并写复盘。
8. 在模拟面试中选择面试类型与难度，完成一轮完整面试（文字或语音作答），逐轮获得追问与综合报告，并在成长趋势中查看进步。
9. 面试前打开实时提词器，输入或说出面试官的问题，快速获取回答要点。
10. 在求职工作台中查看看板、日历、Offer 对比和数据看板；定期导出 JSON 备份。
11. 在参考资料库中上传简历规范、面试资料、公司资料等，用 RAG 问答辅助求职。
12. 在智能助手中用自然语言串联多个工具。
13. 切换到面试官身份（口令门禁）：创建结构化面试会话，逐轮记录候选人问答并打分，结束后自动生成 AI 面试报告。

## RAG 流程

```mermaid
flowchart TD
  A["上传 PDF / Markdown / TXT"] --> B["文档解析"]
  B --> C["RecursiveCharacterTextSplitter 切分"]
  C --> D["DashScope Embedding"]
  D --> E["Chroma 向量库"]
  C --> F["BM25 中文关键词索引"]
  G["用户问题"] --> H["向量召回 + BM25 召回"]
  H --> I["RRF 融合排序"]
  I --> J["相似度阈值过滤"]
  J --> K["可选 Rerank"]
  K --> L["拼接 context"]
  L --> M["调用聊天模型生成回答"]
  M --> N["返回答案与来源"]
```

## Tool Calling 工具

智能助手目前封装了 8 个工具：

| 工具 | 作用 |
|---|---|
| `search_knowledge` | 检索参考资料库片段 |
| `ask_knowledge` | 基于参考资料库回答问题 |
| `list_jobs` | 列出岗位 |
| `get_job` | 查看岗位详情 |
| `analyze_match` | 运行岗位匹配分析 |
| `list_evidence` | 查看履历证据 |
| `tailor_resume` | 生成简历定制建议 |
| `get_profile` | 查看个人档案 |

## 数据存储

```text
data/career.db       SQLite 业务数据
data/chroma/         Chroma 向量库
data/bm25/           BM25 索引
data/uploads/        参考资料上传文件
data/resume_uploads/ 简历上传文件
data/job_uploads/    岗位上传文件
data/job_radar.json  岗位雷达订阅关键词与雷达池数据
data/history.jsonl   RAG 问答历史
```

如果已有 JSON 数据，可以运行：

```powershell
python migrate_json_to_sqlite.py
```

## 测试

```bash
python -m unittest discover -s tests -v
python -m compileall -q agent.py rag_agent.py career_store.py db.py tools.py api_client.py bm25_index.py resume_export.py job_import.py job_radar.py interview_engine.py voice_engine.py api evals
```

也可使用 `make test` / `make check`。CI（`.github/workflows/ci.yml`）会在 push / PR 时自动运行后端测试、编译检查与前端构建。

当前测试覆盖：

- DashScope Embedding 响应解析
- 文档上传、删除、历史记录管理
- 检索阈值和 `score=None` 兜底
- 岗位 JD 解析、URL 正文提取与智能导入
- 匹配分析、简历定制与 ATS 关键词缺口报告
- 面试引擎（多类型出题、证据深挖追问、评分、参考答案、趋势报告）
- 实时提词与求职信生成（LLM 与离线降级）
- 投递自动跟进提醒、事件时间线与半自动投递包
- 面试官空间（口令派生 token 鉴权、候选人管理、结构化面试评分与报告）
- 岗位雷达（开放岗位源抓取解析、关键词过滤、URL 去重、转入岗位库）
- Tool Calling Agent 的对象式/字典式 tool call 兼容
- CareerStore 的履历、岗位、分析、投递、版本管理

## 评测

项目提供多测评集评估入口，避免只用少量 seed case 得出虚高指标。当前评测分为 Agent 工具路由和 RAG 检索两类，并按 suite 分开统计：

- Agent：核心能力种子集、真实工作流扩展集、鲁棒性与防误调用集。
- RAG：核心资料种子集、中文改写泛化集、岗位定制问答集。
- 指标：Agent 统计 pass rate、tool path accuracy、tool precision / recall；RAG 统计 Recall@K、MRR@K、Hit Rate@K。

稳定回归评测：

```bash
python evals/multi_eval.py --live-agent --live-retrieval --k 5 --output evals/latest_multi_metrics.json
```

默认配置下，Agent 使用 `fixture_tools` 固定生成型工具输出，真实执行路由、工具选择和错误处理；RAG 使用 `bm25_only` 作为稳定离线关键词基线。需要评估真实向量检索、BM25 融合和 Rerank 时执行：

```bash
python evals/multi_eval.py --live-retrieval --retrieval-mode hybrid_live --k 5
```

需要单独测试模型自主工具选择能力时执行：

```bash
python evals/multi_eval.py --live-agent --agent-routing-modes llm_autonomy --output evals/latest_multi_metrics.json
```

当前指标应作为小样本回归指标使用，不应直接表述为线上泛化准确率。正式汇报效果前，应继续扩展 50 条以上人工标注问题，并把真实用户反馈和失败样本沉淀进评测集。

## 项目结构

```text
.
├── agent.py / rag_agent.py / career_store.py / db.py   # 核心业务与 Agent
├── interview_engine.py     # AI 面试引擎（多类型出题/证据深挖追问/评分/参考答案/趋势报告，含离线降级）
├── voice_engine.py         # 语音引擎（Omni 语音进出 + 流式 ASR 转写）
├── job_import.py           # 岗位导入（URL 抓取 + JD 智能解析，含启发式降级）
├── job_radar.py            # 岗位雷达（RemoteOK / WWR / V2EX 聚合抓取 + 关键词过滤）
├── api/                    # FastAPI 路由（含 /health、面试、语音、提词、岗位导入、雷达、面试官空间、工作区 API）
├── frontend/               # Vue 3 前端（题库、模拟面试、实时提词器、工作台、投递事件、岗位雷达、面试官空间）
├── documents/              # RAG 内置参考文档
├── 面试问答/                # RAG 默认参考资料目录（见 rag_agent.py DEFAULT_REFERENCE_DIRS）
├── evals/                  # 多测评集评估
├── tests/                  # 154 项单元测试
├── docs/                   # 设计文档、升级方案、截图
├── data/                   # 运行时数据（SQLite / Chroma / BM25 / 上传文件，不入 Git）
├── nexusai/                # 第三方项目副本，与本系统无关，已加入 .gitignore
├── Dockerfile / docker-compose.yml                    # 容器化部署
├── Makefile                # 常用命令入口（make help 查看）
└── .github/workflows/ci.yml                           # 持续集成
```

## 注意事项

- `.env`、`data/`、`output/`、`tmp/`、`frontend/node_modules/`、`frontend/dist/`、`nexusai/` 不应提交到 Git，已写入 `.gitignore`。
- `requirements.txt` 固定为已验证版本；升级 LangChain 大版本前请先跑全套测试。
- 聊天模型和嵌入模型不要混用：聊天模型负责理解和生成，嵌入模型负责向量化。
- 更换 Embedding 模型后需重建 RAG 索引（资料库页面提供「重建索引」，或删除 `data/chroma` 与 `data/bm25` 后重新上传）。
- 语音面试：语音播报使用全模态模型（`OMNI_MODEL`，默认 `qwen3.5-omni-plus`），语音输入转写使用流式 ASR（`ASR_MODEL`，默认 `qwen-audio-3.1-asr-flash-streaming`），音色可用 `OMNI_VOICE` 配置，默认 Tina；音频输入需小于 10MB。语音接口不可用时前端自动降级为文字作答。
- 面试官空间：在 `.env` 中配置 `INTERVIEWER_PASSCODE`（默认 `interviewer2026`，部署时务必修改），口令是面试官身份的唯一凭据，请勿泄露。
- AI 生成的简历建议必须基于用户确认过的履历证据，不应凭空补经历。
- `nexusai/` 是早期学习的第三方项目副本，不属于本系统，建议移出仓库目录单独保存。
