# -*- coding: utf-8 -*-
"""读设备上的错误日志，看看 UI 版为什么退出"""
from ascript_mcp import device as D

from config import IP, PORT

D.connect(IP, PORT)

CODE = ("import os\np='/storage/emulated/0/qishui_tab_err.log'\n"
        "_result=open(p,encoding='utf-8').read()[-3000:] if os.path.exists(p) else 'NO ERR LOG'\n")
print(D.eval_python(CODE))
print("running:", D.get_device_status().get("runtime"))