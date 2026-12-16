# FlowExecutor 双轮流程：查订单状态 + 补订单号

> 关联文档：[01-订单查询双轨道.md](01-订单查询双轨道.md)、[03-任务执行链路.md](03-任务执行链路.md)  
> 本文覆盖：两轮对话中 `process command` 的走向、FlowExecutor 两个 while 的逐次展开、层间跳转与状态迁移。

---

## 0. 两个 while 的职责

代码位置：`atguigu/task/flow/executor.py`

### 0.1 外层 while

```python
async def execute_flow(self, state, flow_list, action_runner):
    final_messages = []
    while True:
        action_call = self._advance_flow_util_action(state, flow_list)

        if action_call.action_name == "action_listen":
            break

        action_result = await action_runner.run(action_call, state)
        final_messages.extend(action_result.messages)
        state.set_slots(action_result.slot_updates)

    return final_messages
```

职责：

```text
拿一个 ActionCall
  ├── 是 action_listen → 停止，流程暂停，把控制权交还用户
  └── 不是 → 执行 Action
        ├── 收集 Action 产生的 BotMessage
        ├── 把 Action 查到的 slot_updates 写回 state
        └── 继续拿下一个 ActionCall
```

### 0.2 内层 while

```python
def _advance_flow_util_action(self, state, flow_list):
    while True:
        current_activating_task = state.current_activating_task()

        if current_activating_task is None:
            return ActionCall(action_name="action_listen")

        flow_id = current_activating_task.flow_id
        flow = flow_list.get_flow_by_id(flow_id)
        step = flow.get_step_by_id(current_activating_task.system_flow_id)

        action_call = self._run_step(state, step, flow_list)

        if action_call is not None:
            return action_call
```

职责：

```text
循环推进 step，不执行 Action
  ├── start step      → 改 step_id，继续
  ├── collect step    → 缺槽位就启动系统收集流程，继续；有槽位就推进，继续
  ├── action step     → 先推进 step_id，再返回 ActionCall
  ├── end step        → 清空当前流程，继续
  └── 没有任何流程     → 返回 action_listen
```

### 0.3 系统流程优先

`atguigu/domain/state.py:211-217`：

```python
def current_activating_task(self):
    return self.active_system_task or self.active_task
```

内层循环不是递归，而是每次重新读取这两个字段：

```text
active_system_task 存在 → 先推进系统流程
active_system_task 清空 → 自动回到 active_task 推进业务流程
```

这就是「系统流程打断/嵌套业务流程」的实现方式。

---

## 1. 两轮对话的基线

用户第 1 轮：

> 查订单状态

用户第 2 轮：

> A20260410001

第 1 轮 LLM 输出：

```json
{
  "task": {
    "commands": [
      { "command": "start_flow", "flow": "order_status_query" }
    ]
  },
  "knowledge": null,
  "chitchat": null
}
```

第 2 轮 LLM 输出：

```json
{
  "task": {
    "commands": [
      { "command": "set_slots", "slots": { "order_number": "A20260410001" } }
    ]
  },
  "knowledge": null,
  "chitchat": null
}
```

涉及的三个流程：

```text
system_task_started:
  start → acknowledge(action_response) → end

system_collect_information:
  start → ask(action_response) → listen(action_listen) → end

order_status_query:
  start
    → ask_order_number(collect)
    → lookup_order_status(action_lookup_order_status)
    → show_order_status(action_response)
    → end
```

---

## 2. 第 1 轮：用户只说「查订单状态」

### 2.1 层间跳转

```text
DialogueEngine._hand_text_msg              atguigu/engine/dialogue_engine.py:116
  │
  ├── TurnPlanner.predict                  atguigu/plan/turn_planner.py:22
  ├── TurnPlanValidator.validate           atguigu/plan/validator.py:9
  │
  └── TaskHandler.hand                     atguigu/task/handler.py:35
        │
        ├── CommandProcessor.run           atguigu/task/command/processor.py:32
        │     └── _apply                   atguigu/task/command/processor.py:40
        │           └── _process_start_flow atguigu/task/command/processor.py:80
        │
        └── FlowExecutor.execute_flow      atguigu/task/flow/executor.py:23
              │
              └── while True               ← 外层循环
                    └── _advance_flow_util_action  atguigu/task/flow/executor.py:55
                          └── while True       ← 内层循环
                                ├── current_activating_task()
                                ├── flow_list.get_flow_by_id()
                                ├── flow.get_step_by_id()
                                └── _run_step()      atguigu/task/flow/executor.py:87
                                      ├── _run_start_step
                                      ├── _run_action_step
                                      ├── _run_collect_step
                                      └── _run_end_step
```

