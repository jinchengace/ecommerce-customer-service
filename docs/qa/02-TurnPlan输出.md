# TurnPlan 输出格式与 Prompt 示例

> 关联文档：[01-订单查询双轨道.md](01-订单查询双轨道.md)  
> 本文覆盖：TurnPlan 的确定输出形式、knowledge / task 两条轨道的确定性示例、完整 Prompt、验收断言、当前代码注意点。

---

## 0. 先分清两个 LLM 调用

| 阶段 | Prompt | 输入 | 输出 |
| --- | --- | --- | --- |
| **TurnPlanner** | `atguigu/prompts/jinja2/turn_plan.jinja2` | 用户原话、历史、聚焦对象、当前任务、可用 flows、知识意图表 | **结构化 JSON：`TurnPlan`** |
| **KnowledgeResponder** | `atguigu/prompts/jinja2/knowledge_respond.jinja2` | 用户问题、历史、Provider 返回的知识片段 | **自然语言回答** |

本文主要分析 TurnPlanner。它只有一份 Prompt，通过注入不同的上下文，让模型在三轨之间选择。

---

## 1. TurnPlan 通用契约

模型只能输出三个顶层字段：

```json
{
  "task": null,
  "knowledge": null,
  "chitchat": null
}
```

规则：

- 每个字段的值必须是 JSON 对象或 `null`。
- 只能输出合法 JSON，不能输出 Markdown 代码块、解释文字或额外字段。
- 可以同时填写多条轨道；但引擎一次只执行一条，多条会转澄清。
- `activated_tracks()` 收集所有非空轨道：

```python
def activated_tracks(self):
    tracks = []
    if self.task is not None:      tracks.append("task")
    if self.knowledge is not None: tracks.append("knowledge")
    if self.chitchat is not None:  tracks.append("chitchat")
    return tracks
```

解析入口：`atguigu/plan/turn_plan.py:42-54`。

---

## 2. knowledge 轨道

### 2.1 确定输出

订单查询走 knowledge 轨道，使用 `order_info` 意图：

```json
{
  "task": null,
  "knowledge": {
    "intents": ["order_info"]
  },
  "chitchat": null
}
```

模型实际应输出单行裸 JSON：

```json
{"task":null,"knowledge":{"intents":["order_info"]},"chitchat":null}
```

解析后：

```python
TurnPlan(
    task=None,
    knowledge=KnowledgeTurnPlan(intents=["order_info"]),
    chitchat=None,
)
```

```python
plan.activated_tracks() == ["knowledge"]
```

### 2.2 允许的 intent

必须来自 `atguigu/knowledge/intents.py:11-40`：

```text
product_info
order_info
refund_policy
return_policy
shipping_policy
platform_rule
general_ecommerce_info
```

订单查询对应：

```json
{"intents": ["order_info"]}
```

多意图可以合并：

```json
{
  "task": null,
  "knowledge": {
    "intents": ["order_info", "shipping_policy"]
  },
  "chitchat": null
}
```

knowledge 轨道内部允许多个 intent；task 轨道最多一个 `start_flow`。

### 2.3 输入变量

示例场景：

```text
sender_id = user_1001
用户之前已经点过订单卡片，state.focused_object = 订单 A20260410001
当前没有 active_task
当前 session 历史为空
用户本轮文本：查一下这个订单现在到哪了
```

| 变量 | 值 |
| --- | --- |
| `user_message` | `查一下这个订单现在到哪了` |
| `current_conversation` | 空字符串 |
| `focused_object_json` | `{"id":"A20260410001","type":"order","title":"订单 A20260410001","attributes":{}}` |
| `active_task_json` | `null` |
| `interrupted_tasks_json` | `[]` |
| `available_flows_json` | 见完整 Prompt |
| `knowledge_intents_json` | 见完整 Prompt |

### 2.4 完整 Prompt

> `json.dumps` 实际输出单行 JSON；下面为可读性做了换行缩进。  
> 当前 `FlowLoader` 读取的是 `flow_name`，YAML 写的是 `name`；严格按当前代码 `flow_name` 会是空串，下面按设计意图填了名称。

