# -*- coding: utf-8 -*-
"""在 qishuiTab 的 res/ui 下同步一份 panel.html（调试工程用）"""
from ascript_mcp import device as D

D.connect("192.168.1.6", 9096)
with open("qishui_tab/res/ui/panel.html", "rb") as f:
    data = f.read()
print(D.upload_file("qishuiDbg", "res/ui/panel.html", data))
print(D.run_project("qishuiDbg"))