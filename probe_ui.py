# -*- coding: utf-8 -*-
"""在设备上逐条验证 UI 相关 import 是否可用"""
from ascript_mcp import device as D

from config import IP, PORT

D.connect(IP, PORT)

CASES = [
    "from ascript.android.ui import WebWindow\n_result='ok WebWindow'",
    "from ascript.android.system import R\n_result='ok R'",
    "from ascript.android.system import KeyValue\n_result='ok KeyValue'",
    "from ascript.android.system import R\n_result=str(R.ui('panel.html'))",
    "from ascript.android.ui import Dialog\n_result='ok Dialog'",
]

for code in CASES:
    try:
        r = D.eval_python(code)
        print(repr(code)[:60], "=>", r)
    except Exception as e:
        print(repr(code)[:60], "ERR", e)