# -*- coding: utf-8 -*-
"""测试 mode(3) 悬浮窗：切桌面 / 切回汽水音乐后是否还在"""
import time
import traceback

LOG = "/storage/emulated/0/qishui_dbg.log"


def w(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))


w("=" * 20)
w("mode3 start")
try:
    import ascript.android.system as sysmod
    from ascript.android import action
    from ascript.android.system import Device, R
    from ascript.android.ui import WebWindow

    Device.wake_up()
    Device.keep_screen_on()
    w("wake ok")

    win = WebWindow(R.ui("panel.html"))
    win.mode(3)
    win.size("92vw", "9vh")
    win.gravity(80 | 1, 0, 24)
    win.dim_amount(0)
    win.background("#00000000")
    win.show(wait=False)
    w("shown mode3")

    for i in range(1, 5):
        win.call("setState({running:true,success:%d,status:'mode3 测试',tip:'第 %d 秒'})" % (i, i * 5))
        time.sleep(5)

    w("press home")
    action.Key.home()
    time.sleep(4)
    win.call("setState({running:true,success:9,status:'回桌面后',tip:'窗口还在吗'})")
    time.sleep(6)

    w("open qishui")
    sysmod.system.open("com.luna.music")
    time.sleep(6)
    win.call("setState({running:true,success:11,status:'切回汽水',tip:'窗口还在吗'})")
    time.sleep(10)
    w("done")
except Exception:
    w(traceback.format_exc())