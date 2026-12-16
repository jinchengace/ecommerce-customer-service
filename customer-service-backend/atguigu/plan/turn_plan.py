# -*- coding: utf-8 -*-
"""
@File    : turn_plan.py
@Time    : 2026/11/15 09:22
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from dataclasses import dataclass, field
from enum import Enum

from typing import Any

from atguigu.task.command.commands import Command


@dataclass
class TaskTurnPlan:
    commands: list[Command] = field(default_factory=list)


    @classmethod
    def from_dict(cls, task_data : dict[str, Any]) -> "TaskTurnPlan":
        return cls(commands=[Command.from_dict(command) for command in task_data.get("commands", [])])


@dataclass
class KnowledgeTurnPlan:
    intents: list[str]

    @classmethod
    def from_dict(cls, knowledge_data : dict[str, Any]) -> "KnowledgeTurnPlan":

        return cls(intents=knowledge_data.get("intents", []))

class ChitChatTurnPlan:
    chat : str




@dataclass
class TurnPlan:
    task:TaskTurnPlan | None = None
    knowledge: KnowledgeTurnPlan | None = None
    chitchat: ChitChatTurnPlan | None = None

    @classmethod
    def from_dict(cls, turn_plan_data : dict[str, Any]) -> "TurnPlan":
        return cls(
            task=TaskTurnPlan.from_dict(turn_plan_data['task']) if turn_plan_data.get('task') else None,
            knowledge=KnowledgeTurnPlan.from_dict(turn_plan_data['knowledge']) if turn_plan_data.get('knowledge') else None,
            chitchat=ChitChatTurnPlan(chat =turn_plan_data.get('chitchat')) if turn_plan_data.get('chitchat') else None
        )

    def activated_tracks(self):
        tracks=[]
        if self.task is not None:
            tracks.append("task")
        if self.knowledge is not  None:
            tracks.append("knowledge")
        if self.chitchat is not None:
            tracks.append("chitchat")

        return tracks

class ClarifyReason( Enum):
    # group1 轨道层面 三个track都为空  同时命中多个track
    MISSING_TRACK = "missing_track"
    MULTIPLE_TRACKS = "multiple_tracks"
    # group2  task轨道内部
    MISSING_TASK_COMMANDS = "missing_task_commands" # task轨道缺少命令
    INVALID_TASK_COMMAND = "invalid_task_command" #commands 里有不认识的命令类型
    MULTIPLE_TASK_FLOWS = "multiple_task_flows" # 一次出现多个 start_flow 同时想开好几个流程
    UNKNOWN_TASK_FLOW = "unknown_task_flow" # 指定的Flow在系统里不存在
    # group3  knowledge / 对象相关
    MISSING_KNOWLEDGE_INTENTS = "missing_knowledge_intents" # knowledge 缺少 intents
    MISSING_FOCUSED_INTENT = "missing_focused_intent"   # knowledge 缺少 focused_intent
    OBJECT_REQUIRES_INTENT = "object_requires_intent"   #  有 对象 但是没有 intents




@dataclass
class TurnPlanValidationResult:
    """
    检验器的校验结果
    """
    valid:bool
    reason : ClarifyReason | None = None


