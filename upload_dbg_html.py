# -*- coding: utf-8 -*-
"""在 qishuiTab 的 res/ui 下同步一份 panel.html（调试工程用）"""
from ascript_mcp import device as D

from config import IP, PORT

D.connect(IP, PORT)
with open("qishui_tab/res/ui/panel.html", "rb") as f:
    data = f.read()
print(D.upload_file("qishuiDbg", "res/ui/panel.html", data))
print(D.run_project("qishuiDbg"))