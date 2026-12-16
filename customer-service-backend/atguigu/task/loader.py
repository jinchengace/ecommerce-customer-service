# -*- coding: utf-8 -*-
"""
@File    : loader.py
@Time    : 2026/11/12 15:32
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from pathlib import Path
from typing import Any, List, Dict

import yaml

from atguigu.task.flow.flows import FlowsList, Flow, FlowSlot
from atguigu.task.flow.steps import FlowStep, CollectFlowStep


class FlowLoader:

    def load_many_yaml(self, paths: list[str | Path]) -> FlowsList:

        flows: list[Flow] = []
        slots: dict[str, FlowSlot] = {}
        for path in paths:
            loaded= self.load_yaml(path)
            flows.extend(loaded.flows)
            slots.update(loaded.slots)
        return FlowsList(flows=flows, slots=slots)

    def load_yaml(self, path:  Path) -> FlowsList:
        with open(path, 'r', encoding='utf-8') as f:
            dict_data = yaml.safe_load(f)

        # 2. 加载slots
        loaded_slots: dict[str, FlowSlot] = self.load_slots(dict_data.get('slots', {}))

        # 3. 加载flows
        loaded_flows: list[Flow] = self.load_flows(dict_data.get('flows', {}), loaded_slots)

        return FlowsList(slots=loaded_slots, flows=loaded_flows)



    def load_flows(self, flows: dict[str, Any], loaded_slots: dict[str, FlowSlot]) -> list[Flow]:
        """
        加载yaml中的flows
        :param flows:
        :param loaded_slots:
        :return:
        """
        loaded_flows: list[Flow] = []

        for flow_id,flow_dict in flows.items():
            steps:list[FlowStep] = [FlowStep.from_dict(step_dict) for step_dict in flow_dict.get('steps', [])]
            loaded_flows.append(
                Flow(
                    flow_id = flow_id,
                    flow_name=flow_dict.get('flow_name', ''),
                    description=flow_dict.get('description'),
                    steps = steps,
                    slots = self._load_flow_slot(steps, loaded_slots)
                )
            )

        return loaded_flows

    # 加载流程用到的槽位 去重
    def _load_flow_slot(self, steps: list[FlowStep], loaded_slots: dict[str, FlowSlot]) -> dict[str, FlowSlot]:

        flow_slots: dict[str, FlowSlot] = {}
        for step in steps:
            if not isinstance(step, CollectFlowStep):
                continue

            flow_slot_name=step.slot_name

            slot_definition = loaded_slots.get(flow_slot_name)

            if slot_definition is not None:
                flow_slots[flow_slot_name] = slot_definition

        return  flow_slots


if __name__ == '__main__':
    yaml_path = Path(__file__).resolve().parents[2] / "flow_config" / "system_flows.yml"

    flow_loader = FlowLoader()

    flow_loader.load_yaml(path=yaml_path)















