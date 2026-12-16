from typing import Annotated

from fastapi.params import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from atguigu.engine.builder import build_dialogue_engine
from atguigu.infrastructure import database
# from atguigu.infrastructure.database import  session_factory  有bug  session_factory() 为 None
from atguigu.service.dialogue_service import DialogueService
from atguigu.engine.dialogue_engine import DialogueEngine
from atguigu.repository.dialogue_state_repository import DialogueRepository




def get_engine():
    return DialogueEngine()

# Annotated:将类型以及类型的元数据绑定到一起
DialogueEngineDep = Annotated[DialogueEngine, Depends(get_engine)]

"""
导模块：模块的成员起初的时候没有初始值，而是一个默认值，且后续可能有人修改它。对于后续的使用者来说，就需要在自己的py模块中选择模块级别的导入
导入模块的成员：模块的成员起初的时候有初始值，且后续不会再被别人修改。接下来使用者来说，只需要在自己的py模块中选择模块成员级别的导入
"""

dialogue_engine : DialogueEngine | None = None
def init_dialogue_engine():
    global dialogue_engine
    dialogue_engine = build_dialogue_engine()

def get_engine():
    return dialogue_engine

DialogueEngineDep = Annotated[DialogueEngine, Depends(get_engine)]


async def get_session():
    async with database.session_factory() as session:
        yield session # FASTAPI 处理完请求  自动进入到该位置

RepositorySessionDep = Annotated[AsyncSession, Depends(get_session)]

def get_repository(session:RepositorySessionDep):
    return DialogueRepository(session=session)

DialogueRepositoryDep = Annotated[DialogueRepository, Depends(get_repository)]

def get_dialogue_service(engine=DialogueEngineDep,
                         repository=DialogueRepositoryDep):
    return DialogueService(
        repository= repository,
        engine=engine
    )

DialogueServiceDep = Annotated[DialogueService, Depends(get_dialogue_service)]
