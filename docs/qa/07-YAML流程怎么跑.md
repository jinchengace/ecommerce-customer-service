# YAML 流程是怎么跑起来的

> 关联文档：[03-任务执行链路.md](03-任务执行链路.md)、[04-FlowExecutor双轮.md](04-FlowExecutor双轮.md)  
> 本文回答：原答案为什么听起来怪、YAML Flow 的完整运行链路、面试时怎么说更稳。

---

## 1. 原答案哪里怪

原答案：

> YAML 里定义了 flow 和 steps，每个 step 有 type、id、next。LLM 通过 start_flow 命令激活某个业务流程，CommandProcessor 把 active_task 设置为该 flow 的 start step。之后 FlowExecutor 不断读取当前 step：start 直接推进，collect 检查槽位，action 构造 ActionCall，end 结束任务。遇到 action_listen 时停止，等待下一轮用户输入。

问题不在大方向，而在**过度简化后丢了项目最有特点的机制**：

| 原答案 | 更准确的说法 |
| --- | --- |
| “FlowExecutor 不断读取当前 step” | 实际是**两个 while**：内层推进 step 到 action，外层执行 action 并收集结果 |
| “CommandProcessor 把 active_task 设置为 start step” | 同时还会创建 `active_system_task`（开场白系统流程）；已有任务时还有中断/恢复/幂等逻辑 |
| “collect 检查槽位” | 缺槽位时会启动 `system_collect_information` 系统流程，反问并 `action_listen` 暂停 |
| “end 结束任务” | `_run_end_step` 是上下文敏感的：先结束系统流程，没有系统流程才结束业务流程 |
| “遇到 action_listen 时停止” | 没说清它是一个 sentinel，不会走 ActionRegistry；也没说清 step 已被推进到 `end`，下一轮如何恢复 |
| “LLM 通过 start_flow 命令激活流程” | LLM 只输出 `TurnPlan` JSON，经过 `TurnPlan.from_dict` 和 Validator 后才变成 `StartedFlowCommand` |
| 没有提 YAML 加载 | 启动时 `FlowLoader` 把 YAML 解析成 `Flow / FlowStep / FlowSlot / FlowsList` |
| 没有提 Action 注册/执行 | `ActionCall` 由 `ActionRunner` 查 `ActionRegister` 找到 Action 并执行 |
| 没有提状态持久化 | `active_task.step_id`、`slots`、`active_system_task` 会落库，下一轮从上次 step 继续 |

一句话：

> 原答案描述的是一个**单循环的通用状态机**，但这个项目真正的设计是**双循环 + 系统流程抢占 + 状态持久化续跑**。所以听起来“像那么回事”，但不够像这个项目。

---

## 2. 完整运行链路

### 2.1 启动时：YAML → 对象

```text
flow_config/user_flows.yml
flow_config/system_flows.yml
        │
        ▼
FlowLoader.load_yaml()
  ├── load_slots()       → FlowSlot
  ├── load_flows()       → Flow
  └── FlowStep.from_dict()
        ├── type=start   → StartFlowStep
        ├── type=collect → CollectFlowStep
        ├── type=action  → ActionFlowStep
        └── type=end     → EndFlowStep
        │
        ▼
FlowsList(flows=[...], slots={...})
```

同时启动时还会装配：

```text
ActionRunner(ActionRegister)
  ├── ActionResponse
  ├── ActionListener
  └── 自定义 Action（如 LookupOrderStatusAction）

KnowledgeProviderRegistry
  ├── ProductAPIProvider
  ├── OrderAPIProvider
  ├── FAQProvider
  └── RAGProvider
```

YAML 只描述“流程长什么样”；Action 和 Provider 是另外注册的能力。

### 2.2 一轮对话：从命令到推进

```text
用户文本
  → TurnPlanner.predict
  → TurnPlan
  → TurnPlanValidator.validate
  → TaskHandler.hand
      ├── CommandProcessor.run
      │     start_flow / set_slots / cancel_flow / resume_flow
      └── FlowExecutor.execute_flow
            ├── 内层 while：推进 step 到 action
            ├── 外层 while：执行 action
            └── 遇到 action_listen → break
```

