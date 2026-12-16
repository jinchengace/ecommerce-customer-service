import json

from sqlalchemy import select, insert

from atguigu.domain.state import DialogueState
from atguigu.models.state_record import DialogueStateRecord
from sqlalchemy.ext.asyncio import AsyncSession

class DialogueRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def load_dialogue_state(self, sender_id: str) -> DialogueState:
        """
        根据sender_id 查询用户的对话状态
        :param sender_id:
        :return:
        """
        #定义查询的sql
        stmt = select(DialogueStateRecord).where(DialogueStateRecord.sender_id == sender_id)

        # 执行sql
        cursor = await self.session.execute(stmt)

        #获取结果
        result = cursor.scalar_one_or_none()
        if result :
            return DialogueState.from_dict(json.loads(result.state_json))

        return DialogueState(sender_id=sender_id)


    async def save_dialogue_state(self, dialogue_state: DialogueState) -> bool:
        """
        json.dump -->序列 dump
        json.loads -->反序列化 load
        :param dialogue_state:
        :return:
        新增及修改
        sender_id 不存在，则新增
        sender_id 存在，则修改state_json的数据
        """

        # 1.序列化
        dialogue_str = json.dumps(dialogue_state.to_dict(), ensure_ascii=False)

        #2.定义SQL
        insert_stmt = insert(DialogueStateRecord).values(
            sender_id = dialogue_state.sender_id,state_json = dialogue_str
        )

        #SQL语句升级：insert语句升级到update语句 条件重复的key[主键]
        upsert_stmt = insert_stmt.on_duplicate_key_update(state_json=insert_stmt.inserted.state_json)

        #执行SQL
        await self.session.execute(upsert_stmt)

        await  self.session.commit()


