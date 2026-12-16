# -*- coding: utf-8 -*-
"""
@File    : runner.py
@Time    : 2026/11/22 10:37
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from atguigu.domain.state import DialogueState
from atguigu.task.action.base import ActionCall, ActionResult
from atguigu.task.action.register import ActionRegister


class ActionRunner:
    """
    负责使用对应的Action（action_name --> action -->action的run方法)
    """
    def __init__(self, registry:ActionRegister):
        self.registry = registry

    async def run(self,action_call:ActionCall, state:DialogueState) -> ActionResult:
        action_name = action_call.action_name
        action = self.registry.get(action_name)
        return await action.run(state, action_call.action_kwargs)