### 2.2 process command：start_flow

`TaskHandler.hand`（`task/handler.py:40`）先调用：

```python
self.command_processor.run(state, self.flow_list, commands)
```

`CommandProcessor.run`：

```python
for command in commands:
    self._apply(command, state, flow_list)
```

命令是：

```python
StartedFlowCommand(command="start_flow", flow="order_status_query")
```

`_apply` 分派到 `_process_start_flow`。

关键动作：

```text
1. end_activating_system_task()
2. 拒绝 system_ 开头的流程
3. flow_list.get_flow_by_id("order_status_query")
4. 找到流程的 start step
5. 当前没有 active_task
   → 创建 TaskContext(flow_id="order_status_query", step_id="start", slots={})
6. 激活 StartedSystemContext(
       system_flow_id="system_task_started",
       system_step_id="start",
       started_flow_id="order_status_query",
       started_flow_name="订单状态查询"
   )
```

此时状态：

| 字段 | 值 |
| --- | --- |
| `active_task` | `TaskContext(flow_id="order_status_query", step_id="start", slots={})` |
| `active_system_task` | `StartedSystemContext(system_flow_id="system_task_started", system_step_id="start", ...)` |
| `pending_turn` | 已包含用户消息 |

`CommandProcessor` 结束，没有推进任何 step。

### 2.3 外层第 1 次

内层：

| 内层次数 | 当前上下文 | 当前 step | `_run_step` 命中 | 做了什么 | 返回 |
| --- | --- | --- | --- | --- | --- |
| 1 | `active_system_task`：system_task_started | `start` | `StartFlowStep` → `_run_start_step` | `_advance_flow_step` 把 step 改成 `acknowledge` | `None`，内层继续 |
| 2 | `active_system_task`：system_task_started | `acknowledge` | `ActionFlowStep` → `_run_action_step` | 先把 step 改成 `end`，再构造 `ActionCall` | `ActionCall(action_response, {...})`，内层返回 |

`ActionCall`：

```python
ActionCall(
    action_name="action_response",
    action_kwargs={
        "mode": "static",
        "text": "好的，我们先处理{{ context.started_flow_name }}。"
    }
)
```

外层执行：

```text
ActionRunner.run
  → ActionRegister.get("action_response")
  → ActionResponse.run
  → mode == static
  → Template 渲染 context.started_flow_name = "订单状态查询"
  → BotMessage("好的，我们先处理订单状态查询。")
  → ActionResult(messages=[BotMessage], slot_updates={})
```

外层：

```python
final_messages.extend(action_result.messages)
state.set_slots({})
```

### 2.4 外层第 2 次

内层：

| 内层次数 | 当前上下文 | 当前 step | `_run_step` 命中 | 做了什么 | 返回 |
| --- | --- | --- | --- | --- | --- |
| 1 | `active_system_task`：system_task_started | `end` | `EndFlowStep` → `_run_end_step` | 因为 `active_system_task` 存在，调用 `end_activating_system_task()`，系统流程清空 | `None`，内层继续 |
| 2 | `active_task`：order_status_query | `start` | `StartFlowStep` → `_run_start_step` | `_advance_flow_step` 把 step 改成 `ask_order_number` | `None`，内层继续 |
| 3 | `active_task`：order_status_query | `ask_order_number` | `CollectFlowStep` → `_run_collect_step` | 槽位 `order_number` 为空，创建系统收集流程 | `None`，内层继续 |
| 4 | `active_system_task`：system_collect_information | `start` | `StartFlowStep` → `_run_start_step` | `_advance_flow_step` 把 step 改成 `ask` | `None`，内层继续 |
| 5 | `active_system_task`：system_collect_information | `ask` | `ActionFlowStep` → `_run_action_step` | 先把 step 改成 `listen`，再构造 `ActionCall` | `ActionCall(action_response, {"text": "请告诉我你的订单号。"})`，内层返回 |

第 3 步 `_run_collect_step`（`executor.py:217-258`）：

```python
if state.active_task.slots.get(step.slot_name):
    # 有值 → 推进
    ...
    self._advance_flow_step(state, step)
    return None
else:
    # 无值 → 启动系统收集流程
    state.start_active_system_task(CollectedSystemContext(
        system_flow_id="system_collect_information",
        system_step_id=flow_list.get_flow_by_id(
            "system_collect_information"
        ).get_start_step().id,
        response=asdict(step.response),
        slot_name=step.slot_name,
    ))
    return None
```

