# 难点复盘 STAR：LLM 可控执行 + 任务中断恢复

> 对应 [`13-面试Top50.md`](13-面试Top50.md) Q05。
> 适用问题：“你们项目里最有挑战的问题是什么？你是怎么定位和解决的？”
> 口径：按当前代码的**设计意图**讲；项目是框架 + 示例实现，不虚构线上指标，也不要说成已经线上验证。

---

## 0. 30 秒总起

这个项目最难的不是某个接口，而是**让概率性的 LLM 和确定性的业务流程共存**。我遇到两个关键难点：

1. **LLM 可控执行**：LLM 可能输出非法 JSON、编造不存在的 flow、一次命中多条轨道，甚至直接改状态；
2. **任务中断恢复**：用户中途切意图、系统要收集槽位、服务重启时，怎么不丢原来的 flow / step / slots，还能准确恢复。

下面按 STAR 分别讲。

---

## 1. 难点一：LLM 可控执行

### S 情境

电商客服的回复和业务动作会直接影响订单、退款、物流，不能接受 LLM 随意发挥。早期如果直接让 LLM 决定“说什么 + 做什么”，会出现几类问题：

- 输出不合法 JSON，程序解析失败；
- 编造不存在的 flow，或者一次命中 task / knowledge 多条轨道；
- 输出空命令、越权命令，或者绕过流程直接改状态；
- 任务切换时把当前流程覆盖掉，用户回不到原来的任务。

业务要求是：既要听懂用户的口语化表达，又要保证执行确定、可审计、可恢复。

### T 任务

设计一套机制，让 **LLM 只负责“提案”，系统负责“决策和执行”**：

- LLM 只输出结构化 `TurnPlan`，不直接生成业务动作、不直接改状态、不直接调接口；
- 系统对计划做结构和业务校验；
- 合法计划翻译成白名单命令，由 YAML Flow 确定性执行；
- 不合法就澄清，不硬执行。

### A 行动

**第一层：结构化输出，先把“自由文本”收窄成“计划”。**

- `TurnPlan` 只有三条轨道：`task`（办业务）、`knowledge`（查知识）、`chitchat`（闲聊）。
- Prompt 要求只输出合法 JSON，字段只能是这三类；LLM 给的是 flow 名、命令、槽位、意图 ID，不是任意代码或 URL。
- 这样 LLM 的输出空间从“任意自然语言 + 任意动作”缩小到“有限的结构化计划”。

**第二层：`TurnPlanValidator`，在执行前做硬校验。**

- **轨道数**：必须恰好一条。0 条 → `MISSING_TRACK`；多条 → `MULTIPLE_TRACKS`；系统不替用户猜，直接转澄清。
- **task 轨**：
  - `commands` 不能为空；
  - 命令类型必须在白名单里：`start_flow`、`resume_flow`、`cancel_flow`、`set_slots`；
  - 最多一个 `start_flow`；
  - `start_flow` 的 flow 必须在 `FlowsList` 里存在；
  - `system_` 开头的内部流程不能被直接启动（CommandProcessor 里还有一道防御）。
- **knowledge 轨**：intent ID 必须在知识意图注册表里；需要对象的 intent 还要检查 `focused_object` 是否存在、类型是否匹配。**这是设计口径；当前 demo 这段校验被注释掉了，面试时可以说“设计上会校验，当前示例还没打开”。**
- **设计加固**（面试加分）：
  - `resume_flow` 的目标 flow 也要校验存在；
  - `set_slots` / `cancel_flow` 要求当前有 `active_task`，否则拒绝；
  - 整批命令先全量校验，再执行，避免“第一条成功、第二条失败”的半执行状态。

**第三层：`CommandProcessor`，只做四类显式状态迁移。**

- 只处理 `start_flow`、`resume_flow`、`cancel_flow`、`set_slots` 四类命令，未知命令不执行。
- `start_flow`：同一个 flow 已激活 → 幂等返回；不同 flow → 先把当前任务压入中断栈，再启动/恢复目标 flow。
- `set_slots`：只写 `active_task.slots`，不碰其他状态。
- `cancel_flow`：只清当前任务，不直接操作外部接口。
- 所有状态变更集中在这一层，LLM 没有“直接写 `DialogueState`”的入口。

