# -*- coding: utf-8 -*-
"""
@File    : flows.py
@Time    : 2026/11/11 16:50
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from dataclasses import dataclass, field
from typing import Dict

from atguigu.task.flow.steps import FlowStep, FlowStepType, StartFlowStep


@dataclass(slots=True)
class FlowSlot:
    name: str  # 槽位名字
    type: str  # 槽位的类型
    label: str
    description: str



@dataclass(slots=True)
class Flow:
    """
    流程
    """
    flow_id: str
    flow_name: str
    description: str
    steps: list[FlowStep] =field(default_factory=list)
    slots: list[FlowSlot] =field(default_factory=list)

    def start_step(self) -> FlowStep | None:
        for step in self.steps:
            if step.type == FlowStepType.START:
                return step
        return None

    def get_step_by_id(self, step_id: str) -> FlowStep | None:
        for step in self.steps:
            if step.id == step_id:
                return step
        return None

    def get_start_step(self) -> StartFlowStep | None:
        for step in self.steps:
            if isinstance(step, StartFlowStep):
                return step
        return None


@dataclass(slots=True)
class FlowsList:
    """
    一个结构表示两份yaml文件
    """

    flows: list[Flow] =field(default_factory=list)
    slots: Dict[str,FlowSlot] =field(default_factory=dict)

    def get_flow_by_id(self, flow_id: str) -> Flow | None:
        for flow in self.flows:
            if flow.id == flow_id:
                return flow
        return None