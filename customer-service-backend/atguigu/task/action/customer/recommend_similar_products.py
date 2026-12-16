# -*- coding: utf-8 -*-
"""
@File    : recommend_similar_products.py
@Time    : 2026/11/22 10:31
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from typing import Any

from atguigu.domain.messages import BotMessage
from atguigu.domain.state import DialogueState
from atguigu.task.action.base import Action, ActionResult
from atguigu.task.action.customer.shared import fetch_product


class RecommendSimilarProductsAction(Action):
    name = "action_recommend_similar_products"

    async def run(self, state: DialogueState, action_args: dict[str, Any]) -> ActionResult:
        """
        从中台服务中查询商品推荐的接口
        :param state:
        :param action_args:
        :return:
        """

        product_id = state.active_task.slots.get("product_id")
        label = product_id or "这件商品"

        payload = await fetch_product(product_id)
        if payload:
            label = str(payload.get("title") or "").strip() or label

        text =(
            f"我已经收到你对{label}的相似商品推荐需求。"
            f"当前系统还未正式接入商品推荐功能，未来将提供更丰富的商品推荐服务。"
        )

        return ActionResult(
            messages=[BotMessage(text=text)]
        )
















