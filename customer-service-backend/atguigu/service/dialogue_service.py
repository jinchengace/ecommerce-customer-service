from atguigu.domain.messages import UserMessage, ProcessResult
from atguigu.domain.state import DialogueState
from atguigu.engine.dialogue_engine import DialogueEngine
from atguigu.repository.dialogue_state_repository import DialogueRepository


class DialogueService:
    """
    处理对话服务类
    """
    def __init__(self,
                 repository: DialogueRepository,
                 engine:DialogueEngine
                 ):
        print(f"repository:{id(repository)}")
        print(f"repository:{id(engine)}")
        self.repository = repository
        self.engine = engine



    async def handle_dialogue(self,
                              user_message : UserMessage,
                              ) -> ProcessResult:
        """
        IO: 【读写数据：repository】/计算[engine]
        :param user_message:
        :return:
        """
        # 加载 -> 处理 -> 保存
        # 1. 从数据库中读取之前的DialogueState
        dialogue_state:DialogueState=await self.repository.load_dialogue_state(user_message.sender_id)

        # 2. 引擎层使用（修改DialogueState的状态）
        process_result:ProcessResult =await self.engine.hand_message(dialogue_state)

        # 3. 将修改后的DialogueState的状态 写入数据库
        await self.repository.save_dialogue_state(dialogue_state)

        return process_result



