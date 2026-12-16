# -*- coding: utf-8 -*-
"""
@File    : register.py
@Time    : 2026/11/22 10:37
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from atguigu.task.action.base import Action


class ActionRegister:

    def __init__(self):
        self._actions : dict[str, Action] = {}

    def register(self, action: Action) ->None:

        self._actions[action.name] = action

    def get(self,name:str) ->Action:
        if name not in self._actions:
            raise ValueError(f"Action {name} not found")

        return self._actions[name]

