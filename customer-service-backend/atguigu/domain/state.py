import time
import uuid
from typing import Any
from dataclasses import dataclass, field

from atguigu.domain.contexts import TaskContext, SystemContext
from atguigu.domain.messages import UserMessage, BotMessage, FocusedObject


#对话的轮次
@dataclass(slots=True)
class Turn:
    """
    对话的轮次
    """
    turn_id: str # 对话轮次标识
    user_message : UserMessage
    bot_message:list[BotMessage]


    def to_dict(self) ->dict[str, Any]:
        return {
            "turn_id": self.turn_id,
            "user_message": self.user_message.to_dict(),
            "bot_message": [bot_message.to_dict() for bot_message in self.botmessage]
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Turn":
        return cls(
            turn_id=data["turn_id"],
            user_message=UserMessage.from_dict(data["user_message"]),
            botmessage=[BotMessage.from_dict(bot_message) for bot_message in data["bot_message"]]
        )

# 会话：包含多个轮次对话 turns :list[Turn]
@dataclass(slots=True)
class Session:
    """
    会话：存货时间（1.会话超时[60]分钟，重新创建session 2.扩展：手动触发 session失效，重新创建新的session）
    """
    session_id: str # 会话标识
    started_at :float # session开启时间
    last_activity_at :float # session最后一次激活时间（超时判定）
    closed_at :float | None = None # session关闭时间 如果closed_at有值：session关了 没有值是None:代表session可以继续用
    turns :list[Turn] = field(default_factory=list)

    def to_dict(self) ->dict[str, Any]:
        return {
            "session_id": self.session_id,
            "started_at": self.started_at,
            "last_activity_at": self.last_activity_at,
            "closed_at": self.closed_at,
            "turns": [turn.to_dict() for turn in self.turns]
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Session":
        return cls(
            session_id=data["session_id"],
            started_at=data["started_at"],
            last_activity_at=data["last_activity_at"],
            closed_at=data["closed_at"],
            turns=[Turn.from_dict(turn) for turn in data.get("turns", [])]
        )


@dataclass(slots=True)
class DialogueState:
    """
    整个引擎操作的就是一个大对象DialogueState聚合根
    对话聚合根对象 (每一个用户都是一份独立的对话状态)

    DialogueState对象涉及到持久化（IO）

    """

    # 1.流程相关字段(当前业务流程 中断的业务流程  当前系统流程)
    # 2.卡片相关字段(focused_object)
    # 3.会话相关字段(sessions  current_session_id  pending_turn)

    sender_id: str # 用户ID

    active_task: TaskContext | None = None # 当前业务流程
    interrupted_active_tasks: list[TaskContext] = field(default_factory=list)# 中断的业务流程
    active_system_task: SystemContext | None = None # 当前系统流程

    focused_object: FocusedObject | None = None #卡片对象

    sessions: list[Session] = field(default_factory=list) # 会话列表
    current_session_id: str | None = None # 当前会话ID
    pending_turn: Turn | None = None # 等待的轮次

    #将DialogueState 转成字典对象
    def to_dict(self) ->dict[str, Any]:
        """
        将DialogueState 转成字典对象
        :return:
        """
        return {
            "sender_id": self.sender_id,

            "active_task": self.active_task.to_dict() if self.active_task else None,
            "interrupted_active_task": [task.to_dict() for task in self.interrupted_active_tasks],
            "active_system_task": self.active_system_task.to_dict() if self.active_system_task else None,

            "focused_object": self.focused_object.to_dict() if self.focused_object else None,

            "sessions": [session.to_dict() for session in self.sessions],

            "current_session_id": self.current_session_id,
            "pending_turn": self.pending_turn.to_dict() if self.pending_turn else None
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DialogueState":
        """
        将字典对象转成DialogueState
        :param data:
        :return:
        """
        return cls(
            sender_id=data["sender_id"],

            active_task=TaskContext.from_dict(data["active_task"]) if data["active_task"] else None,

            interrupted_active_tasks=[TaskContext.from_dict(task) for task in data["interrupted_active_tasks"]]if data.get("interrupted_active_tasks") else [],
            active_system_task=SystemContext.from_dict(data["active_system_task"]) if data["active_system_task"] else None,

            focused_object=FocusedObject.from_dict(data["focused_object"]) if data["focused_object"] else None,

            sessions=[Session.from_dict(session) for session in data["sessions"]] if data.get("sessions") else [],
            current_session_id=data.get("current_session_id"),
            pending_turn=Turn.from_dict(data["pending_turn"]) if data.get("pending_turn") else None
        )
    # ============================= 流程相关 =============================
    #开启并激活系统流程(任务)
    def start_active_system_task(self, system_context: SystemContext):
        """
        开启并激活系统流程(任务)
        :param system_context:
        :return:
        """
        self.active_system_task = system_context

    #结束正在激活的系统流程(任务)
    def end_activating_system_task(self):
        """
        结束正在激活的系统流程(任务)
        :return:
        """
        self.active_system_task = None

    #开启并激活业务流程(任务)
    def start_active_business_task(self, task_context: TaskContext) -> None:
        """
        开启并激活业务流程(任务)
        :param task_context:
        :return:
        """
        self.active_task = task_context

    #结束正在激活的业务流程(任务)
    def end_activating_business_task(self):
        """
        结束正在激活的业务流程(任务)
        :return:
        """
        self.active_task = None

    #结束正在运行的流程(清空业务流程和系统流程)
    def end_activating_task(self):
        """
        结束正在运行的流程(清空业务流程和系统流程)
        :return:
        """
        self.active_task = None
        self.active_system_task = None

    #中断正在运行的业务的流程
    def interrupted_activating_task(self):
        """
        中断正在运行的业务的流程
        :return:
        """
        self.interrupted_active_tasks.append(self.active_task)
        self.active_task = None

    #恢复中断的业务流程
    def resumed_interrupted_business_task(self, flow_id: str | None = None) -> bool:
        """
        恢复中断的业务流程
        :param flow_id:
        :return:
        """
        if not self.interrupted_active_tasks:
            return False

        if not flow_id:
            self.active_task = self.interrupted_active_tasks.pop()
            return True
        # 3 遍历 找指定中断的业务流程
        for i, interrupted_task in enumerate( self.interrupted_active_tasks):
            if interrupted_task.flow_id == flow_id:
                self.active_task = interrupted_task
                del self.interrupted_active_tasks[i]
                return True
        return False

    #获取当前正在运行的流程(业务流程、系统流程？)
    def current_activating_task(self):
        """
        获取当前正在运行的流程(业务流程、系统流程？)
        两个流程同时存在：优先返回系统流程
        :return:
        """
        return self.active_system_task or self.active_task

    # ============================= 槽位相关 =============================
    #设置槽位
    def set_slots(self, slots: dict[str, Any]):
        """
        设置槽位
        :param slots:
        :return:
        """
        if self.active_task is not None:
            self.active_task.slots.update(slots)

    #获取槽位值
    def get_slot(self, slot_name: str) ->Any:
        """
        根据槽位名读取槽位的值
        :param slot_name:
        :return:
        """
        return self.active_task.slots.get(slot_name)

    # ============================= 卡片相关 =============================

    def set_focused_object(self, focused_object: FocusedObject):
        self.focused_object = focused_object

    # ============================= session 会话相关 =============================
    def current_session(self) -> Session | None:
        """
        返回当前session对象
        :return:
        """
        for session in self.sessions:
            if session.session_id == self.current_session_id:
                return session
        return None
    def start_session(self):
        now = time.time()
        session = Session(session_id=str(uuid.uuid4()), started_at=now, last_activity_at=now)

        self.current_session_id = session.session_id

        self.sessions.append(session)

    def close_session(self):
        """
        关闭当前session
        :return:
        """
        if self.current_session() is not None:

            self.current_session().closed_at = time.time()

            self.current_session_id = None
    def reset_running_state_for_new_session(self):
        """
        重置当前会话的运行状态
        session超时(session超时时间是60min)
        :return:
        """
        #1清空任务相关的
        self.active_task = None
        self.interrupted_active_tasks = list()
        self.active_system_task = None

        #2 情况卡片
        self.focused_object = None

        #3 清空缓存区
        self.pending_turn = None

    # ============================= Turn （轮次） 相关 =============================

    def start_turn(self, user_message: UserMessage):
        """

        :return:
        """
        if self.current_session() is not None:
            turn = Turn(turn_id=str(uuid.uuid4()), user_message=user_message, bot_message=[])
            self.pending_turn = turn

    def commit_pending_turn(self):
        """
        提交缓冲区的内容
        :return:
        """
        if self.current_session() is not None and self.pending_turn is not None:
            self.current_session().turns.append(self.pending_turn)
            self.pending_turn = None


















