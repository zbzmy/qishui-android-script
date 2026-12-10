# -*- coding: utf-8 -*-
"""本机模拟器：伪造 ascript.* 与 ascript_mcp.device，离线跑通脚本逻辑。

不连接真实平板，用状态机模拟「主界面 → 广告倒计时 → 领取弹窗 → 回到主界面」。
"""
import re
import sys
import types
import time as _real_time


class FakeTime(object):
    """可控时钟：sleep 只推进虚拟时间，让超时逻辑瞬间跑完"""

    def __init__(self):
        self.t = 1000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += float(s)

    def strftime(self, fmt):
        return _real_time.strftime(fmt, _real_time.localtime())


class Sim(object):
    def __init__(self, w=1840, h=2800):
        self.W, self.H = w, h
        self.fg = ""
        self.phase = "main"          # main / ad / popup / used_up
        self.claims = 0
        self.target_claims = 3
        self.ad_polls = 0
        self.ad_forever = False
        self.ad_silent = False       # True: 广告页完全没渲染出文字（宽限期场景）
        self.jump_after_claim = 0    # >0: 第 N 次领取后模拟误触跳出
        self.jumped_once = False
        self.clicks = []
        self.keys = []
        self.sleeps = 0

    # ---------- 画面内容 ----------
    def texts(self):
        W, H = self.W, self.H
        if self.phase == "ad":
            if self.ad_silent:
                return []
            if self.ad_forever or self.ad_polls < 1:
                return [("45秒后可领取奖励", int(W * 0.88), int(H * 0.04))]
            return [("领取成功", int(W * 0.88), int(H * 0.04))]
        if self.phase == "popup":
            return [("领取奖励", int(W * 0.5), int(H * 0.5))]
        if self.phase == "used_up":
            return [("今日奖励已领完", int(W * 0.5), int(H * 0.5))]
        # main
        rows = [("免 30天", int(W * 0.89), int(H * 0.043))]
        if self.claims >= self.target_claims:
            rows.append(("今日奖励已领完", int(W * 0.5), int(H * 0.5)))
        return rows

    def find(self, pattern, rect=None):
        for text, x, y in self.texts():
            if not re.search(pattern, text):
                continue
            if rect:
                x1, y1, x2, y2 = rect
                if not (x1 <= x <= x2 and y1 <= y <= y2):
                    continue
            return {"center_x": x, "center_y": y, "text": text}
        return None

    # ---------- 动作 ----------
    def click(self, x, y):
        self.clicks.append((x, y))
        if self.phase == "main":
            self.phase = "ad"
            self.ad_polls = 0
        elif self.phase == "ad":
            self.phase = "popup"
        elif self.phase == "popup":
            self.phase = "main"
            self.claims += 1
            if self.jump_after_claim and self.claims == self.jump_after_claim and not self.jumped_once:
                self.jumped_once = True
                self.fg = "com.android.browser"
        elif self.phase == "used_up":
            pass

    def countdown_seen(self):
        self.ad_polls += 1


