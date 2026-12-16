# 为什么不用 LangGraph，而是自己写 YAML 流程

> 关联文档：[01-订单查询双轨道.md](01-订单查询双轨道.md)、[03-任务执行链路.md](03-任务执行链路.md)  
> 本文回答：原答案为什么听起来怪、正确的分层是什么、面试时怎么说更稳。

---

## 1. 原答案哪里怪

原答案：

> 因为电商客服流程更像确定性的业务 SOP……YAML 能让产品和测试也看懂流程，而且 LLM 只能选择已有 flow，安全边界更清楚。LangGraph 更适合复杂 Agent 或 RAG 图……这个项目如果用 LangGraph 也能做，但会增加框架复杂度，收益不明显。

主要有四个问题：

| 问题 | 说明 |
| --- | --- |
| **把两个层次混在一起** | YAML Flow 是「业务 SOP 执行层」的领域 DSL；LangGraph 是「有状态图编排层」的通用框架。两者不是互斥替代关系。 |
| **把安全边界归因于 YAML** | 真正的安全边界是「TurnPlan schema + Validator + flow/command 白名单」，不是 YAML 本身。用 LangGraph 同样可以只暴露固定节点/工具。 |
| **把 LangGraph 说成只适合复杂 RAG** | LangGraph 的核心是 stateful graph orchestration：循环、分支、checkpoint、human-in-the-loop、流式、多 Agent。RAG 只是其中一种应用。 |
| **“框架复杂度”太笼统** | 要说清楚 LangGraph 换来了什么（持久化、恢复、流式、可视化、人在回路），以及当前项目为什么不需要这些。 |

一句话：

> 原答案像在说「因为 YAML 比 LangGraph 好」，但更准确的说法是「它们解决的不是同一层问题，当前项目只需要其中一层」。

---

## 2. 正确的分层

这个项目实际上有两层：

```text
第一层：对话决策 / Agent 编排层
  TurnPlanner → TurnPlan → Validator → Router

第二层：业务 SOP 执行层
  YAML Flow → CommandProcessor → FlowExecutor → Action
```

| 层 | 职责 | 适合的载体 |
| --- | --- | --- |
| 对话决策层 | 理解用户意图、选轨道、选 flow、产出命令 | LLM + 结构化输出 + Validator；复杂时可上 LangGraph |
| 业务执行层 | 收集槽位、推进步骤、调 Action、中断/恢复 | YAML DSL + 小型状态机；也可作为 LangGraph 的 subgraph |

所以更准确的说法是：

> **LangGraph 可以放在第一层做编排；YAML Flow 留在第二层做业务 SOP。两者可以组合，不是二选一。**

如果硬把第二层塞进 LangGraph，业务语义（collect、slot、action_listen、系统流程）会散落在 graph 节点里，最后还是要自己封装一套领域模型。

---

## 3. 这个项目为什么自写 YAML Flow

### 3.1 业务语义非常确定

电商客服的核心流程是 SOP：

```text
收集订单号 → 查订单 → 回复状态
收集订单号 → 查物流 → 回复物流
收集订单号 + 退款原因 → 提交退款 → 回复结果
```

这些步骤不需要 LLM 在每一步自由决策。  
LLM 只需要在入口判断「用户要办哪件事」，然后交给确定性流程执行。

### 3.2 领域模型很小，通用框架反而重

当前 Flow 引擎只需要：

```text
4 种 step：start / collect / action / end
4 种 command：start_flow / resume_flow / cancel_flow / set_slots
系统流程：开场白、收集信息、中断、恢复、取消
运行时：slot、step_id、active_task、active_system_task
```

这套语义用一个小型状态机就能表达；引入通用图框架后，仍然要自己实现这些领域语义，只是多了一层适配。

### 3.3 配置化交付，产品和测试可读

YAML 让流程变成「可 review 的配置」：