**第四层：`FlowExecutor` + YAML + `ActionRegister`，确定性执行。**

- YAML 定义 step、link、collect、action；执行器按 `step_id` 一步步推进。
- Action 必须先注册，`ActionRunner` 只能调用注册表里的 Action；LLM 不能生成任意接口调用。
- 遇到 `collect` 缺槽位，就发问并 `action_listen` 暂停，等下一轮用户输入。
- 校验失败或执行前置条件不满足 → `ClarifyResponder` 追问，不把脏状态写进流程。

### R 结果

- LLM 的语义理解能力保留，但业务状态只由白名单命令修改；非法 JSON、未知 flow、多轨道、空命令、越权命令会在执行前被拦下，转澄清。
- 新增查物流、退款、商品推荐等流程，只需要加 YAML + 注册 Action，引擎和校验框架不用大改；当前有 6 条业务 Flow + 6 条系统 Flow。
- **验证方式**：不虚构线上指标，用固定回归 case 覆盖非法 JSON、未知 flow、多轨道、空 commands、越权命令、collect 校验失败；断言 Validator 拒绝或转澄清，且 `DialogueState` 没被改脏。上线后再看拦截率、澄清率、转人工率。
- **反思**：当前 demo 还有边界没闭环（知识意图校验被注释、`resume_flow` 目标未校验、命令批次不是事务）；生产要补“先全量校验后执行 + 失败回滚/幂等”。

---

## 2. 难点二：任务中断恢复

### S 情境

真实客服对话里，用户经常中途切意图：

- “查一下订单” → “先帮我退款” → “继续查刚才的订单”；
- 用户点订单/商品卡片，想用卡片补当前流程的槽位；
- 系统需要收集订单号，问完后要暂停，等下一轮输入；
- 用户说“算了，不查了”，要取消当前任务；
- 服务重启或会话超时，不能把正在进行的流程弄丢。

如果只维护一个 `active_task`，新意图会覆盖旧任务，原来的 `step_id` 和 `slots` 就丢了；用户说“继续刚才的”时无法恢复。系统流程（开始播报、中断播报、恢复播报、取消播报、收集信息）和业务流程如果混在一起，也会互相覆盖。

### T 任务

设计一个可持久化的任务状态机，支持：

- 当前业务流程 `active_task`；
- 多个被中断业务流程的 LIFO 栈；
- 当前系统流程 `active_system_task`，并且系统流程优先于业务流程；
- 精确恢复到 `step_id + slots`；
- 所有切换由白名单命令驱动，LLM 不直接改状态；
- 每轮落库，服务重启后能从断点继续。

### A 行动

**1）状态建模：把“正在做什么”拆成三层。**

- `TaskContext(flow_id, step_id, slots)`：当前业务流程，`step_id` 是恢复的关键。
- `interrupted_active_tasks: list[TaskContext]`：中断栈，LIFO；后中断的先恢复。
- `SystemContext` 子类：`StartedSystemContext`、`InterruptedSystemContext`、`ResumedSystemContext`、`CanceledSystemContext`、`CollectedSystemContext`，承载播报文案、被中断/被恢复的 flow 名、要收集的槽位等。
- `DialogueState.current_activating_task()` 返回 `active_system_task or active_task`：**系统流程优先**，系统播报/收集信息先执行，业务流程让位。

**2）命令与切换规则：把“切任务”变成显式状态迁移。**

- `start_flow`：
  - 当前没有任务：目标在中断栈 → 弹出并恢复，挂 `system_task_resumed` 播报；不在栈里 → 新建任务，挂 `system_task_started` 播报。
  - 当前有任务且不是目标：先把当前任务 `append` 到中断栈；目标在栈里 → 恢复；不在 → 新建；同时挂 `system_task_interrupted` 播报“先把 A 放一放，先处理 B”。
  - 当前任务就是目标：幂等，不重复开。
- `resume_flow`：
  - 指定 flow 或默认取栈顶（LIFO）；
  - 当前有别的任务 → 先压栈，再弹目标；
  - 当前没有任务 → 直接弹栈，挂 `system_task_resumed` 播报。
