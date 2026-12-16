from typing import Any

from pydantic import BaseModel

class ChatObject(BaseModel):
    id: str
    type: str
    title: str | None = None
    attributes: dict[str, Any]


class ChatBotMessage(BaseModel):
    text: str | None = None
    object: ChatObject | None = None


class ChatRequest(BaseModel):
    sender_id: str
    text: str |None
    object:ChatObject | None


class ChatResponse(BaseModel):
    sender_id: str
    message_id: str
    messages :list[ChatBotMessage]