# ---------------- 安装 fake 模块 ----------------
def install(sim):
    mods = {}

    def newmod(name):
        m = types.ModuleType(name)
        sys.modules[name] = m
        mods[name] = m
        return m

    ascript = newmod("ascript")
    android = newmod("ascript.android")
    screen = newmod("ascript.android.screen")
    ui = newmod("ascript.android.ui")
    sysmod = newmod("ascript.android.system")
    actmod = newmod("ascript.android.action")

    ascript.android = android
    android.__path__ = []          # 让 from ascript.android.xxx import 生效
    ascript.__path__ = []
    android.system = sysmod
    android.action = actmod
    android.screen = screen
    android.ui = ui

    class Ocr(object):
        @staticmethod
        def find(pattern, rect=None):
            return sim.find(pattern, rect)

        @staticmethod
        def exists(pattern, rect=None):
            if pattern.startswith("\\d+") or "秒后" in pattern:
                sim.countdown_seen()
            return sim.find(pattern, rect) is not None

        @staticmethod
        def click(pattern, rect=None, timeout=0):
            hit = sim.find(pattern, rect)
            if not hit:
                return False
            sim.click(hit["center_x"], hit["center_y"])
            return True

        @staticmethod
        def wait(pattern, timeout=0, rect=None):
            return sim.find(pattern, rect) is not None

    screen.Ocr = Ocr

    class _Key(object):
        @staticmethod
        def back():
            sim.keys.append("back")
            sim.fg = "com.luna.music"

        @staticmethod
        def home():
            sim.keys.append("home")

    class Action(object):
        @staticmethod
        def click(x, y):
            sim.click(int(x), int(y))
            return True

    Action.Key = _Key
    actmod.click = Action.click
    actmod.Key = _Key
    actmod.action = Action

    class Device(object):
        @staticmethod
        def display():
            return "DisplayMetrics{width=%d, height=%d}" % (sim.W, sim.H)

        @staticmethod
        def keep_screen_on():
            return True

        @staticmethod
        def wake_up():
            return True

        @staticmethod
        def is_screen_on():
            return True

    class System(object):
        @staticmethod
        def get_foreground_app():
            return sim.fg

        @staticmethod
        def open(bundle):
            sim.fg = bundle
            return True

        @staticmethod
        def wait_for_package(bundle, timeout=0):
            sim.fg = bundle
            return True

        @staticmethod
        def notify(title, msg):
            sim.notify = (title, msg)
            return True

    System.Device = Device
    sysmod.get_foreground_app = System.get_foreground_app
    sysmod.open = System.open
    sysmod.wait_for_package = System.wait_for_package
    sysmod.notify = System.notify
    sysmod.system = System
    sysmod.Device = Device

    kv = {}

    class KeyValue(object):
        @staticmethod
        def get(k, default=None):
            return kv.get(k, default)

        @staticmethod
        def save(k, v):
            kv[k] = v
            return True

    class R(object):
        @staticmethod
        def ui(name):
            return "/fake/res/ui/" + name

        @staticmethod
        def root():
            return "/fake"

        @staticmethod
        def res():
            return "/fake/res"

    sysmod.R = R
    sysmod.KeyValue = KeyValue

    class FakeWin(object):
        def __init__(self, path):
            self.path = path
            self.handlers = {}
            self.calls = []
            self.closed = False

        def mode(self, *a, **k):
            return self

        def size(self, *a, **k):
            return self

        def gravity(self, *a, **k):
            return self

        def dim_amount(self, *a, **k):
            return self

        def background(self, *a, **k):
            return self

        def on(self, event):
            def deco(fn):
                self.handlers[event] = fn
                return fn

            return deco

        def show(self, wait=False):
            sim.win = self
            return self

        def call(self, js):
            self.calls.append(js)

        def close(self):
            self.closed = True

    class Dialog(object):
        prompt_value = None

        @staticmethod
        def prompt(*a, **k):
            return Dialog.prompt_value

        @staticmethod
        def toast(msg):
            sim.toast = msg

    ui.WebWindow = FakeWin
    ui.Dialog = Dialog
    sim.kv = kv
    sim.Dialog = Dialog

    # ascript_mcp.device
    mcp = newmod("ascript_mcp")
    dev = newmod("ascript_mcp.device")
    mcp.device = dev
    dev.connect = lambda ip, port: {"ok": True}
    dev.get_device = lambda: {"fake": True}
    dev.get_device_status = lambda: {"runtime": "fake"}
    dev.upload_file = lambda *a, **k: True
    dev.run_project = lambda *a, **k: True
    dev.stop_project = lambda *a, **k: True
    dev.eval_python = lambda code: "ok"
    dev.screen_capture = lambda: {"base64": "", "size_bytes": 0}

    def _get_run_log(seconds=3.0):
        _real_time.sleep(0.05)
        return []

    dev.get_run_log = _get_run_log
    return mods, sim
