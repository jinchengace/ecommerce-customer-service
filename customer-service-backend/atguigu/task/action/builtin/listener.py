# -*- coding: utf-8 -*-
"""
@File    : listener.py
@Time    : 2026/11/22 10:01
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from typing import Any

from atguigu.domain.state import DialogueState
from atguigu.task.action.base import Action, ActionResult


class ActionListener(Action):

    name = "action_listener"

    def run(self, state: DialogueState, action_args: dict[str, Any]) -> ActionResult:
        pass