```text
## 任务说明
你的任务是分析当前对话上下文，并生成一个 TurnPlan JSON。

TurnPlan 顶层只允许以下三个字段：
- `task`
- `knowledge`
- `chitchat`

规则：
- 这三个字段的值必须是 JSON 对象或 null。
- 请根据用户真实表达的意图生成结果。
- 如果用户同时表达了多个意图，可以同时填写多个轨道。
- 后续执行引擎一次只能处理一个轨道；如果你输出多个轨道，系统会再向用户澄清先处理哪一个。
- 不要输出额外字段。
- 只输出合法 JSON，不要输出 markdown。
- 最终答案只能是 JSON 文本本身，不要使用 Markdown 代码块包裹，例如以三个反引号和 json 开头的结构。

---

## Task 结构
当用户是在办理业务时，填写 `task`：

Task 对象示例：
{
  "commands": [
    {"command": "start_flow", "flow": "<flow_id>"},
    {"command": "resume_task"},
    {"command": "resume_flow", "flow": "<flow_id>"},
    {"command": "cancel_flow"},
    {"command": "set_slots", "slots": {"<slot_name>": "<value>"}}
  ]
}

仅允许以下 task commands：
- `start_flow`
- `resume_flow`
- `cancel_flow`
- `set_slots`

可用 flows：
{
  "flows": [
    {
      "flow_id": "onboarding",
      "flow_name": "欢迎引导",
      "description": "在聊天窗口初次打开时欢迎用户，并介绍助手可处理的电商服务。这个 flow 通常由系统主动触发。",
      "slots": {}
    },
    {
      "flow_id": "order_status_query",
      "flow_name": "订单状态查询",
      "description": "帮用户查询订单当前的处理状态，例如待付款、待发货、已发货或已完成。",
      "slots": {
        "order_number": {
          "name": "order_number",
          "type": "text",
          "label": "订单号",
          "description": "用户的订单号"
        }
      }
    },
    {
      "flow_id": "logistics_tracking",
      "flow_name": "物流查询",
      "description": "帮用户查询订单物流进度、物流单号和配送公司信息。",
      "slots": {
        "order_number": {
          "name": "order_number",
          "type": "text",
          "label": "订单号",
          "description": "用户的订单号"
        }
      }
    },
    {
      "flow_id": "refund_request",
      "flow_name": "退款申请",
      "description": "帮用户提交简单的退款申请，收集订单号和退款原因。",
      "slots": {
        "order_number": {
          "name": "order_number",
          "type": "text",
          "label": "订单号",
          "description": "用户的订单号"
        },
        "refund_reason": {
          "name": "refund_reason",
          "type": "text",
          "label": "退款原因",
          "description": "申请退款的原因"
        }
      }
    },
    {
      "flow_id": "similar_product_recommendation",
      "flow_name": "相似商品推荐",
      "description": "基于当前商品为用户推荐类似商品。当前版本先保留流程入口，具体推荐能力后续接入。",
      "slots": {
        "product_id": {
          "name": "product_id",
          "type": "text",
          "label": "商品ID",
          "description": "当前咨询商品的唯一标识"
        }
      }
    },
    {
      "flow_id": "human_handoff",
      "flow_name": "人工客服",
      "description": "将当前对话转交给人工客服处理。",
      "slots": {}
    }
  ]
}

---

## Knowledge 结构
当用户是在咨询信息时，填写 `knowledge`：

Knowledge 对象示例：
{
  "intents": ["<intent>"]
}

允许的 intent（从下列选项中选择，可以选择一个或多个）：
[
  {"id": "product_info", "description": "商品信息咨询"},
  {"id": "order_info", "description": "订单信息咨询"},
  {"id": "refund_policy", "description": "退款政策咨询"},
  {"id": "return_policy", "description": "退货政策咨询"},
  {"id": "shipping_policy", "description": "配送政策咨询"},
  {"id": "platform_rule", "description": "平台规则咨询"},
  {"id": "general_ecommerce_info", "description": "电商通用信息咨询"}
]

---

## Chitchat 结构
当用户是在闲聊时，填写 `chitchat`：

Chitchat 对象示例：
{}

---

## 当前状态

### Active Task
null

### Interrupted Tasks
[]

### Focused Object
{"id":"A20260410001","type":"order","title":"订单 A20260410001","attributes":{}}

---

## 对话历史


---

## 当前任务
请根据用户最后一句话生成 TurnPlan：
"""查一下这个订单现在到哪了"""

TurnPlan 只允许输出以下形状：

{
  "task": null,
  "knowledge": null,
  "chitchat": null
}

请根据用户真实意图，把对应字段替换成对象；没有命中的字段保持 null。

不要输出解释。
不要使用 markdown 代码块。
你的 TurnPlan:
```

### 2.5 期望输出与验收

期望输出：

```json
{"task":null,"knowledge":{"intents":["order_info"]},"chitchat":null}
```

单测断言：

```python
plan = TurnPlan.from_dict({
    "task": None,
    "knowledge": {"intents": ["order_info"]},
    "chitchat": None,
})

assert plan.activated_tracks() == ["knowledge"]
assert plan.task is None
assert plan.knowledge is not None
assert plan.knowledge.intents == ["order_info"]
assert plan.chitchat is None
```

