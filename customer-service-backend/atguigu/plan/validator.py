from atguigu.domain.state import DialogueState
from atguigu.knowledge.intents import KnowledgeIntent
from atguigu.plan.turn_plan import TurnPlan, ClarifyReason, TurnPlanValidationResult
from atguigu.task.command.commands import SetSlotsCommand,StartedFlowCommand, CancelFlowCommand, ResumedFlowCommand
from atguigu.task.flow.flows import FlowsList


class TurnPlanValidator:
    def validate(
            self,
            turn_plan: TurnPlan,
            state: DialogueState,
            knowledge_intents: dict[str,KnowledgeIntent],
            flow_list:FlowsList
                 ) -> TurnPlanValidationResult:
        """
        分期两大校验类型
        校验外层轨道数【一条轨道没命中、命中了多条轨道】
        校验内层轨道约束【校验业务轨道、知识检索轨道】闲聊轨道不校验
        :param turn_plan:
        :param state:
        :param flows:
        :return:
        """
        # 1. 获取turn_plan 中的轨道数
        selected_tracks = turn_plan.activated_tracks()

        # 2. 检验轨道是否命中
        if not selected_tracks:
            return  self.reject(reason=ClarifyReason.MISSING_TRACK)

        # 3.校验轨道是否命中了多条
        if len(selected_tracks) > 1:
            return  self.reject(reason=ClarifyReason.MULTIPLE_TRACKS)

        # 4. 校验唯一的那一条轨道
        selected_track = selected_tracks[0]

        # 4.1 校验任务轨道
        if selected_track == "task":
            return self._validate_task_track(turn_plan, flow_list)

        # 4.2 校验知识轨道
        elif selected_track == "knowledge":
            return self._validate_knowledge_track(turn_plan, state, knowledge_intents)

        return TurnPlanValidationResult(valid=True)

    def reject(self,reason:ClarifyReason) -> TurnPlanValidationResult:
        return TurnPlanValidationResult(valid=False, reason=reason)

    def _validate_task_track(self,
                             turn_plan: TurnPlan,
                             flow_list: FlowsList) -> TurnPlanValidationResult:
        """
           四重校验（ToDo 众多的校验 --> 扩展点）
           1. 校验commands是否存在
           2. 校验commands中各个command的类型（白名单机制）
           3. 校验是否存在多个StartedFlowCommand（开启多个业务流程）
           4. 校验业务流程是否存在（根据流程ID 找流程）
           :param turn_plan:
           :param flow_list:
           :return:

        """
        # 1. 校验commands是否存在
        # task_track  = turn_plan.task
        # assert turn_plan.task is not None, "task track cannot be None"
        task_track = turn_plan.task

        if not turn_plan.task.commands :
            return self.reject(reason=ClarifyReason.MISSING_TASK_COMMANDS)

        #2.校验commands中各个command的类型（白名单机制）
        allowed_command = (StartedFlowCommand, CancelFlowCommand, ResumedFlowCommand, SetSlotsCommand)
        if not  all(isinstance(command, allowed_command) for command in task_track.commands):
            return self.reject(reason=ClarifyReason.INVALID_TASK_COMMANDS)

        # 3. 校验是否存在多个StartedFlowCommand（开启多个业务流程）
        started_flow_cmd = [start_cmd for start_cmd in task_track.commands if isinstance(start_cmd, StartedFlowCommand)]
        if len(started_flow_cmd) > 1:
            return self.reject(reason=ClarifyReason.MULTIPLE_TASK_FLOWS)

        # 4. 4.1有且只有一个StartedFlowCommand
        #    4.2 一个都没有（单独给一个SetSlowsCommand/ResumedFlowCommand/CancelFlowCommand）
        if started_flow_cmd:
            flow_id = started_flow_cmd[0].flow
            flow = flow_list.get_flow_by_id(flow_id)
            if flow is None:
                return self.reject(reason=ClarifyReason.UNKNOWN_TASK_FLOW)

        """
        如果你仔细盘这段逻辑，会发现它虽然能跑，但存在两个可以优化的“防御性漏洞”（面试官如果问起“你的校验器完备吗”，你可以抛出这两点）：

漏洞 1：ResumedFlowCommand 的流程校验被遗漏了
如果 LLM 生成的命令是恢复某个中断的流程：{"command": "resume_flow", "flow": "fake_flow"}。按照现在的代码，started_flow_cmd 为空，它会被直接放行。直到传给 task_handler 去执行时，可能才会报错。更好的做法是：把 ResumedFlowCommand 里的 flow 也拿出来，去 flow_list 里校验一下。

漏洞 2：缺少与 state 的联动校验
注意，这个校验方法的入参只有 turn_plan 和 flow_list，没有传 state 进来。

如果用户当前没有任何活跃任务，但 LLM 瞎发了一个 {"command": "set_slots", "slots": {"order_no": "123"}}。

因为没有活跃任务，这个槽位填给谁？系统底层可能直接崩了。

严谨的做法是：在 4.2 的分支里，判断一下 state.active_task 是否为空。如果当前没任务却要求填槽/取消，应该 reject 并要求澄清。
        """

        return TurnPlanValidationResult(valid=True)

    def _validate_knowledge_track(self,
                                 turn_plan: TurnPlan,
                                  state:DialogueState,
                                 intents:dict[str,KnowledgeIntent]) -> TurnPlanValidationResult:
        """
        校验规则：LLM输出的知识意图intents:["product_info","order_info"]是否是知识意图表中的(商品信息查询或者订单信息查询。)
        -- FAQ  RAG  api
        :param state:
        :param intents:
        :return:
        """
        # knowledge_plan = turn_plan.knowledge
        #
        # if not knowledge_plan.intents:
        #     return self.reject(reason=ClarifyReason.MISSING_KNOWLEDGE_INTENT)
        #
        # focused_object = state.focused_object
        # for intent in knowledge_plan.intents:
        #     intent_meta = intents[intent]
        #     required_object = intent_meta.requires_object
        #
        #     # 1. 如果这个意图不需要具体对象（比如问运费、通用政策），直接跳过，继续看下一个意图
        #     if required_object is None:
        #         continue
        #
        #     # 2. 如果这个意图需要对象，但当前上下文没有对象
        #     if focused_object is None:
        #         return self.reject(reason=ClarifyReason.MISSING_FOCUSED_OBJECT)
        #
        #     # 3. 如果当前有对象，但对象类型对不上（比如要查订单，上下文却聚焦在商品上）
        #     if focused_object.type != required_object:
        #         return self.reject(reason=ClarifyReason.MISSING_FOCUSED_OBJECT)

        return TurnPlanValidationResult(valid=True)




