# -*- coding: utf-8 -*-
"""
@File    : knowledge.py
@Time    : 2026/11/25 08:08
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
import asyncio
import json
from typing import Any

import httpx

from atguigu.config.settings import settings
from atguigu.domain.state import DialogueState
from atguigu.infrastructure import http_client
from atguigu.knowledge.providers.base import KnowledgeProvider, KnowledgeChunk


class ProductAPIProvider(KnowledgeProvider):
    provider_id =  'api.product'

    async def retrieve(self, state: DialogueState) -> list[KnowledgeChunk]:
        product_id = state.focused_object.id
        data : dict[str, Any ] = await self._get_product_info_by_id(product_id)
        text = json.dumps(data, ensure_ascii=False, indent=2)
        return [KnowledgeChunk(content=f"商品信息:\n{text}")]

    async def _get_product_info_by_id(self, product_id : str) -> dict[str, Any]:
        url = f"{settings.commerce_api_base_url}/products/{product_id}"
        response = await http_client.http_client.get(url)
        return response.json()["data"]


class OrderAPIProvider(KnowledgeProvider):
    provider_id =  'api.order'

    # 检索订单信息
    async def retrieve(self, state: DialogueState) -> list[KnowledgeChunk]:
        focused_object = state.focused_object
        order_number = focused_object.id

        order_payload ,logistics_payload = await asyncio.gather(
            self._fetch_order(order_number),
            self._fetch_logistics(order_number)
        )
        return [
            KnowledgeChunk(
                content="订单与物流信息：\n" + json.dumps(
                    {"order_number": order_number,
                     "order": order_payload,
                     "logistics": logistics_payload},
                    ensure_ascii=False,
                    indent=2)
            ),
        ]

    async def _fetch_order(self, order_number: str) -> dict[str, Any]:
        # commerce 商务
        url = f"{settings.commerce_api_base_url}/orders/{order_number}/logistics"
        response = await http_client.http_client.get(url)
        return response.json().get("data",{})

    async def _fetch_logistics(self, order_number: str) -> dict[str, Any]:
        # logistics 物流
        url = f"{settings.commerce_api_base_url}/logistics/{order_number}/logistics"
        response = await http_client.http_client.get(url)
        return response.json().get("data",{})



class FAQProvider(KnowledgeProvider):
    """
    FAQ问题集问答查询的能力接入进来
    """
    provider_id =  'faq.default'

    async def retrieve(self, state: DialogueState) -> list[KnowledgeChunk]:
        return [KnowledgeChunk(content="未检索到相关问题")]


class RAGProvider(KnowledgeProvider):
    """
    RAG知识库的能力接入进来
    """
    provider_id =  'rag.default'

    async def retrieve(self, state: DialogueState) -> list[KnowledgeChunk]:
        # TODO (通过HTTP请求 接入知识库暴露的知识检索接口)
        return [KnowledgeChunk(content="未检索到相关问题")]

















    