- `cancel_flow`：挂 `system_task_canceled` 播报，清当前业务/系统任务；中断栈保留，后续还能恢复。
- `set_slots`：只写 `active_task.slots`；重复填同一槽位要幂等。

**3）执行器双循环：系统流程和业务流程交替推进。**

- 外层循环：一直推进，直到遇到 `action_listen` 就暂停，等下一轮用户输入。
- 内层循环：每一步先取 `current_activating_task()`，系统流程优先；按 YAML 的 start / action / collect / end 和 link 选下一步。
- `collect` 没有槽位 → 启动 `system_collect_information`，发问后 `action_listen`；下一轮 `set_slots` 填槽，再继续业务流程。
- `end` 先结束系统流程，再结束业务流程；系统播报结束后，同一轮继续推进业务流。
- 这样“中断播报 → 新流程”“恢复播报 → 旧流程”“收集信息 → 用户填槽”都能在同一个执行器里完成。

**4）持久化与恢复：状态不放在内存里。**

- 每个用户一份 `DialogueState`，每轮 `load → 处理 → commit turn → upsert`。
- `active_task.step_id`、`slots`、`interrupted_active_tasks`、`active_system_task` 全部序列化进 `state_json`。
- 服务重启后按 `sender_id` 重新加载，从 `step_id` 和 `slots` 继续；session 60 分钟超时只重置运行态，不删除历史 session。
- 边界处理：目标 flow 不存在 → 澄清；空栈 resume → 不动；重复 start → 幂等；禁止直接 start `system_` 流程；中断栈设最大深度，防止无限增长。

### R 结果

- 支持 A → B → A、A → B → C → 逐层恢复、取消、系统播报抢占；用户中途切意图不丢旧任务，恢复时回到原 `step_id` 和 `slots`。
- 用户能感知到的效果：

```text
用户：查订单
系统：请告诉我你的订单号。
用户：先退款
系统：好的，先把订单查询放一放，先处理退款。
用户：继续查订单
系统：好的，我们继续刚才的订单状态查询。
```

- 新增流程只加 YAML + 注册 Action，不需要改状态机主干；当前 6 条业务 Flow + 6 条系统 Flow。
- **验证方式**：脚本化多轮 case（A→B→A、嵌套中断、取消后恢复、重复槽位、重启恢复），断言 `active_task / step_id / slots / interrupted_active_tasks / active_system_task` 和机器人播报。
- **反思**：当前 demo 在 `resume` 目标校验、空栈、无活跃任务时 cancel 等边界还不完整；生产要补命令事务、幂等、最大栈深、flow 版本迁移和审计。

---

## 3. 两分钟组合口述版

> 这个项目最难的不是某个 API，而是**让概率性的 LLM 和确定性的业务流程共存**。我遇到两个关键难点：一个是 LLM 可控执行，一个是任务中断恢复。
>
> 第一个难点，我的原则是“LLM 只提案，系统做决策和执行”。LLM 只输出结构化 `TurnPlan`，`TurnPlanValidator` 校验轨道是否恰好一条、命令是否在白名单、`start_flow` 的流程是否存在；校验通过后，`CommandProcessor` 只执行四类命令，`FlowExecutor` 按 YAML 的 step/link 推进，Action 必须在注册表里。非法计划不硬执行，转 `ClarifyResponder` 追问，LLM 没有直接改状态的入口。这样新增流程只加 YAML 和 Action，主流程不用大改。
>
> 第二个难点，我用 `active_task + interrupted_active_tasks + active_system_task + step_id` 建模。当前业务流程中断时压入 LIFO 栈；系统流程优先于业务流程，负责开始、中断、恢复、取消和收集信息的播报；`start_flow / resume_flow / cancel_flow / set_slots` 驱动压栈和恢复。执行器遇到 `action_listen` 暂停，等下一轮输入；每轮把 `step_id`、`slots` 和中断栈落库，服务重启后从断点继续。用户“查订单 → 先退款 → 继续查订单”时，原来的任务不会丢。
>
> 结果是系统既有 LLM 的语义理解，又有确定性执行和可恢复的任务状态。当前是框架 + 示例实现，我不虚构线上指标；验证主要靠固定多轮 case 和状态断言。