这里发生了一次上下文切换：

```text
active_task（业务流程）仍然停在 ask_order_number
active_system_task（系统流程）被创建，停在 start
```

内层下一次调用 `current_activating_task()` 时，系统流程优先，去推进 `system_collect_information`。

外层拿到 `action_response`，执行 `ActionResponse`：

```text
BotMessage("请告诉我你的订单号。")
```

### 2.5 外层第 3 次

内层：

| 内层次数 | 当前上下文 | 当前 step | `_run_step` 命中 | 做了什么 | 返回 |
| --- | --- | --- | --- | --- | --- |
| 1 | `active_system_task`：system_collect_information | `listen` | `ActionFlowStep` → `_run_action_step` | 先把 step 改成 `end`，再构造 `ActionCall(action_listen)` | `ActionCall("action_listen")` |

外层：

```python
if action_call.action_name == "action_listen":
    break
```

返回：

```python
[
    BotMessage("好的，我们先处理订单状态查询。"),
    BotMessage("请告诉我你的订单号。"),
]
```

### 2.6 第 1 轮结束状态

| 字段 | 值 | 说明 |
| --- | --- | --- |
| `active_task` | `order_status_query / ask_order_number` | 业务流程停在收集订单号的步骤 |
| `active_task.slots` | `{}` | 订单号还没填 |
| `active_system_task` | `system_collect_information / end` | **不是 listen，而是 end** |
| `pending_turn` | 已 commit | 用户消息 + 两条机器人消息进入 session 历史 |

为什么系统流程 step 是 `end` 而不是 `listen`？

因为 `_run_action_step` 的顺序是：

```python
def _run_action_step(self, state, step):
    # 1. 先推进 step
    self._advance_flow_step(state, step)   # listen → end

    # 2. 再构造 ActionCall
    return self._build_action_call(state, step)  # ActionCall(action_listen)
```

外层看到 `action_listen` 直接 `break`，没有执行 `ActionListener`。  
但此时 step 已经被推进到 `end`。

所以第 2 轮开始时，系统流程虽然还在，但 step 已经是 `end`，下一次推进就会把它清掉。

---

## 3. 第 2 轮：用户发送订单号

### 3.1 层间跳转

```text
DialogueEngine._hand_text_msg
  ├── TurnPlanner.predict
  │     输入包含 active_task = order_status_query / ask_order_number
  │     输出 set_slots 命令
  ├── TurnPlanValidator.validate
  │     只有一条 set_slots，没有 start_flow，task 轨道合法
  │
  └── TaskHandler.hand
        ├── CommandProcessor.run
        │     └── _process_slots_fill
        │           └── state.set_slots({"order_number": "A20260410001"})
        │
        └── FlowExecutor.execute_flow
              └── 继续推进上一轮保存的 active_task / active_system_task
```

### 3.2 process command：set_slots

`_apply` 分派到：

```python
elif isinstance(command, SetSlotsCommand):
    self._process_slots_fill(command, state, flow_list)
```

`_process_slots_fill`（`processor.py:66-77`）：

```python
def _process_slots_fill(self, command, state, flow_list):
    state.set_slots(command.slots)
```

`DialogueState.set_slots`（`state.py:221-228`）：

```python
def set_slots(self, slots):
    if self.active_task is not None:
        self.active_task.slots.update(slots)
```

此时：

```text
active_task.flow_id = order_status_query
active_task.step_id = ask_order_number
active_task.slots = {"order_number": "A20260410001"}
```

**注意**：`set_slots` 在第 2 轮能生效，是因为上一轮的 `active_task` 已经存在。  
如果第 1 轮没有 `start_flow`，这里的 `set_slots` 会被静默丢弃。

### 3.3 外层第 1 次

内层：

| 内层次数 | 当前上下文 | 当前 step | `_run_step` 命中 | 做了什么 | 返回 |
| --- | --- | --- | --- | --- | --- |
| 1 | `active_system_task`：system_collect_information | `end` | `EndFlowStep` → `_run_end_step` | 清空 `active_system_task` | `None`，内层继续 |
| 2 | `active_task`：order_status_query | `ask_order_number` | `CollectFlowStep` → `_run_collect_step` | 订单号已有值，`_advance_flow_step` 把 step 改成 `lookup_order_status` | `None`，内层继续 |
| 3 | `active_task`：order_status_query | `lookup_order_status` | `ActionFlowStep` → `_run_action_step` | 先把 step 改成 `show_order_status`，再构造 `ActionCall` | `ActionCall("action_lookup_order_status")`，内层返回 |

