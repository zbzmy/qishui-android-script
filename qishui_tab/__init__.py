# -*- coding: utf-8 -*-
"""
汽水音乐（Android）自动化 — 平板端 App 式控制面板
=================================================
在平板上独立运行：屏幕下方一条悬浮控制条（开始 / 停止 / 设置 / 关闭），
实时显示状态与已领取次数；自动化在后台线程跑，不占用界面。

与 headless 版（qishuiAndroid）的差别：
  - 多了 WebWindow 悬浮控制条（res/ui/panel.html）
  - 主循环抽成 worker 线程，可随时手动停止
  - 参数（本轮上限等）用 KeyValue 持久化，改一次记一辈子

实测环境：华为平板 DBY2-W00，1840x2800，Android 12，无障碍模式
注意：汽水音乐安卓版是自绘 UI，控件树几乎为空，全部走 OCR。
"""

import json
import re
import threading
import time

from ascript.android import system, action
from ascript.android.screen import Ocr
from ascript.android.system import Device, R, KeyValue
from ascript.android.ui import WebWindow, Dialog

# ============== 配置 ==============
APP_BUNDLE_ID = "com.luna.music"
APP_NAME = "汽水音乐"

DEFAULT_ROUNDS = 30        # 本轮最多成功领取多少次
MAX_IDLE_ROUNDS = 8        # 连续多少轮没有进展就认为额度用完，退出
MAX_JUMP_RECOVER = 5       # 误触跳转连续发生多少次就主动收场
AD_MAX_WAIT = 75           # 单条广告最长等待（秒）
AD_GRACE = 8               # 刚点进广告后的宽限期（秒）：期间只等不按返回
POLL = 2                   # 轮询间隔（秒）

# OCR 匹配用正则（容忍识别误差）
RE_SKIP = r"跳过\s*\d*"
RE_COUNTDOWN = r"\d+\s*秒后"
RE_AD_MARK = r"(秒后|反馈|广告)"      # 广告页特征
RE_CLAIM_OK = r"领取成功"
RE_CLAIM_REWARD = r"(领取奖励|继续观看)"
RE_GIVE_UP = r"(坚持退出|放弃奖励)"
USED_UP = r"(今日.*(领完|上限)|明天再来|已领完)"

W, H = 1840, 2800

# ============== 运行状态（UI 与 worker 共享） ==============
STATE = {"running": False, "success": 0, "status": "待机", "tip": "点「开始」自动领取时长"}
LOCK = threading.Lock()
STOP_FLAG = threading.Event()
ALIVE = threading.Event()
ALIVE.set()
WIN = None
AD_ENTERED_AT = 0.0        # 最近一次点进广告的时间戳（用于宽限期判断）


ERR_LOG = "/storage/emulated/0/qishui_tab_err.log"


def set_state(**kw):
    with LOCK:
        STATE.update(kw)


def push_state():
    """立即把最新状态推给控制条，不等主线程的 1 秒轮询"""
    try:
        with LOCK:
            payload = json.dumps(STATE, ensure_ascii=False)
        if WIN is not None:
            WIN.call("setState(%s)" % payload)
    except Exception as e:
        elog("push_state 失败: %s" % e)


# 控制条自己会出现在截图里，OCR 扫全屏时可能把自己的文案当成页面文字，
# 所以显示前把关键词拆开（视觉上几乎无差别，识别不到整词）
TIP_REPLACE = [
    ("领取成功", "领取·成功"),
    ("领取奖励", "领取·奖励"),
    ("广告", "广·告"),
    ("秒后", "秒·后"),
]


def safe_tip(msg):
    s = str(msg)
    for a, b in TIP_REPLACE:
        s = s.replace(a, b)
    return s