---

## 4. 追问链

| 追问 | 回答要点 |
| --- | --- |
| Validator 误判怎么办？ | 宁可澄清，不硬执行；记录 turn_plan / reason / trace；bad case 回流做回归；规则可配置，高风险动作从严。 |
| LLM 输出非法 JSON 怎么办？ | JSON parser + schema 校验 + 有限重试；仍失败就澄清或走兜底，不进入执行层。 |
| 命令执行到一半失败？ | 先全量校验再执行；命令批次包在事务/状态快照里，失败回滚；副作用接口幂等。 |
| 中断栈会不会无限增长？ | 设最大深度、同 flow 去重、取消/完成时清理、会话超时清理；产品上限制可恢复的任务数。 |
| 恢复时 YAML 流程改版了？ | flow 加版本号；按 `flow_version + step_id` 做迁移；找不到 step 就澄清或降级到流程起点。 |
| 为什么系统流程优先？ | 播报/收集信息是当前轮必须完成的交互；`current_activating_task()` 返回 `active_system_task or active_task`，系统流程先跑完，业务流再继续。 |
| 取消后还能恢复吗？ | 当前 `cancel_flow` 清当前任务，中断栈保留；是否清栈由产品决定，默认保留最近 N 个。 |
| 多轮并发怎么办？ | 同一 `sender_id` 用 Redis 锁串行，MySQL 加 `version` 乐观锁，`message_id` 幂等；详见 `12-多轮与数据库.md` 第 9 节。 |
| 怎么证明有效？ | 固定多轮 case 回归 + 状态断言；上线看拦截率、澄清率、任务完成率、转人工率。 |
| 为什么不用 LangGraph？ | 当前是领域 SOP，YAML DSL 更确定、可读、可配置；多 Agent/复杂循环再考虑 LangGraph，详见 `06-为什么不用LangGraph.md`。 |

---

## 5. 代码落点

| 模块 | 文件 | 作用 |
| --- | --- | --- |
| 计划模型 | `plan/turn_plan.py` | `TurnPlan`、三轨道、`ClarifyReason` |
| 校验 | `plan/validator.py` | 轨道数、命令白名单、flow 存在性 |
| 命令 | `task/command/commands.py` | 四类命令定义 |
| 命令处理 | `task/command/processor.py` | 状态迁移、中断栈、系统流程挂载 |
| 执行 | `task/flow/executor.py` | 双循环、`action_listen`、collect |
| 流程定义 | `task/flow/steps.py`、`links.py`、`flow_config/*.yml` | step/link/collect/action |
| Action | `task/action/register.py`、`runner.py` | 注册表与执行 |
| 状态 | `domain/state.py`、`domain/contexts.py` | 聚合根、TaskContext、SystemContext |
| 引擎 | `engine/dialogue_engine.py` | session/turn、轨道分流 |
| 澄清 | `clarify/responder.py` | 校验失败转追问 |

---

## 6. 现状边界（面试别说错）

当前仓库是框架 + 示例实现，下面这些是“设计上会做/生产要补”，不要说成已经验证：

| 位置 | 现状 | 面试口径 |
| --- | --- | --- |
| `validator.py` 知识轨道 | 意图校验代码被注释，当前直接返回 valid | “设计上会校验 intent 和 focused_object，当前 demo 这段还没打开” |
| `validator.py` task 轨道 | 只校验 `start_flow` 的 flow，`resume_flow` 目标未校验 | “生产会补 resume 目标存在性校验” |
| `processor.py` 命令批次 | 逐条执行，没有事务/回滚 | “生产会先全量校验，再执行，失败回滚” |
| `processor.py` cancel/resume | 无活跃任务、空栈等边界不完整 | “demo 边界还没闭环，生产会补防御” |
| 状态持久化 | `Turn` 序列化有字段名问题，跨轮落库会失败 | “设计口径是整份 JSON upsert，当前 demo 还在修序列化” |

