# -*- coding: utf-8 -*-
"""
@File    : chat_router.py
@Time    : 2026/11/13 08:32
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
import uuid

from fastapi import APIRouter, Depends

from atguigu.api.dependencies import get_dialogue_service, DialogueServiceDep
from atguigu.api.schemas import ChatRequest, ChatResponse, ChatBotMessage, ChatObject
from atguigu.domain.messages import UserMessage, ProcessResult, MessageType, FocusedObject


router = APIRouter(prefix="/api", tags=["api"])

@router.get("/hello")
async def hello():
    return {"message": "chat"}

@router.post("/chat",response_model=ChatResponse)
# def chat_endpoint(chat_request:ChatRequest , service:DialogueService = Depends(get_dialogue_service)):
async def chat_endpoint(chat_request:ChatRequest, service:DialogueServiceDep):
    # 1. 将接口数据模型 转换成 领域数据模型
    user_message : UserMessage = _build_user_message(chat_request)

    # 2. 注入service使用
    process_result : ProcessResult = await service.handle_dialogue(user_message)

    # 3. 将领域数据模型 转换成 接口数据模型
    chat_response = _build_chat_response(process_result)

    return chat_response



def _build_user_message(chat_request:ChatRequest) ->UserMessage:
    """
    转成 领域数据模型UserMessage
    :param chat_request:
    :return:
    """
    return UserMessage(
        sender_id=chat_request.sender_id,
        message_id=str(uuid.uuid4()),
        type= MessageType.TEXT  if chat_request.text is not None else MessageType.OBJECT ,
        text=chat_request.text,
        object=FocusedObject(
            id = chat_request.object.id,
            type = chat_request.object.type,
            title = chat_request.object.title,
            attributes = chat_request.object.attributes
        ),
    )

def _build_chat_response(process_result:ProcessResult) ->ChatResponse:
    """
    将领域数据模型 ProcessResult 转成 API（接口） 响应数据模型 ChatResponse
    :param user_message:
    :return:
    """
    return ChatResponse(
        sender_id=process_result.sender_id,
        message_id=process_result.message_id,
        # messages = [ChatBotMessage(**bot_message) for bot_message in process_result.messages if bot_message is not None]  解包的条件是 bot_message 是一个字典
        messages = [ChatBotMessage(text = bot_message.text,object= ChatObject(
            id = bot_message.object.id,
            type = bot_message.object.type,
            title = bot_message.object.title,
            attributes = bot_message.object.attributes
        ) if bot_message.object is not None else None ) for bot_message in process_result.messages if bot_message is not None]
    )