- 新增一条业务 Flow，主要改 YAML；
- 产品和测试能直接看懂步骤、槽位、回复文案；
- FDE 现场交付时，改流程不需要改 Python 代码；
- 流程版本可以和代码分开管理。

### 3.4 安全边界清晰

安全边界来自三层约束，不是 YAML 自动给的：

```text
1. Prompt 只给 LLM 可用 flow 列表
2. LLM 只能输出 TurnPlan 结构化 JSON
3. Validator 校验 command 白名单 + flow 是否存在（知识意图对象校验为设计项，当前 demo 未启用）
```

YAML 的作用是让「可用 flow」和「执行步骤」都显式、可枚举、可校验，从而让这条边界更容易落地。

### 3.5 多轮状态机是核心复杂度

这个项目真正复杂的不是「图长什么样」，而是：

- 槽位收集到一半，用户切了意图；
- 流程被中断后如何恢复；
- 系统流程如何抢占业务流程；
- `action_listen` 如何把控制权交还用户；
- 下一轮如何从持久化状态继续。

这些用 `active_task / active_system_task / step_id / slots` 直接建模更直观。  
LangGraph 也能做，但需要按它的 state/channel 模型重新组织。

### 3.6 依赖与排障成本

当前规模下，自研执行器的好处是：

- 依赖少，部署简单；
- 出问题可以直接读代码定位；
- 不需要学习/调试框架的 checkpoint、channel、graph 编译等概念；
- 对团队来说，YAML + 几个核心类更容易维护。

---

## 4. LangGraph 真正适合什么

LangGraph 的价值不在「RAG」三个字，而在**有状态、可循环、可中断、可恢复的图编排**：

| 能力 | 典型场景 |
| --- | --- |
| 循环 / 反思 | Plan-and-Execute、Reflection、重试 |
| 条件分支 | 多路路由、按状态选择下一节点 |
| 并行子图 | 多路检索、map-reduce、并行工具调用 |
| Checkpoint / 恢复 | 长任务、断点续跑、跨会话恢复 |
| Human-in-the-loop | 人工审批、人工接管 |
| Streaming | token/event 流式输出 |
| Multi-Agent | 多个 Agent 协作/交接 |

如果项目出现这些需求，LangGraph 的收益就会明显大于自研。

---

## 5. 推荐面试回答

### 5.1 完整版

> 不是 LangGraph 做不了，而是它和我们的 YAML Flow 不在一个层次。LangGraph 是通用的有状态图编排框架，强在循环、分支、checkpoint、human-in-the-loop、多 Agent；我们的 YAML 是电商客服 SOP 的领域 DSL，强在把「收集订单号 → 查订单 → 回复」这种确定性流程配置化。
>
> 这个项目里 LLM 只负责产出 TurnPlan，执行层是确定性状态机，所以用一个小型 FlowExecutor 更直接。真用 LangGraph，外层 Agent 编排可以用它，但内层 SOP 还是得定义一套领域模型，否则业务语义会散落在 graph 节点里。
>
> 当前没有多 Agent、复杂循环、长任务恢复这些需求，引入 LangGraph 的收益不明显；如果以后要做多路检索、并行子图、反思循环或人工审批，我会把现有 YAML Flow 作为 subgraph/tool 接进 LangGraph。

### 5.2 30 秒版

> LangGraph 是通用图编排，YAML Flow 是业务 SOP DSL。我们不是排斥 LangGraph，而是当前阶段业务确定性高、流程需要产品/测试可读可改，自研小状态机更合适。LLM 只选 flow，不自由执行。等出现多 Agent、循环反思、长任务恢复，再引入 LangGraph，把现有 Flow 当 subgraph 接进去。

### 5.3 一句话总结

> **不是「YAML 比 LangGraph 好」，而是「当前项目的主要矛盾是业务 SOP 的确定性与可配置性，不是通用图编排」；等矛盾变成多 Agent/循环/长任务恢复时，再引入 LangGraph。**

---

## 6. 三个追问