**一句话原则**：面试讲**设计取舍**，不讲“已经线上大流量验证”；被追问实现细节时，主动说“当前 demo 到这里，生产我会这样补”，比硬装更可信。

---

## 7. Q05 三个追问的答法

> 适用追问：有没有具体 bad case？你怎么证明改好了？如果 Validator 也误判呢？
> 口径：当前 demo 没有线上事故；用“代码里可复现的 bad case”讲，不编线上数据，也不要说成已经上线修复。

### 7.1 有没有具体 bad case？

**先给边界**：当前项目是框架 + 示例，没有线上事故。我讲一个代码里能复现的 bad case，按“现象 → 日志 → 根因 → 改动 → 验证”说。

**Bad case：没有活跃任务时，LLM 输出 `cancel_flow`**

- **场景**：用户说“算了，不查了”，但当前没有进行中的业务流程。
- **LLM 输出**：`{"task":{"commands":[{"command":"cancel_flow"}]}}`
- **现象**：Validator 返回 valid；`CommandProcessor._process_cancel_flow` 取 `state.active_task.flow_id`，`active_task` 是 None，抛 `AttributeError`，接口 500。
- **日志/trace**：`turn_plan`、`validation=valid`、异常栈在 `task/command/processor.py` 的 `_process_cancel_flow`；用 `trace_id` 串起一轮。
- **根因**：Validator 只校验“计划形状”（轨道、命令白名单、flow 存在），没有拿 `state` 校验“当前状态是否允许”；CommandProcessor 又假设 `active_task` 一定存在。
- **改动**：
  1. `_validate_task_track` 增加 `state` 入参，校验 `cancel_flow / set_slots / resume_flow` 的前置条件；
  2. CommandProcessor 防御：无 `active_task` 不抛异常，转 `ClarifyReason.NO_ACTIVE_TASK`；
  3. 增加澄清话术：“当前没有进行中的业务，你想查订单、物流，还是申请退款？”；
  4. API 增加领域异常边界：未预期异常记录 trace 并返回安全兜底，不裸奔 500；
  5. 加回归 case：`cancel_no_active_task`。
- **验证**：修复后同一 case 返回 200 + 澄清，`active_task / interrupted_active_tasks / active_system_task / focused_object` 不变，无 5xx。

**另外两个同类 bad case（可随口补）**：

| bad case | 现象 | 根因 | 修法 |
| --- | --- | --- | --- |
| 未知知识意图 | `KnowledgeHandler` 用 `self.knowledge_intents[intent_id]` 直接取，`KeyError` → 500 | 知识轨道校验被注释 | 启用 intent 存在性校验；Handler 用 `.get` + 兜底澄清 |
| 未知命令 | `Command.from_dict` 用 `COMMAND_TO_CLASS[command_type]`，`KeyError` → 500 | 解析层没有非法命令分支 | 解析失败返回无效计划/澄清，不进入 Validator |
| 直接 start `system_` 流程 | CommandProcessor 抛 `ValueError` → 500 | Validator 没拦内部流程 | Validator 增加 `system_` 前缀拦截；Processor 防御性返回澄清 |

**一句话**：这些不是“模型笨”，而是**校验只看计划、不看状态**；修法是把前置条件前移，并让执行层不假设上游永远正确。

### 7.2 你怎么证明改好了？

**先定义“好”**：

| 维度 | 指标 | 判定 |
| --- | --- | --- |
| 安全 | 非法计划不进执行层；无 5xx；状态不变量成立 | 回归 case 全过 |
| 体验 | 合法请求不被误拒；澄清后能继续 | 澄清成功率、任务完成率 |
| 可维护 | 每个 bad case 有最小复现；规则改动有回归 | case 数、回归通过率 |

**1）表驱动回归集**（当前仓库没有测试，这是我会补的第一件事）：

| 类型 | case | 期望 |
| --- | --- | --- |
| 合法 | `start_flow(order_status)`、`set_slots`（有 active）、`resume`（栈中）、`cancel`（有 active） | 200，状态按预期迁移 |
| 非法 | 无轨道、多轨道、空 commands、未知命令、未知 start flow、多个 start、`set_slots` 无 active、`cancel` 无 active、fake resume、未知 intent、非法 JSON、start `system_` | 澄清/拒绝，状态不变，无 5xx |

