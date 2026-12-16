from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate

from atguigu.domain.messages import UserMessage, BotMessage
from atguigu.domain.state import Turn
from atguigu.history.builder import ChatHistoryBuilder
from atguigu.infrastructure.llm import llm_client
from atguigu.knowledge.providers.base import KnowledgeProvider, KnowledgeChunk
from atguigu.prompts.loader import load_prompt_template


class KnowledgeProviderRegistry:
    def __init__(self,providers : list[KnowledgeProvider]) ->None:
        self._providers_by_id = { p.provider_id: p for  p in providers}


    def get(self, provider_id) -> KnowledgeProvider:
        return self._providers_by_id[provider_id]

    async def respond(
            self,
            user_message: UserMessage,
            recent_turns: list[Turn],
            chunks: list[KnowledgeChunk],
    ) -> list[BotMessage]:
        # 准备提示词上下文
        user_message = ChatHistoryBuilder.process_user_message(user_message)
        history = ChatHistoryBuilder.build(recent_turns)
        knowledge_content = "\n\n".join([chunk.content for chunk in chunks])

        # 构造chain
        prompt_text = load_prompt_template("knowledge_respond")
        prompt = PromptTemplate.from_template(
            prompt_text,
            template_format="jinja2"
        )
        chain = prompt | llm_client | StrOutputParser()

        # 运行chain
        response = await chain.ainvoke({
            "user_message": user_message,
            "history": history,
            "knowledge_content": knowledge_content,
        })

        return [BotMessage(text=response)]