### 6.1 LangGraph 和 LangChain 区别？

**一句话**：LangChain 是 LLM 应用的「组件库 + 链式组合」，LangGraph 是「有状态图编排运行时」；两者不是升级替代关系，可以组合。

| 维度 | LangChain | LangGraph |
| --- | --- | --- |
| 定位 | 模型、Prompt、Parser、Retriever、Tool、Memory 等组件；Runnable/LCEL 链式组合 | StateGraph：节点、边、条件边、共享 State、checkpoint、interrupt |
| 控制流 | 主要是链式/DAG；循环和 Agent 需要额外封装 | 原生支持循环、条件分支、并行、子图 |
| 状态 | 以消息/上下文为主，业务状态要自己管 | 显式 State + reducer + 持久化 |
| 长任务/恢复 | 需要自己实现 | checkpointer、时间旅行、断点恢复 |
| Human-in-the-loop | 需要自己实现 | interrupt/resume 原生支持 |
| 适用 | RAG、工具调用、快速拼装 | 多步 Agent、多 Agent、长任务、需要恢复/审批的流程 |
| 关系 | 组件层 | 编排层；可复用 LangChain 的模型/工具组件，不是替代 |

**本项目的位置：**

- `TurnPlanner` 用 `PromptTemplate | llm_client | JsonOutputParser`，`ClarifyResponder` 用 `PromptTemplate | llm_client | StrOutputParser` → **LangChain 在模型调用/解析层**；
- 编排是自研 `TurnPlan → Validator → CommandProcessor → FlowExecutor`，**没有用 LangGraph**；
- 所以三层是：LangChain 组件层、YAML Flow 业务执行层、LangGraph 可选编排层。

**面试话术：**

> LangChain 是积木和流水线，LangGraph 是状态机和流程图运行时。我们用 LangChain 调模型、解析 JSON，用 YAML Flow 跑业务 SOP；LangGraph 不是 LangChain 的升级版，它解决的是循环、状态、恢复和人工介入，当前场景不需要。

### 6.2 YAML 的安全边界是 YAML 给的吗？

**结论：不是。** YAML 只是数据格式，`safe_load` 只解决“反序列化不执行任意 Python 对象”，不解决业务越权、资源耗尽、条件注入。

**真正的边界由代码和部署共同提供：**

| 层 | 当前做法 | 作用 |
| --- | --- | --- |
| 加载 | `yaml.safe_load`（`task/loader.py`） | 禁止 `!!python/object` 之类反序列化执行 |
| Schema | 只认 `start/collect/action/end` 四种 step，未知类型直接失败 | 限制可表达的步骤 |
| Action | `ActionRegister` 注册表；`ActionRunner` 只取注册过的 Action | 不能调用任意函数/接口 |
| 命令 | `TurnPlanValidator` 白名单 + `CommandProcessor` 只处理四类命令 | LLM 不能自由改状态 |
| 内部流程 | `CommandProcessor` 拦截 `system_` 前缀 | 不能直接启动内部系统流程 |
| 部署 | YAML 来自仓库、代码评审、只读配置、版本化 | 不让用户/LLM 动态写 YAML |
| 运行 | 外部接口用服务端凭证、超时、重试、幂等、出站白名单 | 降低动作风险 |

**YAML 自身也有坑：**

- YAML bomb（锚点/别名展开）→ 限制文件大小、别名数、嵌套深度；
- 重复 key、隐式类型转换 → 严格 schema + 拒绝重复；
- 断链、循环、未知 action → 加载时 lint；
- secrets 写进 YAML → 用环境变量/密钥管理。

**当前 demo 的一个风险**：`FlowExecutor._eval_condition` 用 Python `eval` 求值条件（`task/flow/executor.py`）。如果 YAML 是可信研发配置，风险可控；如果允许业务方/租户/LLM 编辑 YAML，这就是代码执行漏洞。生产应换成白名单表达式求值（如 simpleeval/AST 白名单），并保留审计。

