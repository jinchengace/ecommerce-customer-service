from contextlib import asynccontextmanager

from fastapi import FastAPI

from atguigu.api.dependencies import init_dialogue_engine
from atguigu.api.router.chat_router import router as chat_router
from atguigu.infrastructure.database import init_db_engine, dispose_engine
from atguigu.infrastructure.http_client import init_http_client, dispose_http_client

app  =FastAPI(description="智能客服V1.0")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    在Web服务器应用启动的时候，会来调用，接着在处理路由之前把初始化的一些因袭都可以提前做好
    :param app:
    :return:
    """
    await init_db_engine()
    init_http_client()

    init_dialogue_engine()
    yield app # FASTAPI处理请求

    await dispose_engine()

    await dispose_http_client()


app.include_router(router=chat_router)

