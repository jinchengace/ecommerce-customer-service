# -*- coding: utf-8 -*-
"""
@File    : loader.py
@Time    : 2026/11/15 18:54
@Author  : 赵金成
@Project : ecommerce-customer-service
@Desc    : 
"""
from pathlib import Path

def load_prompt_template(prompt_template_name: str) -> str:
    """
    根据模板引擎的名字
    :param prompt_template_name:
    :return:
    """
    file_path = Path(__file__).resolve().parents[0]/"jinja2"/f"{prompt_template_name}.jinja2"

    return file_path.read_text(encoding="utf-8")

if __name__ == '__main__':
    print(load_prompt_template("turn_plan"))