Validator 断言（设计口径）：

```python
state.focused_object = FocusedObject(
    id="A20260410001",
    type="order",
    title="订单 A20260410001",
)

result = validator.validate(
    plan,
    state=state,
    knowledge_intents=KNOWLEDGE_INTENTS,
    flow_list=flows,
)

assert result.valid is True
```

### 2.6 常见非法输出

| 输出 | 问题 |
| --- | --- |
| `{"knowledge":"order_info"}` | `knowledge` 不是对象，解析时调用字符串 `.get` 会报错 |
| `{"knowledge":{"intents":[]}}` | 设计上 `MISSING_KNOWLEDGE_INTENT`；当前校验被注释，可能继续往下走 |
| `{"knowledge":{"intents":["order_query"]}}` | 意图不在注册表，`knowledge_intents[intent]` 会 `KeyError` |
| `{"task":null,"knowledge":null,"chitchat":{}}` | `{}` 是 falsy，解析后 `chitchat=None`，可能 `MISSING_TRACK` |
| 同时输出 `task` 和 `knowledge` | `MULTIPLE_TRACKS`，转澄清 |
| 带 Markdown 代码块或解释文字 | `JsonOutputParser` 可能失败或输出不符合契约 |

---

## 3. task 轨道

### 3.1 确定输出：一轮完成

用户：

> 帮我查一下订单 A20260410001 的状态

模型输出：

```json
{
  "task": {
    "commands": [
      { "command": "start_flow", "flow": "order_status_query" },
      { "command": "set_slots", "slots": { "order_number": "A20260410001" } }
    ]
  },
  "knowledge": null,
  "chitchat": null
}
```

解析后：

```text
TurnPlan
└── task: TaskTurnPlan
    └── commands:
        ├── StartedFlowCommand(command="start_flow", flow="order_status_query")
        └── SetSlotsCommand(command="set_slots", slots={"order_number": "A20260410001"})
```

槽位名必须与 YAML 一致：

```text
order_number
product_id
refund_reason
```

不能写成 `order_id`、`order_no`，否则流程读不到。

### 3.2 两轮完成

#### 第 1 轮：用户只说「查订单状态」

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

#### 第 2 轮：用户补订单号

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

### 3.3 其他命令

取消流程：

```json
{
  "task": {
    "commands": [
      { "command": "cancel_flow" }
    ]
  },
  "knowledge": null,
  "chitchat": null
}
```

恢复流程：

```json
{
  "task": {
    "commands": [
      { "command": "resume_flow", "flow": "order_status_query" }
    ]
  },
  "knowledge": null,
  "chitchat": null
}
```

### 3.4 非法输出

| 输出 | 问题 |
| --- | --- |
| `{"task":{"commands":[]},...}` | `MISSING_TASK_COMMANDS` |
| 两个 `start_flow` | `MULTIPLE_TASK_FLOWS` |
| `start_flow` 的 flow 不存在 | `UNKNOWN_TASK_FLOW` |
| `{"command":"refund"}` | `Command.from_dict` 在解析阶段找不到映射类，直接报错 |
| `task` 和 `knowledge` 同时非空 | `MULTIPLE_TRACKS` |

---

## 4. 当前代码注意点

| 位置 | 问题 | 影响 |
| --- | --- | --- |
| `atguigu/plan/turn_planner.py:50` | 使用 `state.interrupted_activating_tasks`，实际字段是 `interrupted_active_tasks` | Planner 渲染前 `AttributeError` |
| `atguigu/plan/turn_planner.py:68-79` | 传入 `available_flows` / `active_task` / `interrupted_tasks` / `focused_object` | 模板使用 `_json` 后缀，相关段落渲染为空 |
| `atguigu/prompts/jinja2/turn_plan.jinja2:41-75` | 使用 `available_flows_json` / `active_task_json` / `interrupted_tasks_json` / `focused_object_json` | 与 Planner 的 key 不一致 |
| `atguigu/task/command/commands.py:44` | 映射表写 `"resum_flow"`，Prompt 写 `"resume_flow"` | `resume_flow` 映射不到类 |
| `atguigu/task/loader.py:30-40` | `FlowLoader` 没有 `load_slots`；`user_flows.yml` 开头有三引号说明 | 流程 YAML 加载失败 |
| `atguigu/task/flow/flows.py:63-67` | `flow.id` 应为 `flow_id` | `get_flow_by_id` 查不到流程 |
| `atguigu/plan/validator.py:121-142` | knowledge 校验整体被注释 | 空 intents、未知 intent、无聚焦对象都会放行 |

> 完整问题清单见 [01-订单查询双轨道.md](01-订单查询双轨道.md) 第 9 章。
