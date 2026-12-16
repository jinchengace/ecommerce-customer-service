# -*- coding: utf-8 -*-
"""
@File    : builder.py
@Time    : 2026/11/15 19:22
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from atguigu.domain.messages import UserMessage, MessageType, FocusedObject, BotMessage
from atguigu.domain.state import Turn


class ChatHistoryBuilder:

    @staticmethod
    def build(turns:list[Turn]):
        """
        构建历史对话：
        Q：
        A：
        Q：
        A：
        :param turn:
        :return:
        """
        chat_messages = []
        for turn in turns:
            user_message =turn.user_message
            user_msg_str =ChatHistoryBuilder.process_user_message(user_message)
            chat_messages.append(f"USER:{user_msg_str}")

            # 接着处理机器人回复消息

            bot_messages =turn.bot_messages
            for bot_message in bot_messages:
                bot_msg_str =ChatHistoryBuilder._process_bot_message(bot_message)
                chat_messages.append(f"BOT:{bot_msg_str}")

        return "\n".join(chat_messages)

    # 处理用户消息
    @staticmethod
    def process_user_message(user_message:UserMessage) ->str:
        if  user_message.type is MessageType.TEXT:
            return ChatHistoryBuilder._render_text_msg(user_message.text)

        return ChatHistoryBuilder._render_obj_msg(user_message.object)

    # 处理机器人回复消息
    @staticmethod
    def _process_bot_message(bot_message: BotMessage) -> str:
        if bot_message.text:
            return ChatHistoryBuilder._render_text_msg(bot_message.text)

        return ChatHistoryBuilder._render_obj_msg(bot_message.object)

    #呈现文本消息
    @staticmethod
    def _render_text_msg(text:str) ->str:
        return text.strip()

    #呈现对象消息
    @staticmethod
    def _render_obj_msg(object:FocusedObject) ->str:
        label = "订单" if  object.type == "order" else "商品"
        id =object.id
        title = object.title
        attributes_str=" ".join(f"{key}:{value}" for key, value in object.attributes.items())
        return f" [id = {id} label = {label} title = {title} attributes = {attributes_str}]"



















