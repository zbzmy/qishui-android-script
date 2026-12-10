# -*- coding: utf-8 -*-
"""本机脚本共用配置。

平板地址可用环境变量覆盖，不用再改一堆文件：
    set QISHUI_IP=192.168.1.6
    set QISHUI_PORT=9096
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

IP = os.environ.get("QISHUI_IP", "192.168.1.6")
PORT = int(os.environ.get("QISHUI_PORT", "9096"))

# 截图统一放这里
SHOT_DIR = os.path.join(BASE_DIR, "docs", "screenshots")


def shot_path(name):
    """返回 docs/screenshots/<name>，并确保目录存在"""
    os.makedirs(SHOT_DIR, exist_ok=True)
    return os.path.join(SHOT_DIR, name)
