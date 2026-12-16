import time

from atguigu.chitchat.handler import ChitchatHandler
from atguigu.clarify.responder import ClarifyResponser
from atguigu.domain.messages import ProcessResult, BotMessage, FocusedObject, UserMessage, MessageType
from atguigu.domain.state import DialogueState
from atguigu.knowledge.handler import KnowledgeHandler
from atguigu.plan.turn_plan import TurnPlan, ClarifyReason
from atguigu.plan.turn_planner import TurnPlanner
from atguigu.plan.validator import TurnPlanValidator
from atguigu.task.command.commands import Command, SetSlotsCommand
from atguigu.task.flow.flows import FlowsList
from atguigu.task.flow.steps import CollectFlowStep
from atguigu.task.handler import TaskHandler
from atguigu.knowledge.intents import KnowledgeIntent


class DialogueEngine:
    """
    对话引擎（调用大模型、推进流程...）
    """
    def __init__(self,
                 turn_planner :TurnPlanner,
                 task_handler:TaskHandler,
                 knowledge_handler:KnowledgeHandler,
                 chitchat_handler:ChitchatHandler,
                 clarify_responder : ClarifyResponser,
                 turn_plan_validator: TurnPlanValidator,

                 ):
        self.turn_planner = turn_planner
        self.task_handler = task_handler
        self.knowledge_handler = knowledge_handler
        self.chichat_handler = chitchat_handler
        self.clarify_responder = clarify_responder
        self.turn_plan_validator = turn_plan_validator


    async def process_message(self, state: DialogueState, user_message: UserMessage) -> ProcessResult:

        return ProcessResult(
            sender_id=user_message.sender_id,
            message_id=user_message.message_id,
            messages=[BotMessage(text="（占位回复）我已经收到你的消息了。")],
        )


    async def hand_message(self,
                           user_message: UserMessage,
                           state:DialogueState
                           ) ->ProcessResult:

        """
        引擎处理消息
        :param dialogue_state:
        :return:
        """
        # 1.准备session对象
        self._prepare_session(state)
        # 2.创建turn
        self._begin_turn(user_message,state)
        #3.判断消息类型
        if user_message.type is MessageType.TEXT:
            bot_msgs = await self._hand_text_msg(
                                                    user_message,
                                                    state=state,
                                                    flow_list=self.task_handler.flow_list,
                                                    intents=self.knowledge_handler.knowledge_intents)
        # 消息对象类型
        else:
            # 不会调用llm，去路由对应的轨道接收卡片内容，处理卡片内容
            # state.focused_object =user_message.object
            self._hand_obj_msg()
            state.set_focused_object(user_message.object)
            bot_msgs = self._hand_obj_msg(user_message.object,state,self.task_handler.flow_list)


        # 4.把本来回复填进 pending_turn
        state.pending_turn.bot_message=bot_msgs
        # 5.提交：turn进入session历史
        state.commit_pending_turn()

        return ProcessResult(sender_id=user_message.sender_id,message_id='111',message=bot_msgs)

    # 1.准备session对象
    def _prepare_session(self,state:DialogueState):
        # 1获取当前session
        current_session = state.current_session()

        #2. 当前session是否存在
        if current_session is None:
            state.start_session()
            return

        #3.当前session存在
        now = time.time()
        if now - current_session.last_activity_at > 60 *60:
            #关闭过期的session
            state.close_session()
            #重置过期信息
            state.reset_running_state_for_new_session()
            #创建新的session
            state.start_session()
        else:
            current_session.last_activity_at = now

        return

    # 2.开始对话 turn
    def _begin_turn(self,
                    user_message: UserMessage,
                    state:DialogueState):
        state.start_turn(user_message)

    # 3.处理文本消息
    async def _hand_text_msg(self,
                             user_message: UserMessage,
                             *,
                             state: DialogueState,
                             flow_list: FlowsList,
                             intents: dict[str, KnowledgeIntent]
                             ) -> list[BotMessage]:
        """
        1. 调用大语言模型，目的：TurnPlanner根据任务路由对应的轨道（ 业务任务轨道 知识查询任务轨道 闲聊任务轨道 ）
        2. TurnPlanValidator 校验器校验大语言模型结果的‘封装对象’
           2.1 校验失败 --- ClarifyResponder 意图澄清器做意图澄清 -- 内部自己产生了消息
           2.2 校验成功 --- 根据对应的任务轨道，处理该轨道的逻辑（各自轨道的处理器：TaskHandler/KnowledgeHandler/chitChatHandler) ---内部产生机器人消息
        3. 提交turn
        4. 内部机器人的消息返回
        :param user_message:
        :param state:
        :param flow_list:
        :return:
        调用LLM（给LLM什么数据 获取什么的数据） prompt 的提示词 --->程序自己根据业务定义的
        """
        # 调用大语言模型
        turn_plan = await self.turn_planner.predict(
            user_message,
            state=state,
            flow_list=flow_list,
            intents=intents
        )

        # 2 利用校验器校验
        validation = self.turn_plan_validator.validate(turn_plan, state,intents,flow_list)

        if not validation.valid:
            # 调用意图澄清器
            clarified_message = await self.clarify_responder.respond(validation.reason,state)
            return [clarified_message]

        # 对应轨道的处理器处理
        if turn_plan.task is not None:
            return await self.task_handler.hand(state, turn_plan.task.commands)
        elif turn_plan.knowledge is not None:
            return await self.knowledge_handler.hand(state, turn_plan.knowledge.intents)
        else:
            return await self.chitchat_handler.hand(state)




    async def _hand_obj_msg(self,obj_msg:FocusedObject,state:DialogueState,flow_list:FlowsList) ->list[BotMessage]:
        """
        能够将卡片的对象消息填入到槽位中去 --->  能够构建SetSlotsCommand
        1. 可以构建SetSlotsCommand（流程缺该槽位，正好点击卡片补充上） ---继续推进修车的后续step步骤，
        （ TaskHandler.hand(commands=[command])
            1.1 解析四种Command
            1.2利用流程推进去推进系统流程、业务流程  ）
        2. 不能构建SetSlotsCommand（流程缺少该槽位，点击卡片） ---继续推进流程的当前step步骤（TaskHandler.hand(commands=[])）
        3. 不用构建SetSlotsCommand（没有流程，点击卡片） --- 让意图澄清器撑起到底点击这个对象，你想干啥
        :param message:
        :param state:
        :return:
        """
        # 1.解析对象成为 SetSlotsCommand
        command  = self._resolve_objet_commands(obj_message=obj_msg,state=state,flows = flow_list)

        # 场景 A：对象能填当前槽位  -> 转成命令  -> 继续推进流程
        # 2. 判断command存在
        if command :
            return  await self.task_handler.hand(state,commands=[command])

        # 没有匹配到slot 如果用户正在一个流程中，不打断，让流程继续
        # 3. command 不存在， 判断流程是否存在
        # 3.1 流程如果存在,继续处理流程的当前step
        if state.active_task is not None:
            # 场景 C：在流程里但槽不匹配 -> 不打断，空命令让流程继续
            return await self.task_handler.hand(state, commands=[])

        # 场景 B：没有流程 ->澄清
        # 3.2 流程(当前活跃任务)如果不存在,调用意图澄清器（追问到底点击这个对象，你想干啥））
        return await self.clarify_responder.respond(reason=ClarifyReason.MISSING_FOCUSED_OBJECT, state=state)

    def turn_plan_validator(self,
                            turn_plan: TurnPlan,
                            state: DialogueState,
                            knowledge_intents):
        pass


    def _resolve_objet_commands(self, obj_message: FocusedObject, state: DialogueState, flows: FlowsList) ->Command | None:
        """
        卡片类型是订单 ： SetSlotsCommand(slots={"order_number":obj_message.id})
        卡片类型是产品 ： SetSlotsCommand(slots={"product_id":obj_message.id})
        :param obj_message:
        :param state:
        :param flows:
        :return:
        """

        # 1. 判断卡片的类别  订单 还是 产品

        if  obj_message.type == "order":
            if self._try_build_slots_command(state, flows, "order_number"):
                return  SetSlotsCommand(command="start_flow",slots={"order_number":obj_message.id})
            return None
        if obj_message.type == "product":
            if self._try_build_slots_command(state, flows, "product_id"):
                return  SetSlotsCommand(command="start_flow",slots={"product_id":obj_message.id})
            return None
    # 尝试构建“槽位命令”：把当前对话中收集到的槽位（slots）参数，组装成一条可执行的命令/指令；如果条件不满足或参数不全，则构建失败。
    def _try_build_slots_command(self,
                                 state: DialogueState,
                                 flows: FlowsList,
                                 slot_name: str) -> bool:
        # 1. 判断当前是否有业务流程
        activated_task = state.active_task
        if activated_task is None:
            return False

        # 2. 判断当前业务流程Flow(防御性代码：95）
        flow = flows.get(activated_task.flow_id)
        if flow is None:
            return False

        # 3. 判断槽位是否已经填写过了。（幂等性校验） -- 防御代码
        if activated_task.slots.get(slot_name) is not None:
            return False

        # 4. 判断你点击的卡片是不是当前step正在收集的槽位 （当前真正收集的槽位时 refund_reason, 点击了卡片）
        for step in flow.steps:
            if isinstance(step, CollectFlowStep) and step.slot_name == slot_name:
                return True


















