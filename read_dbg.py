# -*- coding: utf-8 -*-
import sys

from ascript_mcp import device as D

D.connect("192.168.1.6", 9096)
CODE = ("import os\np='/storage/emulated/0/qishui_dbg.log'\n"
        "_result=open(p,encoding='utf-8').read()[-2500:] if os.path.exists(p) else 'NO LOG'\n")
print(D.eval_python(CODE))
print("runtime:", D.get_device_status().get("runtime"))
print("battery:", D.get_device_status().get("battery"))