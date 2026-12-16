# -*- coding: utf-8 -*-
"""
@File    : base.py
@Time    : 2026/11/22 09:56
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from atguigu.domain.messages import BotMessage
from atguigu.domain.state import DialogueState


@dataclass
class ActionResult:
    messages: list[BotMessage] =field(default_factory=list)
    slot_updates:dict[str, Any] =field(default_factory=dict)

@dataclass
class ActionCall:
    action_name: str
    action_kwargs: dict[str, Any] = field(default_factory=dict)

class Action(ABC):
    """
    Action基类
    """

    name :str # 抽象action的名字

    @abstractmethod
    def run(self, state: DialogueState, action_args: dict[str, Any]) -> ActionResult:
        pass











