# 马明磊

**目标方向：AI Agent 应用开发 / 大模型应用后端 / AIGC Agent 全栈开发**  
18654383102 · 18654383102@163.com · [github.com/mml665](https://github.com/mml665)

## 实习经历

### 北京乐盟互动科技有限公司｜AIGC Agent 全栈开发实习生

2026.05 - 2026.08

- 设计多模型统一调度层，封装标准化 LLM 接口，接入文本、图片和视频模型，支持用户级模型配置、API Key 回退、流式输出和深度思考结果透传。
- 设计基于 Orchestrator 的 7 步漫剧生成流程，使用 `StepResult` 状态机管理步骤流转、失败重试、结果传递和镜头级重生成。
- 基于 Redis 实现步骤级并发锁、任务限流、Pub/Sub 状态推送和运行指标统计，并设计 Redis 不可用时的内存状态与进程内队列降级方案。
- 使用 WebSocket、Taro/React 和 OSS 支持从选题、剧本、资产、分镜、生图、视频片段生成到合成发布的端到端内容生产流程。
- 项目支撑 AI 漫剧培训和内容生产场景落地。并行任务数、课程用户数和效率提升数据需以可复核的线上统计口径补充。

## 项目经历

### Career RAG Agent｜基于 RAG 与 Tool Calling 的智能选岗及简历定制系统

个人开发｜2026.04 - 2026.05  
技术栈：Python、FastAPI、Vue 3、TypeScript、SQLite、LangChain Tool Calling、Chroma、BM25、RRF、Rerank、DashScope、pytest

- 面向求职岗位匹配场景设计并实现岗位库、履历证据、匹配分析、简历定制、投递记录、资料库和智能助手等业务模块。
- 构建 PDF/Markdown/TXT 文档处理链路，结合向量检索和 BM25 中文关键词检索，通过 RRF 融合、相似度阈值和 Rerank 完成混合召回，并保留来源片段。
- 基于 LangChain Tool Calling 封装 8 个业务工具，使 Agent 能够按用户意图完成岗位查询、履历检索、匹配分析、简历定制和知识库问答等多步任务。
- 设计“已确认履历证据”约束机制，限制简历定制只能引用用户确认的真实经历，降低生成内容幻觉风险。
- 支持简历版本保存、Word/PDF 导出和投递记录关联；补充离线检索评测入口，可计算 Recall@K、MRR@K 和 Hit Rate@K。

### NexusAI｜智能工厂实时运营与故障诊断平台

个人开发｜2026.08  
技术栈：Python、FastAPI、React、TypeScript、Redis Streams、TimescaleDB、pgvector、Elasticsearch、Docker Compose、Prometheus、Grafana、pytest

- 设计 IoT Collector、Stream Processor、AI Engine、Alert、Analytics、Asset Manager 和 Gateway 等微服务，构建从传感器数据接入、异常检测、诊断、告警到维护预测的事件驱动链路。
- 实现阈值/统计异常检测、线性趋势预测和 RAG 根因分析；无 LLM 配置时自动降级为规则诊断，保证演示链路可运行。
- 增加 `correlation_id` 和 `agent_events` 审计表，串联异常检测与根因诊断事件，提供运行链回放 API 和前端 Agent 执行时间线。
- 使用 Redis Streams、死信队列、熔断、限流、指数退避、健康检查、Prometheus/Grafana 和 GitHub Actions 补齐服务可靠性与可观测性。

### CS336 大语言模型训练与对齐复现项目

个人开发｜2026.03 - 2026.05  
技术栈：Python、PyTorch、Transformer、BPE、SFT、DPO、GRPO、vLLM、pytest

- 实现 Transformer LM 核心组件、训练循环、AdamW、学习率调度、梯度裁剪和 checkpoint 保存/恢复。
- 复现 SFT、DPO、GRPO 关键训练逻辑，结合 pytest、vLLM 和 GSM8K/Math 评测脚本验证训练与评测流程。

## 技能

- **Agent/RAG**：Prompt Engineering、Tool Calling、RAG、Memory、LangChain、Chroma、BM25/RRF、Rerank、检索评测与来源引用。
- **后端工程**：Python、FastAPI、AsyncIO、Redis、MySQL/SQLite、WebSocket、REST API、Docker、Linux、pytest、GitHub Actions。
- **前端开发**：TypeScript、Vue 3、React、Vite、Element Plus、Taro、Axios。
- **模型基础**：PyTorch、Transformer、Tokenizer/BPE、SFT、DPO、GRPO、LoRA、vLLM。
- **模型集成**：OpenAI-compatible API、DashScope/Qwen、DeepSeek 及多模型适配与降级。

## 教育经历

沈阳化工大学｜人工智能硕士｜2025.09 - 2028.06

## 投递前需要补齐的真实指标

- 漫剧平台：峰值并发任务数、课程用户数、单任务平均耗时、效率提升的测量方法。
- Career RAG：评测集规模、Recall@5、MRR@5、工具调用成功率、平均/P95 延迟。
- NexusAI：传感器吞吐、异常检测延迟、诊断耗时、故障恢复时间、测试数量。

