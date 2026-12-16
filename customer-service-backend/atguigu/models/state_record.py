# -*- coding: utf-8 -*-
"""
@File    : state_record.py
@Time    : 2026/11/13 19:09
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from sqlalchemy import TEXT
from sqlalchemy.orm import mapped_column, Mapped

from atguigu.models.base import Base


class DialogueStateRecord(Base):
    """
    mapped_column:定义字段的约束【是否为空、是否是主键、是否建立索引】 元数据（默认值）
    Mapped:非晶态检查工具做类型提示、自动将类型和属性映射表中的咧种
    """
    __tablename__ = "dialogue_state"

    sender_id : Mapped[str] = mapped_column(primary_key=True) # Python中定义的字段类型 str --> 类型推断（varchar类型)
    state_json: Mapped[str] = mapped_column(TEXT,nullable=False,default={}) #数据库中该列指定的TEXT（长文本类型）














