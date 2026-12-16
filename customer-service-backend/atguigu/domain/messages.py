"""
用户消息、机器消息数据模型
"""
from enum import Enum
from typing import Any, Self
from dataclasses import dataclass, field



class MessageType(Enum):
    TEXT = "text"
    OBJECT = "object"

@dataclass(slots=True)
class FocusedObject:
    id: str # 订单类型卡片代表订单编号A20260410001 商品类型卡片代表商品ID SKU10002
    type: str # order or product
    title: str | None = None
    attributes: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """
        将实例对象转换为字典结构
        :return:
        """
        return {
            "id": self.id,
            "type": self.type,
            "title": self.title,
            "attributes": dict(self.attributes)  # 浅拷贝 数据做隔离(可变对象会受到影响) copy.deepcopy()深拷贝
        }
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """
        将字典结构转换为实例对象
        :param data:
        :return:
        """
        return cls(
            id=data["id"],
            type=data["type"],
            title=data.get("title"),
            attributes=dict(data.get("attributes", {}))
        )

# 插槽  slots
@dataclass(slots=True)
class UserMessage:
    sender_id: str
    message_id: str
    type: MessageType
    text: str | None = None
    object: FocusedObject | None = None

    def to_dict(self) -> dict[str,Any]:
        """
        将实例对象转换为字典结构
        :return:
        """
        return {
            "sender_id": self.sender_id,
            "message_id": self.message_id,
            "type": self.type.value,
            "text": self.text,
            "object": self.object.to_dict() if self.object is not None else None
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """
        将字典结构转换为实例对象
        :param data:
        :return:
        """
        return cls(
            sender_id=data["sender_id"],
            message_id=data["message_id"],
            type=MessageType(data["type"]),
            text=data.get("text"),
            object=FocusedObject.from_dict(data.get("object")) if data.get("object") is not None else None
        )

@dataclass(slots=True)
class BotMessage:
    """
    机器人回复的消息
    """

    text: str | None = None # 应用的内容结果都会给text属性
    object: FocusedObject | None = None # 扩展点

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "object": self.object.to_dict() if self.object is not None else None
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        return cls(
            text=data.get('text'),
            object=FocusedObject.from_dict(data['object']) if data.get('object') else None
        )

@dataclass(slots=True)
class ProcessResult:
    sender_id: str
    message_id: str
    messages :list[ BotMessage] = field(default_factory=list)

