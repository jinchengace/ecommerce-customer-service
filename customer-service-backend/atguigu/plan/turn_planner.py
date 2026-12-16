import json
from dataclasses import asdict
from typing import Any

from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import PromptTemplate

from atguigu.domain.messages import UserMessage
from atguigu.domain.state import DialogueState
from atguigu.history.builder import ChatHistoryBuilder
from atguigu.infrastructure.llm import llm_client
from atguigu.knowledge.intents import KnowledgeIntent
from atguigu.plan.turn_plan import TurnPlan
from atguigu.prompts.loader import load_prompt_template
from atguigu.task.flow.flows import FlowsList


class TurnPlanner:
    """
    对话轮次规划器  predict 预测
    """
    async def predict(self,
                      user_message: UserMessage,
                      *,
                      state: DialogueState,
                      flow_list: FlowsList,
                      intents:dict[str, KnowledgeIntent]
                      ) -> TurnPlan:

        #1.构建提示词模板要的内容(不需要构建提示词模板)
        prompt_inputs : dict[str, Any] = self._prepare_prompt_inputs(user_message, state=state, flow_list=flow_list, intents=intents)

        #2.调用大语言模型
        turn_plan = await self.predict_from_prompt_inputs(prompt_inputs)
        return turn_plan
    #
    def _prepare_prompt_inputs(self,
                               user_message: UserMessage,
                               *,
                               state: DialogueState,
                               flow_list: FlowsList,
                               intents:dict[str, KnowledgeIntent]
                               ) -> dict[str, Any]:

        user_message= ChatHistoryBuilder.process_user_message(user_message)
        current_conversation = ChatHistoryBuilder.build(state.current_session().turns[-10:])

        focused_object_json = json.dumps(state.focused_object.to_dict(), ensure_ascii=False) if state.focused_object else "null"

        interrupted_tasks_json = json.dumps([paused_task.to_dict() for paused_task in state.interrupted_activating_tasks], ensure_ascii=False)

        active_task_json = json.dumps(state.active_task.to_dict(), ensure_ascii=False) if state.active_task else "null"

        #业务流程（只用提供业务流程给LLM：需要业务流程信息，不需要系统流程信息，且业务流程也需要steps  但是不提供steps信息给LLM，步骤太细，浪费Token，又可能干扰判断 ）
        available_flows_json = json.dumps({
            "flows":[
                {
                    k : v for k , v  in asdict(flow).items() if k != "steps"
                } for flow in flow_list.flows if not flow.flow_id.startswith("system_")
            ]
        }, ensure_ascii=False)

        knowledge_intents = json.dumps(
            [{"id":intent.id, "description":intent.description} for intent in intents.values()],
            ensure_ascii=False
            )

        return {
            "user_message": user_message,
            "current_conversation": current_conversation,

            "focused_object": focused_object_json,

            "interrupted_tasks": interrupted_tasks_json,
            "active_task": active_task_json,

            "available_flows": available_flows_json,
            "knowledge_intents_json": knowledge_intents
        }
    # 2.根据提示词模板和输入内容，生成提示词，并调用大语言模型，返回
    #根据 prompt 输入参数执行模型推理/生成，返回 TurnPlan对象
    async def predict_from_prompt_inputs(self, prompt_inputs: dict[str, Any]) -> TurnPlan:

        # 1. 加载提示词模版
        task_prompt_template = load_prompt_template("turn_plan")

        # 解析 prompt_template = " "
        prompt_template = PromptTemplate.from_template(template=task_prompt_template, template_format="jinja2")

        #3.构建链执行（提示词模版对象 | 模型实现对象 | json输出解析器对象）
        chain = prompt_template | llm_client | JsonOutputParser()

        turn_plan_dict =   await chain.ainvoke(prompt_inputs)

        # 返回 TurnPlan对象
        return TurnPlan.from_dict(turn_plan_dict)












