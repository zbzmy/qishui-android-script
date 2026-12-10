# -*- coding: utf-8 -*-
import json
from ascript_mcp import device as D

from config import IP, PORT

D.connect(IP, PORT)

CODES = {
    "list": "import os\np='/storage/emulated/0/airscript/model/qishuiTab'\n"
            "_result=json.dumps({d: os.listdir(os.path.join(p,d)) for d in os.listdir(p)})\n",
    "resdir": "import os\np='/storage/emulated/0/airscript/model/qishuiTab/res/ui'\n"
              "_result=str(os.path.exists(os.path.join(p,'panel.html')))+' '+str(os.listdir(p))\n",
    "Rroot": "from ascript.android.system import R\n_result=str(R.root())\n",
    "Rres": "from ascript.android.system import R\n_result=str(R.res())\n",
    "Rui": "from ascript.android.system import R\n_result=str(R.ui())\n",
}
for k, code in CODES.items():
    try:
        print(k, "=>", D.eval_python(code))
    except Exception as e:
        print(k, "ERR", e)