def elog(msg):
    """把异常写到文件里，方便事后排查（界面日志会被覆盖）"""
    try:
        with open(ERR_LOG, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (time.strftime("%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def log(msg):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), msg))
    with LOCK:
        STATE["tip"] = safe_tip(msg)


# ============== 参数持久化 ==============
def load_rounds():
    try:
        v = KeyValue.get("qishui_rounds", str(DEFAULT_ROUNDS))
        return max(1, int(str(v).strip()))
    except Exception:
        return DEFAULT_ROUNDS


def save_rounds(n):
    try:
        KeyValue.save("qishui_rounds", str(n))
    except Exception as e:
        log("保存参数失败: %s" % e)


# ============== 工具函数 ==============
def load_screen_size():
    global W, H
    try:
        s = str(Device.display())
        m = re.search(r"width=(\d+),\s*height=(\d+)", s)
        if m:
            W, H = int(m.group(1)), int(m.group(2))
    except Exception as e:
        log("读取屏幕尺寸失败，用默认值: %s" % e)


def top_right_rect(bottom_ratio=0.10):
    return [int(W * 0.72), 0, W, int(H * bottom_ratio)]


def center_rect():
    return [int(W * 0.10), int(H * 0.25), int(W * 0.90), int(H * 0.75)]


def scan_rect():
    """全屏扫描区域：去掉底部 14%（控制条 + 下载条都在这里）"""
    return [0, 0, W, int(H * 0.86)]


def tap(x, y):
    try:
        action.click(int(x), int(y))
        return True
    except Exception as e:
        log("点击异常: %s" % e)
        return False


def fg():
    try:
        return system.get_foreground_app() or ""
    except Exception:
        return ""


def in_banner_band(y):
    """底部下载条 / 顶部广告条区域：点到容易触发跳转，一律不点"""
    return y > H * 0.86 or y < H * 0.03


def nap(seconds):
    """可被「停止」打断的 sleep：返回 False 表示中途收到停止指令"""
    end = time.time() + seconds
    while time.time() < end:
        if STOP_FLAG.is_set():
            return False
        time.sleep(min(0.5, max(0.05, end - time.time())))
    return not STOP_FLAG.is_set()


def wait_app(timeout_ms=20000):
    """等汽水音乐到前台；分段等待，期间可被「停止」打断"""
    end = time.time() + timeout_ms / 1000.0
    while time.time() < end:
        if STOP_FLAG.is_set():
            return False
        try:
            if system.wait_for_package(APP_BUNDLE_ID, 500):
                return True
        except Exception:
            pass
    return False


def back_to_app(max_try=3):
    """误触跳转到浏览器 / 应用市场 / 详情页时，自动退回汽水音乐"""
    for _ in range(max_try):
        cur = fg()
        if cur == APP_BUNDLE_ID:
            return True
        log("已跳出汽水音乐（当前 %s），自动返回" % (cur or "未知"))
        try:
            action.Key.back()
        except Exception as e:
            log("返回键异常: %s" % e)
        time.sleep(1.5)

    if fg() != APP_BUNDLE_ID:
        log("返回键退回失败，强制重新启动")
        try:
            action.Key.home()
            time.sleep(1)
            system.open(APP_BUNDLE_ID)
            wait_app(15000)
            time.sleep(3)
        except Exception as e:
            log("重启 App 异常: %s" % e)
    return fg() == APP_BUNDLE_ID


def click_text(pattern, rect=None, timeout=0, guard=True):
    """OCR 找到文字并点击；guard=True 时跳过广告条危险区"""
    try:
        if guard:
            hit = Ocr.find(pattern, rect=rect)
            if not hit:
                return False
            y = hit.get("center_y") or 0
            if in_banner_band(y):
                log("跳过「%s」：位于广告条危险区" % pattern)
                return False
            return tap(hit.get("center_x"), y)
        if Ocr.click(pattern, rect=rect, timeout=timeout):
            return True
    except Exception as e:
        log("OCR 点击异常 [%s]: %s" % (pattern, e))
    return False


def exists(pattern, rect=None):
    try:
        return bool(Ocr.exists(pattern, rect=rect))
    except Exception as e:
        log("OCR 判断异常 [%s]: %s" % (pattern, e))
        return False


# ============== 业务步骤 ==============
def ensure_app():
    """确保汽水音乐在前台，并跳过开屏广告；返回 False 表示停止或启动失败"""
    cur = fg()
    if cur != APP_BUNDLE_ID:
        log("启动 %s" % APP_NAME)
        try:
            action.Key.home()
        except Exception:
            pass
        if not nap(1.5):
            return False
        system.open(APP_BUNDLE_ID)
        if not wait_app(20000):
            log("启动超时，可能被系统拦截启动")
            return False
        if not nap(4):
            return False

    for _ in range(5):
        if STOP_FLAG.is_set():
            return False
        if exists(RE_SKIP, rect=top_right_rect(0.12)):
            click_text(RE_SKIP, rect=top_right_rect(0.12))
            if not nap(2):
                return False
        else:
            break
    return True


def enter_ad():
    """点右上角「免 x天」入口，进入广告"""
    global AD_ENTERED_AT
    if fg() != APP_BUNDLE_ID:
        log("当前不在汽水音乐（%s），先恢复" % fg())
        back_to_app()

    try:
        hit = Ocr.find(r"免", rect=top_right_rect(0.10))
        if hit:
            tap(hit.get("center_x"), hit.get("center_y"))
            AD_ENTERED_AT = time.time()
            log("点「免」入口 (%.0f,%.0f)" % (hit.get("center_x"), hit.get("center_y")))
            return True
    except Exception as e:
        log("识别「免」入口异常: %s" % e)

    x, y = int(W * 0.89), int(H * 0.043)
    tap(x, y)
    AD_ENTERED_AT = time.time()
    log("按坐标点「免」入口 (%d,%d)" % (x, y))
    return True


def claim_once():
    """
    返回：
      "claimed" 领取成功
      "waiting" 广告还在倒计时
      "jumped"  误触跳到了其他 App / 页面
      "idle"    不在广告流程里
    """
    if fg() != APP_BUNDLE_ID:
        return "jumped"

    if exists(RE_CLAIM_OK, rect=top_right_rect(0.14)):
        log("点「领取成功」")
        click_text(RE_CLAIM_OK, rect=top_right_rect(0.14))
        time.sleep(1.5)
        if fg() != APP_BUNDLE_ID:
            return "jumped"
        if Ocr.wait(RE_CLAIM_REWARD, timeout=6, rect=center_rect()):
            log("点弹窗按钮")
            click_text(RE_CLAIM_REWARD, rect=center_rect())
            return "claimed"
        if exists(RE_GIVE_UP, rect=center_rect()):
            log("点「坚持退出」")
            click_text(RE_GIVE_UP, rect=center_rect())
            return "idle"
        return "claimed"

    if exists(RE_CLAIM_REWARD, rect=center_rect()):
        log("弹窗拦路，点「继续观看」")
        click_text(RE_CLAIM_REWARD, rect=center_rect())
        time.sleep(2)
        return "waiting"

    if exists(RE_GIVE_UP, rect=center_rect()):
        log("点「放弃奖励/坚持退出」")
        click_text(RE_GIVE_UP, rect=center_rect())
        time.sleep(2)
        return "idle"

    if exists(RE_COUNTDOWN, rect=top_right_rect(0.14)):
        return "waiting"

    if exists(RE_AD_MARK, rect=scan_rect()):
        return "waiting"

    # 既没有倒计时、也没有「免」入口：多半是被误触拉进了广告落地页（App 内 WebView）
    # 但刚点进广告的几秒内，广告页可能还没渲染出倒计时/广告标识，此时不能按返回，
    # 否则会把广告退掉、白丢一次领取机会，所以在宽限期内只等待。
    if not exists(r"免", rect=top_right_rect(0.10)):
        if time.time() - AD_ENTERED_AT < AD_GRACE:
            log("广告页加载中，先等待")
            return "waiting"
        log("不见「免」入口，按返回键退出落地页")
        try:
            action.Key.back()
        except Exception as e:
            log("返回键异常: %s" % e)
        time.sleep(2)
        return "waiting"

    return "idle"


# ============== worker ==============
def run_task():
    success = 0
    set_state(running=True, success=0, status="启动中", tip="正在打开汽水音乐…")
    try:
        load_screen_size()
        try:
            Device.keep_screen_on()
        except Exception:
            pass

        if STOP_FLAG.is_set():
            set_state(status="已停止", tip="已手动停止")
            return

        if not ensure_app():
            if STOP_FLAG.is_set():
                set_state(status="已停止", tip="已手动停止")
            else:
                set_state(status="启动失败", tip="无法进入汽水音乐，请手动打开 App 后重试")
            return

        rounds = load_rounds()
        idle = 0
        jumped = 0
        deadline = 0
        set_state(status="运行中", tip="本轮上限 %d 次" % rounds)

        while success < rounds and idle < MAX_IDLE_ROUNDS and not STOP_FLAG.is_set():
            state = claim_once()

            if state == "jumped":
                jumped += 1
                log("第 %d 次误触跳转，自动退出并恢复" % jumped)
                if not back_to_app():
                    log("恢复失败，结束本轮")
                    break
                if jumped >= MAX_JUMP_RECOVER:
                    log("误触过多（%d 次），主动结束" % jumped)
                    break
                if not nap(2):
                    break
                continue

            if state == "claimed":
                success += 1
                idle = 0
                jumped = 0
                deadline = 0
                set_state(success=success)
                log("已成功领取 %d 次，等待下一条广告" % success)
                if not nap(2):
                    break
                continue

            if state == "waiting":
                if deadline == 0:
                    deadline = time.time() + AD_MAX_WAIT
                    log("广告倒计时中…")
                if time.time() > deadline:
                    log("单条广告等待超时，尝试重新进入")
                    idle += 1
                    deadline = 0
                if not nap(POLL):
                    break
                continue

            if exists(USED_UP, rect=scan_rect()):
                log("检测到额度已用完")
                set_state(status="额度用完", tip="今天的奖励已领完，明天再来")
                return

            idle += 1
            log("第 %d 次没找到广告入口（连续 %d/%d）" % (success, idle, MAX_IDLE_ROUNDS))
            enter_ad()
            if not nap(4):
                break

        if STOP_FLAG.is_set():
            set_state(status="已停止", tip="已手动停止，本轮共领 %d 次" % success)
        else:
            set_state(status="已完成", tip="本轮结束，共领 %d 次" % success)
        log("结束：成功领取 %d 次" % success)
        try:
            system.notify("汽水音乐", "本轮完成，共领取 %d 次" % success)
        except Exception:
            pass
    except Exception as e:
        import traceback
        elog("worker 异常:\n" + traceback.format_exc())
        log("异常终止: %s" % e)
        set_state(status="异常", tip="出错：%s" % e)
    finally:
        set_state(running=False)


def start_task():
    with LOCK:
        if STATE.get("running"):
            return
        # 先占位再起线程：避免「双击开始」起出两个 worker；
        # 同时在这里清停止标志，而不是在 run_task 里清（否则刚点的「停止」会被抹掉）
        STATE["running"] = True
        STOP_FLAG.clear()
    t = threading.Thread(target=run_task)
    t.daemon = True
    t.start()


def stop_task():
    STOP_FLAG.set()
    with LOCK:
        STATE["tip"] = "正在停止…"
    log("收到停止指令")


# ============== 界面回调 ==============
def open_config():
    rounds = load_rounds()
    try:
        v = Dialog.prompt("本轮最多领取多少次？（1-100）", "设置", str(rounds), "例如 20")
    except Exception as e:
        log("打开设置失败: %s" % e)
        return
    if v is None:
        return
    try:
        n = int(str(v).strip())
    except Exception:
        Dialog.toast("请输入数字")
        return
    n = max(1, min(100, n))
    save_rounds(n)
    Dialog.toast("已保存：本轮上限 %d 次" % n)
    log("参数已更新：本轮上限 %d 次" % n)


# ============== 主入口 ==============
def main():
    global WIN

    WIN = WebWindow(R.ui("panel.html"))
    WIN.mode(3)              # 系统级悬浮窗：切到别的 App / 回桌面也不会消失
    WIN.size("92vw", "9vh")
    WIN.gravity(80 | 1, 0, 24)   # 底部居中，离底边 24px
    WIN.dim_amount(0)            # 不要黑遮罩
    WIN.background("#00000000")

    @WIN.on("start")
    def _on_start(value):
        start_task()
        push_state()

    @WIN.on("stop")
    def _on_stop(value):
        stop_task()
        push_state()

    @WIN.on("config")
    def _on_config(value):
        open_config()

    @WIN.on("close")
    def _on_close(value):
        STOP_FLAG.set()
        ALIVE.clear()
        try:
            WIN.close()
        except Exception:
            pass

    WIN.show(wait=False)

    # 主线程只负责往页面推状态（Android UI 更新留在主线程更稳）
    fails = 0
    while ALIVE.is_set():
        try:
            with LOCK:
                payload = json.dumps(STATE, ensure_ascii=False)
            WIN.call("setState(%s)" % payload)
            fails = 0
        except Exception as e:
            fails += 1
            elog("UI 更新失败(%d): %s" % (fails, e))
            if fails >= 30:      # 连续失败才认为窗口没了，别一两秒抖动就退出
                print("UI 更新连续失败，退出: %s" % e)
                break
        time.sleep(1)


try:
    main()
except Exception:
    import traceback
    elog("main 异常:\n" + traceback.format_exc())