**LLM 不直接执行 YAML。**  
LLM 只输出 flow id 和 command；真正执行的是确定性状态机。

### 2.3 CommandProcessor：把流程放到起点

`start_flow` 的关键动作（`atguigu/task/command/processor.py:80-174`）：

```text
1. 当前没有 active_task
   → 创建 TaskContext(flow_id, step_id=start, slots={})
   → 创建 StartedSystemContext("system_task_started")
2. 当前已有 active_task
   → 同一个 flow：直接返回（幂等）
   → 不同 flow：中断当前流程，尝试恢复目标流程
   → 启动 system_task_interrupted 播报
```

所以不是“把 active_task 指向 start step”这么简单；它还负责**系统流程播报、中断、恢复**。

`set_slots` 只是：

```python
state.set_slots(command.slots)
# active_task.slots.update(slots)
```

### 2.4 FlowExecutor：两个 while

#### 内层 while：推进 step

```python
while True:
    current_activating_task = state.current_activating_task()
    if current_activating_task is None:
        return ActionCall("action_listen")

    flow = flow_list.get_flow_by_id(current_activating_task.flow_id)
    step = flow.get_step_by_id(current_activating_task.step_id)
    action_call = self._run_step(state, step, flow_list)

    if action_call is not None:
        return action_call
```

`_run_step` 按 step 类型分派：

| step 类型 | 方法 | 行为 |
| --- | --- | --- |
| `start` | `_run_start_step` | 根据 `next` 找到下一个 step，更新 step_id，继续 |
| `collect` | `_run_collect_step` | 槽位有值 → 推进；无值 → 启动 `system_collect_information`，继续 |
| `action` | `_run_action_step` | 先推进 step，再构造 `ActionCall`，返回给外层 |
| `end` | `_run_end_step` | 有系统流程先结束系统流程；否则结束业务流程 |

#### 外层 while：执行 action

```python
while True:
    action_call = self._advance_flow_util_action(state, flow_list)

    if action_call.action_name == "action_listen":
        break

    action_result = await action_runner.run(action_call, state)
    final_messages.extend(action_result.messages)
    state.set_slots(action_result.slot_updates)
```

`action` 不直接执行业务代码，而是由外层交给：

```text
ActionRunner → ActionRegister.get(action_name) → action.run(state, kwargs)
```

返回：

```python
ActionResult(
    messages=[BotMessage(...)],
    slot_updates={...},
)
```

外层把消息追加、把槽位写回。

### 2.5 两个上下文：系统流程优先

`DialogueState.current_activating_task()`（`atguigu/domain/state.py:211-217`）：

```python
return self.active_system_task or self.active_task
```

| 字段 | 承载什么 | 例子 |
| --- | --- | --- |
| `active_system_task` | 系统流程 | 开场白、收集信息、中断、恢复、取消 |
| `active_task` | 业务流程 | order_status_query、logistics_tracking、refund_request |

系统流程优先，所以：

```text
先播报开场白 → 清空系统流程 → 推进业务流程
collect 缺槽 → 创建收集系统流程 → 反问 → action_listen
下一轮 → 先清理系统流程 → 再继续业务流程
```

这就是“系统流程抢占/嵌套业务流程”的实现方式。

### 2.6 action_listen 与多轮续跑

`action_listen` 是一个 sentinel：

- 它不会去 `ActionRegistry` 找 Action；
- 外层看到它直接 `break`；
- 它通常出现在 `system_collect_information` 的 `listen` 步骤；
- 在返回 `action_listen` 之前，`_run_action_step` 已经把 step 推进到 `end`；
- 本轮结束后，`DialogueState` 落库；
- 下一轮从 `active_task.step_id` 和 `active_system_task` 继续。

所以多轮能跑起来的关键不是“等用户输入”这句话，而是：

```text
active_task.step_id + slots + active_system_task
都被持久化到 DialogueState
```

---

