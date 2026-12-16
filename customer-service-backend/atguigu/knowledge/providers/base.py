# -*- coding: utf-8 -*-
"""
@File    : base.py
@Time    : 2026/11/25 08:07
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from abc import abstractmethod
from dataclasses import dataclass

from atguigu.domain.state import DialogueState


@dataclass
class KnowledgeChunk:
    content: str #检索到的内容


class KnowledgeProvider:

    provider_id =""

    @abstractmethod
    async def retrieve(self, state: DialogueState) -> list[KnowledgeChunk]:
        pass




