第 1 步 `_run_end_step`（`executor.py:176-189`）：

```python
if state.active_system_task:
    state.end_activating_system_task()
elif state.active_task:
    state.end_activating_task()
```

因为当前有 `active_system_task`，先清理系统流程，业务流程不动。  
内层继续时，`current_activating_task()` 自动回到 `active_task`。

第 2 步 `_run_collect_step`：

```python
if state.active_task.slots.get(step.slot_name):
    # 订单号已有值
    if step.validate:
        ...
    else:
        self._advance_flow_step(state, step)
        return None
```

订单查询的 collect 没有配置 `validate`，所以直接推进。

第 3 步构造：

```python
ActionCall(
    action_name="action_lookup_order_status",
    action_kwargs=None,
)
```

外层执行：

```text
ActionRunner.run
  → ActionRegister.get("action_lookup_order_status")
  → LookupOrderStatusAction.run(state, None)
      order_number = state.active_task.slots["order_number"]
      payload = await fetch_order(order_number)
      return ActionResult(
          messages=[],
          slot_updates={
              "order_status": "已发货",
              "order_summary": "订单ID A20260410001, 订单金额金额： 199.00。包含商品： 无线耳机"
          }
      )
```

外层：

```python
final_messages.extend([])                 # 这个 Action 不产生消息
state.set_slots({
    "order_status": "已发货",
    "order_summary": "订单ID A20260410001, 订单金额金额： 199.00。包含商品： 无线耳机"
})
```

### 3.4 外层第 2 次

内层：

| 内层次数 | 当前上下文 | 当前 step | `_run_step` 命中 | 做了什么 | 返回 |
| --- | --- | --- | --- | --- | --- |
| 1 | `active_task`：order_status_query | `show_order_status` | `ActionFlowStep` → `_run_action_step` | 先把 step 改成 `end`，再构造 `ActionCall` | `ActionCall("action_response", {"text": "订单{{ slots.order_number }}当前状态是：{{ slots.order_status }}。{{ slots.order_summary }}"})` |

外层执行 `ActionResponse`：

```text
mode == static
Template 渲染：
  slots.order_number  = A20260410001
  slots.order_status  = 已发货
  slots.order_summary = 订单ID A20260410001, 订单金额金额： 199.00。包含商品： 无线耳机

BotMessage("订单 A20260410001 当前状态是：已发货。订单ID A20260410001, 订单金额金额： 199.00。包含商品： 无线耳机")
```

### 3.5 外层第 3 次

内层：

| 内层次数 | 当前上下文 | 当前 step | `_run_step` 命中 | 做了什么 | 返回 |
| --- | --- | --- | --- | --- | --- |
| 1 | `active_task`：order_status_query | `end` | `EndFlowStep` → `_run_end_step` | `active_system_task` 为空，`active_task` 存在 → `end_activating_task()` | `None`，内层继续 |
| 2 | 无 | — | `current_activating_task() is None` | 直接返回 | `ActionCall("action_listen")` |

外层：

```python
if action_call.action_name == "action_listen":
    break
```

返回：

```python
[
    BotMessage("订单 A20260410001 当前状态是：已发货。……")
]
```

### 3.6 第 2 轮结束状态

| 字段 | 值 |
| --- | --- |
| `active_task` | `None` |
| `active_system_task` | `None` |
| `slots` | 随 `TaskContext` 一起被清空 |
| `pending_turn` | 已 commit |
| 本轮回复 | 一条最终订单状态消息 |

---

## 4. 两轮完整状态迁移

| 阶段 | `active_task` | `active_system_task` | `slots.order_number` | 产出消息 |
| --- | --- | --- | --- | --- |
| 第 1 轮开始 | None | None | — | — |
| `start_flow` 后 | order_status_query / start | system_task_started / start | — | — |
| 系统开场白后 | order_status_query / start | None | — | 好的，我们先处理订单状态查询。 |
| collect 发现缺槽 | order_status_query / **ask_order_number** | system_collect_information / start | — | — |
| 反问后 | order_status_query / ask_order_number | system_collect_information / **end** | — | 请告诉我你的订单号。 |
| 第 1 轮结束 | order_status_query / ask_order_number | system_collect_information / end | 未填 | 已 commit |
| 第 2 轮 `set_slots` 后 | order_status_query / ask_order_number | system_collect_information / end | A20260410001 | — |
| 清理系统流程后 | order_status_query / ask_order_number | None | A20260410001 | — |
| collect 跳过反问 | order_status_query / lookup_order_status | None | A20260410001 | — |
| 查订单后 | order_status_query / show_order_status | None | A20260410001 + order_status + order_summary | — |
| 最终回复后 | order_status_query / end | None | 同上 | 订单 A20260410001 当前状态是：已发货。…… |
| 流程结束 | None | None | 清空 | — |

