# 面试问答总览

这份目录用于准备两个项目的面试表达。面试时一定要把两个项目区分开：

- **项目一：基于 RAG 与 Tool Calling 的智能选岗及简历定制 Agent**
  - 定位：大模型应用开发项目。
  - 重点：RAG、Agent、Tool Calling、FastAPI、Vue、SQLite、Chroma、BM25/RRF/Rerank、资料问答、岗位匹配、简历定制。
  - 不要说：这个项目做了 SFT、DPO、GRPO。

- **项目二：CS336 大语言模型训练与对齐复现项目**
  - 定位：模型训练与后训练基础复现项目。
  - 重点：Transformer、Tokenizer/BPE、PyTorch 训练流程、SFT、DPO、GRPO、LoRA、vLLM、pytest。
  - 不要说：它是智能选岗 Agent 的一部分。

推荐面试表达：

> 我的主项目是一个 RAG + Agent 应用，主要体现大模型应用开发和工程落地能力。另一个 CS336 项目是我为了补模型底层和后训练基础做的课程复现，帮助我理解 Transformer、SFT、DPO、GRPO 和 LoRA。两个项目不是同一个系统，但一个偏应用落地，一个偏模型机制理解，所以放在简历里是互补关系。

如果被问两个项目的关系，可以回答：

> RAG 项目没有做模型微调，主要通过 Prompt、检索增强、Rerank 和 Tool Calling 控制生成效果。SFT、DPO、GRPO 是我在 CS336 项目里单独复现和学习的内容，用来补充对模型训练和对齐机制的理解。

复习顺序建议：

1. 先背熟 `01_RAG_Agent项目面试问答.md`，这是主项目，面试最可能展开。
2. 再准备 `02_CS336项目面试问答.md`，用于回答模型基础、后训练和简历第二项目追问。
3. 回答时先讲真实实现，再讲后续优化，不要把未来计划说成已经完成。
