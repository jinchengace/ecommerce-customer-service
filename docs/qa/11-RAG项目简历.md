# 简历项目：电商售后知识库 RAG 引擎

> 对应代码：`C:\Users\Administrator\PycharmProjects\ai_0119_rag`  
> 说明：项目名、时间、模型名可按实际调整；文中数字（2 条工作流、14 个节点、3 路召回、2 个 Milvus 集合、3 类存储）均来自代码结构，未虚构线上指标。

---

## 详细版（推荐）

### 电商售后知识库 RAG 引擎 | 核心开发
**2026.03 – 2026.05**

**业务背景**

面向电商售后/产品咨询场景，把 PDF/Markdown 产品手册、说明书构建成可检索知识库，支持用户按商品型号提问，系统完成型号确认、多路召回、重排和带图回答。核心解决产品手册非结构化、型号多、图文混排、单路检索召回不足的问题。

**技术栈**

Python、FastAPI、LangGraph、LangChain、Qwen3-32B / Qwen-VL、BGE-M3、BGE-Reranker、Milvus、MinIO、MongoDB、MinerU、SSE、Pydantic、asyncio、MCP（百炼 WebSearch）

**核心工作**

- **知识入库流水线**：基于 LangGraph `StateGraph` 设计 7 节点文档入库流程：文件类型路由 → MinerU PDF→Markdown → VLM 图片理解 + MinIO 图片托管 → 标题感知切分 + 递归切片（保留 `parent_title` / `part`）→ LLM 商品名识别 → BGE-M3 稠密/稀疏向量化 → Milvus 建集合、建索引、幂等写入；支持 PDF/Markdown 批量导入，把非结构化手册转成可检索知识库。
- **查询理解与型号确认**：设计“查询改写 + 商品名识别 + 型号确认”前置链路：LLM 结合多轮历史做指代消解和 query rewrite，JSON 输出 `item_names`；对 item_name 做 Milvus 稠密+稀疏混合检索，按 0.65/0.50 阈值区分“确认型号/候选型号”，候选时反问用户澄清，避免多型号串答。
- **多路召回 + RRF + 精排**：构建 3 路召回：BGE-M3 混合检索（dense+sparse，WeightedRanker）、HyDE 假设性文档检索、MCP 百炼 WebSearch；用加权 RRF（`1/(k+rank)*weight`）融合两路向量结果，再与 Web 结果合并，交给 BGE-Reranker 做 cross-encoder 精排，并用分差断崖算法动态截断 Top-K，兼顾召回覆盖与上下文长度。
- **答案生成与流式交互**：设计面向产品手册的答案 Prompt（参考片段 + 历史 + 关联型号），支持从切片/网页中提取图片 URL，生成图文回答；基于 FastAPI + SSE 实现 ready/progress/delta/final 事件流，支持同步/异步查询、后台任务、任务状态轮询；用 MongoDB 保存多轮会话历史，支持上下文续聊。
- **工程化与存储**：拆分导入/查询两个 FastAPI 服务，支持批量上传、任务状态查询、CORS；封装 Milvus / BGE-M3 / Reranker / LLM 单例客户端与环境配置；设计 Milvus 双集合（chunk / item_name）、1024 维稠密 + 稀疏向量、IP 索引；MinIO 公开读桶托管图片，MongoDB 复合索引支撑按 session 查历史；补全异常降级与日志。

**项目成果**

- 完成从文档入库到问答的端到端 RAG 链路：2 条 LangGraph 工作流、14 个节点、3 路召回、2 个 Milvus 集合、3 类存储（Milvus / MongoDB / MinIO）。
- 支持 PDF/Markdown 批量导入、商品型号确认、图文混排、流式回答与多轮历史；新增产品手册只需走导入流水线，新增检索策略可按节点扩展。
- 形成可复用的 RAG 知识库模板：文档解析、图片理解、切片、向量化、召回、重排、生成、存储各环节解耦。

---

## 精简版（适合一页简历）

### 电商售后知识库 RAG 引擎 | 核心开发
**2026.03 – 2026.05**

- 基于 LangGraph 设计 7 节点文档入库流水线：MinerU PDF→Markdown、VLM 图片理解 + MinIO 托管、标题感知切片、LLM 商品名识别、BGE-M3 稠密/稀疏向量化、Milvus 幂等写入。
- 设计“查询改写 + 型号确认”前置链路：LLM 结合历史做指代消解与 `item_names` 抽取，基于 item_name 混合检索和 0.65/0.50 阈值确认商品型号，候选时反问澄清。
- 构建 3 路召回（BGE-M3 混合检索 / HyDE / MCP 百炼 WebSearch）+ 加权 RRF 融合 + BGE-Reranker 精排，并用分差断崖算法动态截断 Top-K。
- 基于 FastAPI + SSE 实现流式问答、同步/异步查询、任务状态轮询；MongoDB 保存多轮历史，MinIO 托管图片，支持图文回答与上下文续聊。

---

## 与电商客服项目的关系（面试可讲）

两个项目正好互补：

| 项目 | 核心 |
| --- | --- |
| 电商智能客服对话引擎 | LLM 意图路由 + YAML Flow 状态机 + Action/Provider 插件 + 防幻觉 |
| 电商售后知识库 RAG 引擎 | 文档入库 + 多路召回 + RRF + 精排 + 流式图文问答 |

可以这样串：

> 客服引擎负责“理解用户要办什么、把业务流程跑起来”；RAG 引擎负责“把产品手册变成可检索知识，回答知识型问题”。客服引擎的 knowledge 轨道可以直接对接这套 RAG 服务，形成“任务 + 知识”的完整闭环。

---

## 需要你确认的点

- **项目时间**：代码归档日期是 2026-05-12，上文暂写 `2026.03 – 2026.05`，请按实际调整。
- **模型名**：代码默认 `qwen3-32b`，图片理解用 `qwen-vl-plus`；如果实际配置不同，改成真实模型名。
- **指标**：当前代码没有离线评测集，所以没有写“准确率 70%→92%”这类数字。如果你补了评测，建议加：
  - Recall@5 / MRR / NDCG；
  - 首响延迟、P95 延迟；
  - 单篇文档入库耗时、切片数；
  - 型号确认准确率 / 澄清率。
- **文档数量**：不要写“30+ 手册”除非你能确认实际入库数量；代码支持 PDF/Markdown 批量导入即可。