---

## 5. 两个 while 的调用关系总结

```text
TaskHandler.hand
  │
  ├── CommandProcessor.run
  │     └── 所有命令先改 state
  │           start_flow → active_task + active_system_task
  │           set_slots  → active_task.slots
  │
  └── FlowExecutor.execute_flow
        │
        ├── 外层 while
        │     │
        │     ├── action_call = _advance_flow_util_action()
        │     │     │
        │     │     └── 内层 while
        │     │           ├── 读 current_activating_task()
        │     │           ├── 取 flow / step
        │     │           ├── _run_step()
        │     │           │     ├── start   → 改 step，继续
        │     │           │     ├── collect → 缺槽建系统流程 / 有槽推进
        │     │           │     ├── action  → 改 step，返回 ActionCall
        │     │           │     └── end     → 清流程，继续
        │     │           └── 遇到 action 或没有流程 → 返回
        │     │
        │     ├── if action_listen → break
        │     └── else → ActionRunner.run → ActionResult
        │                 ├── messages 累加
        │                 └── slot_updates 写回
        │
        └── return final_messages
```

一句话：

> **内层 while 负责「从当前 step 走到下一个 action」；外层 while 负责「执行这个 action，然后继续找下一个 action」。**  
> `action_listen` 是唯一能让外层停下来的信号。

---

## 6. 当前代码会卡在哪里

上文的 trace 是**设计意图**。按当前仓库代码，会在这几个位置出问题：

| 位置 | 问题 | 影响 |
| --- | --- | --- |
| `atguigu/task/flow/executor.py:73` | 用 `current_activating_task.flow_id`，但 `SystemContext` 只有 `system_flow_id` | 第 1 轮第一次推进系统流程就 `AttributeError` |
| `atguigu/task/flow/executor.py:79` | 用 `current_activating_task.system_flow_id`，但 `TaskContext` 只有 `step_id` | 推进业务流程时 `AttributeError` |
| `atguigu/task/flow/executor.py:133` | `_advance_flow_step` 统一写 `system_flow_id` | 业务流程 step 无法正确推进 |
| `atguigu/task/flow/steps.py:61-63` | 字符串 `next` 被构造成基类 `FlowStepLink`，而 `_select_step_id` 只识别 `FlowStepStaticLink` / `FlowStepFallbackLink` / `FlowStepConditionalLink` | 返回 `"not exist link"`，下一步取到 `None`，内层循环可能空转 |
| `atguigu/task/flow/flows.py:63-67` | `flow.id` 应为 `flow_id` | `get_flow_by_id` 查不到流程，`flow` 为 None |
| `atguigu/task/loader.py:30-40` | `FlowLoader` 没有 `load_slots`；`user_flows.yml` 开头还有三引号说明 | 流程 YAML 加载失败 |
| `atguigu/task/action/builder.py:30-69` | `register_custom_actions` 内部定义同名函数但没有调用 | 自定义 Action 不会注册 |
| `atguigu/task/action/customer/lookup_order_status.py:14` | `from test import fetch_order`，`test.py` 为空 | 自定义 Action 导入失败 |
| `atguigu/task/command/commands.py:44` | `"resum_flow"` 拼写错误 | `resume_flow` 映射不到类 |
| `atguigu/plan/validator.py:77` | `INVALID_TASK_COMMANDS` 与枚举成员不一致 | 命中该分支时 `AttributeError` |
| `atguigu/plan/turn_planner.py:50` | `state.interrupted_activating_tasks` 字段不存在 | 第 1 轮 Planner 就可能崩 |
| `atguigu/history/builder.py:34` | `turn.bot_messages` 应为 `bot_message` | 第 2 轮构建历史时 `AttributeError` |

> 完整问题清单见 [01-订单查询双轨道.md](01-订单查询双轨道.md) 第 9 章。