**面试话术：**

> 不是 YAML 给了安全边界。YAML 只让流程显式、可枚举；真正的边界是 `safe_load` + schema + Action 注册表 + Validator + CommandProcessor + 部署权限。当前 demo 条件表达式用了 eval，这是简化，生产会换成安全表达式引擎。

### 6.3 如果重做会怎么选？

**先看约束，不看技术热度。**

| 判断项 | YAML Flow / 小状态机 | LangGraph | Temporal 类 durable workflow |
| --- | --- | --- | --- |
| 流程确定性 | 高，步骤可枚举 | 中低，动态分支/循环 | 高，但长事务/定时/重试多 |
| 谁维护流程 | 产品/测试/FDE 要读要改 | 研发为主 | 研发/平台 |
| 状态复杂度 | 小，领域语义固定 | 大，多 Agent/共享状态 | 大，长生命周期 |
| 恢复/HITL | 简单断点 | 原生 checkpoint/interrupt | 原生 durable execution |
| 迭代速度 | 改配置即可 | 改图/节点 | 改 workflow |
| 运维成本 | 低 | 中 | 高 |

**当前电商小二**：确定性 SOP、LLM 只选 flow、流程要产品/测试可读 → **仍然选 YAML Flow + 小状态机**。但重做会补：

- 加载时 schema 校验 + lint（step/link/action/slot）；
- flow 版本化 + 灰度/回滚；
- 条件表达式沙箱，去掉 `eval`；
- 执行 trace/可视化 + 回归 case；
- YAML 与代码的边界：YAML 只描述流程，业务计算放 Action/Provider。

**如果范围变了：**

- 多 Agent、复杂循环、反思、人工审批、长任务恢复 → LangGraph 做外层编排，YAML Flow 作为 subgraph/tool，不把 SOP 拆成 graph 节点；
- 跨天、定时、大量重试、人工工单 → Temporal 类 durable workflow 更合适；
- 简单线性 RAG/工具调用 → 不需要 LangGraph，LangChain/直接代码即可。

**面试话术：**

> 如果还是现在这个范围，我仍然选 YAML Flow，因为它匹配“高确定 SOP + 业务可读 + 小状态机”；但会补 schema、版本、条件沙箱和可观测。如果范围变成多 Agent、长任务、人工审批，我会引入 LangGraph 做外层编排，把现有 YAML 当 subgraph/tool，而不是重写所有流程。选型看约束，不看哪个框架更热。

### 6.4 60 秒连答

> LangChain 是组件库/流水线，LangGraph 是有状态图编排；我们用 LangChain 调模型和解析 JSON，用 YAML Flow 跑业务 SOP，没有上 LangGraph。YAML 不是安全边界，`safe_load` 只防反序列化执行；真正的边界是 schema、Action 注册表、Validator、CommandProcessor 和部署权限。当前 demo 条件表达式用了 eval，这是简化，生产会换安全表达式引擎。如果重做，同样场景我仍选 YAML Flow，但补 schema、版本、沙箱和可观测；出现多 Agent、复杂循环、长任务恢复，再把 YAML 作为 subgraph/tool 接进 LangGraph。

### 6.5 代码落点

| 主题 | 文件 |
| --- | --- |
| LangChain 调用/解析 | `plan/turn_planner.py`、`clarify/responder.py`、`knowledge/responder.py` |
| YAML 加载 | `task/loader.py`（`yaml.safe_load`） |
| step 白名单 | `task/flow/steps.py`（`start/collect/action/end`） |
| Action 注册表 | `task/action/register.py`、`task/action/runner.py` |
| 命令白名单 | `plan/validator.py` |
| 内部流程防护 | `task/command/processor.py`（`system_` 前缀） |
| 条件表达式 | `task/flow/executor.py`（当前用 `eval`，生产要替换） |
| 流程定义 | `flow_config/user_flows.yml`、`flow_config/system_flows.yml` |