**2）状态断言**：每个 case 比较修复前后的 `active_task / step_id / slots / interrupted_active_tasks / active_system_task / focused_object`；非法 case 必须完全不变，合法 case 必须产生预期 diff。

**3）状态不变量**：

- `active_task.flow_id` 在 `FlowsList` 里，`step_id` 在该 flow 的 steps 里；
- `slots` 的 key 在 flow 的 slot 定义里；
- 中断栈里只有合法 `TaskContext`，没有重复/空对象；
- `active_system_task.system_flow_id` 在系统流程里；
- 不出现“同一个 flow 同时在 active 和中断栈”。

**4）回放/影子**：把 `turn_plan + validation result + state diff + trace_id` 落日志；规则改动后回放历史样本，对比决策；新规则先 shadow，再 canary。

**5）线上指标（如果上线）**：非法计划拦截率、澄清率、澄清后继续率、任务完成率、5xx、转人工率；抽样审计 false accept / false reject。不虚构具体数字，只定义口径。

**6）bad case 闭环**：每个线上/回归失败 → 最小复现 → 加 case → 修复 → 全量回归；规则改动走版本化。

**一句话**：不是“感觉好了”，而是“同一 case 可复现、状态断言可验证、规则改动可回放”。

### 7.3 如果 Validator 也误判呢？

**先承认**：Validator 一定会误判，因为规则是人写的、LLM 输出是开放的。关键是让误判代价可控。

**两类误判**：

| 类型 | 后果 | 策略 |
| --- | --- | --- |
| 误杀（false positive） | 合法请求被拒，用户多被问一句 | 澄清给具体选项；允许重述；低风险查询降级；记录样本调规则；shadow/canary |
| 漏放（false negative） | 非法计划进入执行层，可能脏状态/500 | 执行层再校验；dry-run + 事务/回滚；异常边界；幂等；报警 |

**防御纵深（Validator 不是唯一防线）**：

1. **Validator**：校验计划结构 + 状态前置条件（state-aware）。
2. **CommandProcessor**：执行前再检查一次 `active_task`、flow、step、命令；不满足就转澄清，不抛裸异常。
3. **FlowExecutor**：flow/step/link 必须存在；collect 的 slot 必须合法；`action_listen` 边界。
4. **ActionRunner/ActionRegister**：只允许注册过的 Action；参数 schema 校验；外部接口幂等。
5. **状态提交**：先把命令应用到状态副本，检查不变量，再原子提交；失败回滚/不落库。
6. **异常边界**：领域异常 → 澄清/兜底；未预期异常 → 记录 trace + 安全回复，不返回 500 堆栈。
7. **可观测**：记录 `turn_plan`、validation reason、state diff、trace_id；对“未知 reason / 不变量违反 / 5xx”告警。
8. **反馈闭环**：bad case 进回归；规则版本化；新规则 shadow → canary。

**具体例子**：

- Validator 漏放 `cancel_flow` 无 active → CommandProcessor 发现 `active_task is None`，转 `NO_ACTIVE_TASK` 澄清，状态不变；日志标记 `validator_false_negative`；补回归；如果重复出现，收紧 Validator 规则。
- Validator 误杀合法的 `resume_flow`（目标解析失败）→ 澄清“你想继续哪个任务？”并给候选；用户选择后继续；日志标记 `validator_false_positive`；调整 resume 规则。

**原则**：

- **写操作 fail-closed**：退款、取消、下单等高风险动作，不确定就拒绝/澄清；
- **查询类可降级**：知识查询可以走 FAQ/兜底/转人工，但不能写脏状态；
- **不假设上一层永远正确**：Validator 负责“计划是否合法”，执行层负责“当前状态是否允许”。

**指标**：false positive / false negative 率（抽样审计 + 回归）、澄清成功率、任务完成率、5xx、不变量违反次数。

**一句话**：Validator 误判不可怕，可怕的是“只有一层校验”；把误杀变成多问一句，把漏放交给下一层和事务兜住。
