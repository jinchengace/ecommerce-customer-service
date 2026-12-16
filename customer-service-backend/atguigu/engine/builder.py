from pathlib import Path

from atguigu import chitchat
from atguigu.chitchat.handler import ChitchatHandler
from atguigu.chitchat.responder import ChitChatResponder
from atguigu.clarify.responder import ClarifyResponser

from atguigu.engine.dialogue_engine import DialogueEngine
from atguigu.knowledge.handler import KnowledgeHandler
from atguigu.knowledge.intents import KNOWLEDGE_INTENTS
from atguigu.knowledge.providers.knowledge import ProductAPIProvider, OrderAPIProvider, FAQProvider, RAGProvider
from atguigu.knowledge.providers.registry import KnowledgeProviderRegistry
from atguigu.knowledge.responder import KnowledgeResponder
from atguigu.plan.turn_planner import TurnPlanner
from atguigu.task.action.builder import build_action_runner
from atguigu.task.command.processor import CommandProcessor
from atguigu.task.flow.executor import FlowExecutor
from atguigu.task.handler import TaskHandler
from atguigu.task.loader import FlowLoader
from atguigu.plan.validator import TurnPlanValidator




PROJECT_ROOT_DIR = Path(__file__).resolve().parents[3]
FLOW_CONFIG_DIR = PROJECT_ROOT_DIR / "flow_config"
FLOW_CONFIG_FILE = ["system_flows.yaml", "user_flows.yaml"]

def build_dialogue_engine():
    flow_list = FlowLoader().load_many_yaml(
        [FLOW_CONFIG_DIR/file for file in FLOW_CONFIG_DIR.iterdir() if file.suffix == '.yaml']
    )
    planner = TurnPlanner()
    task_handler = TaskHandler(flow_list=flow_list,
                               command_processor=CommandProcessor(),
                               executor=FlowExecutor(),
                               action_runner=build_action_runner()
                               )


    action_runner = build_action_runner()
    turn_plan_validator = TurnPlanValidator()
    knowledge_handler = KnowledgeHandler(
        knowledge_intents=KNOWLEDGE_INTENTS,
        knowledge_register=KnowledgeProviderRegistry(providers=[
            ProductAPIProvider(),
            OrderAPIProvider(),
            FAQProvider(),
            RAGProvider()
        ]),
        knowledge_responder=KnowledgeResponder()
    )
    chitchat_handler = ChitchatHandler(chitchat_responder=ChitChatResponder())
    clarify_responder = ClarifyResponser()

    return DialogueEngine(
        turn_planner = planner,
        task_handler=task_handler,
        chitchat_handler=chitchat_handler,
        knowledge_handler=knowledge_handler,
        turn_plan_validator=turn_plan_validator,
        clarify_responder=clarify_responder,

    )

