# -*- coding: utf-8 -*-
"""
@File    : builder.py
@Time    : 2026/11/22 10:06
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
import importlib
import inspect
import pkgutil

from atguigu.task.action.base import Action
from atguigu.task.action.builtin.listener import ActionListener
from atguigu.task.action.builtin.response import ActionResponse
from atguigu.task.action.register import ActionRegister
from atguigu.task.action.runner import ActionRunner


def register_builtin_actions(action_runner:ActionRunner):
    """
    内置的两个Action注册到ActionRunner的注册中心
    :param action_runner:
    :return:
    """
    action_runner.registry.register(ActionResponse())
    action_runner.registry.register(ActionListener())

# 动态自动注册自定义 Action 的函数
def register_custom_actions(action_runner:ActionRunner):
    """
    动态自动注册自定义 Action 的函数
    :param action_runner:
    :return:
    """

    def register_custom_actions(action_runner: ActionRunner):
        """

        :param action_runner:
        :return:
        """
        # 1. 导入客户自定义 action 所在的包
        package = importlib.import_module("atguigu.task.action.customer")

        # 2. 遍历这个包下的所有子模块（不递归子包）
        for _, module_name, is_pkg in pkgutil.iter_modules(
                package.__path__, prefix=f"{package.__name__}."
        ):
            # 跳过子包，只处理普通 .py 模块
            if is_pkg:
                continue

            # 3. 导入每个模块
            module = importlib.import_module(module_name)

            # 4. 遍历模块里所有类
            for _, obj in inspect.getmembers(module, inspect.isclass):
                # 5. 只保留 Action 的子类，且排除 Action 本身
                if not issubclass(obj, Action) or obj is Action:
                    continue

                # 6. 只保留"定义在当前模块里"的类
                #    排除从其他模块 import 进来的类，避免重复注册
                if obj.__module__ != module.__name__:
                    continue

                # 7. 实例化并注册到 action_runner
                action_runner.registry.register(obj())

def build_action_runner() ->ActionRunner:
    action_runner = ActionRunner(ActionRegister())
    register_builtin_actions(action_runner)
    register_custom_actions(action_runner)
    return action_runner
