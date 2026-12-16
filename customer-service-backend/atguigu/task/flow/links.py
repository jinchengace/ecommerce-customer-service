# -*- coding: utf-8 -*-
"""
@File    : links.py
@Time    : 2026/11/11 18:39
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""

from dataclasses import dataclass

@dataclass(slots=True)
class FlowStepLink:
    """
    边的基类：提供下一个step_id
    """
    target:str # 下一个步骤的ID

#这是 Python 的一个优化：它让实例用 `__slots__` 存字段，省内存、访问更快，还能防止手滑给对象加未定义的属性。
# 流程对象一旦加载就大量驻留内存，用 slots 是合理的。
@dataclass(slots=True)
class FlowStepStaticLink(FlowStepLink):
    """
    静态边：提供下一个step_id
    next: ask_refund_reason
    """
    pass

@dataclass(slots=True)
class FlowStepConditionalLink(FlowStepLink):
    """
    路由边：提供下一个step_id
    next:
            - if: "context.get('reason') == 'clarification_rejected'"
            then: clarification_rejected
    """
    condition: str # "context.get('reason') == 'clarification_rejected'"  eval()计算

@dataclass(slots=True)
class FlowStepFallbackLink(FlowStepLink):
    """
    动态边：提供下一个step_id
    next:
            - else: ask_rephrase
    """
    pass