## 3. 用 order_status_query 走一遍

```text
用户：查订单状态
  → LLM: start_flow order_status_query
  → CommandProcessor:
       active_task = order_status_query / start
       active_system_task = system_task_started / start
  → FlowExecutor:
       system_task_started: start → acknowledge → end（播报开场白）
       order_status_query: start → ask_order_number
       collect 缺 order_number
         → system_collect_information: start → ask → listen
         → action_listen → break

用户：A20260410001
  → LLM: set_slots order_number
  → CommandProcessor: active_task.slots.order_number = A20260410001
  → FlowExecutor:
       系统收集流程 end → 清空 active_system_task
       collect 发现槽位已有值 → lookup_order_status
       action_lookup_order_status → 查订单 → 写 order_status/order_summary
       show_order_status → action_response → 最终回复
       end → 清空 active_task
```

---

## 4. 推荐面试回答

### 4.1 完整版

> YAML 流程分启动和运行两段。启动时 `FlowLoader` 把 YAML 解析成 `Flow / FlowStep / FlowSlot`，放进 `FlowsList`；Action 也在启动时注册到 `ActionRegister`。
>
> 一轮对话里，LLM 先输出 `TurnPlan`，Validator 校验后交给 `TaskHandler`。`CommandProcessor` 处理命令：`start_flow` 创建 `TaskContext`（业务 flow + start step），同时创建 `StartedSystemContext` 播报开场白；`set_slots` 写槽位；`cancel_flow / resume_flow` 处理中断栈。
>
> 然后 `FlowExecutor` 用两个循环推进：内层循环读 `current_activating_task`，系统流程优先，按 step 类型处理——`start` 推进、`collect` 缺槽就启动 `system_collect_information`、`action` 先推进再返回 `ActionCall`、`end` 清流程；外层循环拿到 `ActionCall` 后通过 `ActionRunner` 查 `ActionRegister` 执行，收集 `messages` 和 `slot_updates`。遇到 `action_listen` 就 `break`，把控制权交还用户。
>
> 关键是状态会持久化：`active_task.step_id`、`slots`、`active_system_task` 都存进 `DialogueState`，下一轮从上次的 step 继续。这就是 YAML 流程能多轮跑起来的原因。

### 4.2 30 秒版

> YAML 先被 `FlowLoader` 解析成 Flow/Step 对象；`start_flow` 命令创建 `active_task` 和系统开场白；`FlowExecutor` 内层推 step、外层执行 action；`collect` 缺槽会启动系统收集流程，最后 `action_listen` 暂停；状态落库，下一轮接着跑。

### 4.3 一句话

> **YAML 负责“流程长什么样”，CommandProcessor 负责“把流程放到起点”，FlowExecutor 负责“两个循环把 step 推到 action 并执行”，DialogueState 负责“让下一轮接着跑”。**

---

## 5. 当前代码注意

上面的链路是设计口径。按当前仓库代码，YAML 流程还不能真正跑通，主要卡点：

| 位置 | 问题 |
| --- | --- |
| `atguigu/task/loader.py:30-40` | `FlowLoader` 没有 `load_slots`；`user_flows.yml` 开头还有三引号说明 |
| `atguigu/engine/builder.py:25-32` | 流程目录/后缀不匹配，`flow_list` 可能为空 |
| `atguigu/task/flow/flows.py:63-67` | `flow.id` 应为 `flow_id` |
| `atguigu/task/flow/steps.py:61-63` | 字符串 `next` 被构造成基类 `FlowStepLink`，而 `_select_step_id` 只识别子类 |
| `atguigu/task/flow/executor.py:73-79` | 混用 `flow_id` / `system_flow_id` / `step_id` |
| `atguigu/task/action/builder.py:30-69` | `register_custom_actions` 内部函数未调用 |
| `atguigu/task/action/customer/lookup_order_status.py:14` | `from test import fetch_order`，`test.py` 为空 |

> 完整问题清单见 [01-订单查询双轨道.md](01-订单查询双轨道.md) 第 9 章。
