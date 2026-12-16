# -*- coding: utf-8 -*-
"""
@File    : command.py
@Time    : 2026/11/15 17:28
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from dataclasses import dataclass
from typing import Any


@dataclass
class Command:
    command: str

    @classmethod
    def from_dict(cls, command_data: dict[str, Any]) -> "Command":
        command_type = command_data['command']
        clz = COMMAND_TO_CLASS.get(command_type)
        return clz(**command_data)

@dataclass
class StartedFlowCommand(Command):
    flow: str #开启的业务流程ID


@dataclass
class ResumedFlowCommand(Command):
    flow: str #恢复的业务流程ID


@dataclass
class CancelFlowCommand(Command):
    pass


@dataclass
class SetSlotsCommand(Command):
    slots: dict[str, Any]

COMMAND_TO_CLASS :dict[str,type[Command]]= {
    "start_flow": StartedFlowCommand,
    "resum_flow": ResumedFlowCommand,
    "cancel_flow": CancelFlowCommand,
    "set_slots": SetSlotsCommand,
}

if __name__ == '__main__':
    start_command_data = {"command": "start_flow", "flow": "refund_request"}
    set_slots_command_data = {"command": "set_slots", "slots": {"order_number": "A10001"}}

    start_command = Command.from_dict(start_command_data) #
    print(start_command) #StartedFlowCommand(command='start_flow', flow='refund_request')

    set_slots_command = Command.from_dict(set_slots_command_data)
    print(set_slots_command) #SetSlotsCommand(command='set_slots', slots={'order_number': 'A10001'})
