# 汽水音乐（Android）自动化 — 部署说明

用于替代原 iOS 版（`../qishuiAScriptProject`）的安卓实现，跑在华为平板上。

## 实测环境

| 项目 | 值 |
| --- | --- |
| 设备 | HUAWEI DBY2-W00（HarmonyOS 4.x / Android 12） |
| 屏幕 | 1840 × 2800，竖屏，density 360 |
| AScript | 安卓 64 位版，**无障碍模式**（accessibility） |
| 汽水音乐 | 安卓版，包名 `com.luna.music`（注意与 iOS 的 `com.soda.music` 不同） |
| 平板地址 | `192.168.1.6:9096`（同一 Wi-Fi 下） |

### 改平板地址

地址只在 `config.py` 里维护，不用改一堆脚本：

```python
IP = "192.168.1.6"
PORT = 9096
```

临时换一台设备也可以直接用环境变量覆盖：

```powershell
$env:QISHUI_IP = "192.168.1.8"
.\.venv\Scripts\python.exe panel.py
```

## 控制面板（推荐日常用法）

双击 **`启动控制面板.bat`**，浏览器会自动打开 `http://127.0.0.1:8765`。界面里能：

- **开始 / 停止**：点一下就在平板上跑起来或停下，不用再敲命令。
- **本轮已领取 / 运行状态**：实时数字，直接从日志里解析。
- **参数**：最多领取次数、连续无进展退出、误触收场上限、单张广告最长等待，改完点「保存并同步到平板」，会自动改写本地 `__init__.py` 并上传。
- **运行日志**：后台线程常驻连着平板的日志通道，带颜色区分（领取/误触/异常）。
- **平板画面**：每 2 秒刷新一次实时截图，能直接看到脚本在点什么。

面板跑在本机（`127.0.0.1:8765`），只做控制与观察，真正的执行仍在平板上；关掉窗口就等于关掉控制台，平板上的脚本会继续跑到自己的结束条件。

## 平板端控制条（不开电脑也能用）

`qishui_tab/` 是「界面版」工程，跑起来后平板屏幕底部会出现一条**悬浮控制条**（系统级悬浮窗，切 App / 回桌面都不会消失）：

- 左边圆点 + 状态：`待机` / `运行中` / `已停止` / `已完成`，下面一行是实时动作（例如「点『领取·成功』」）。
- 中间「已领 N 次」实时计数。
- 右边按钮：**开始** / **停止** / **设置** / **✕**。
  - 设置：弹原生输入框改「本轮最多领取多少次」，值存在设备本地（`KeyValue`），改一次就一直生效。
  - ✕：先停脚本再关窗口。

用法：平板上打开 AScript → 工程列表点 `qishuiTab` 运行 → 底部出现控制条 → 点「开始」。

技术要点（踩过的坑）：

- 窗口用 `WebWindow`，HTML 在 `qishui_tab/res/ui/panel.html`，走 `mode(3)` 系统悬浮窗；`mode(0)` 会随宿主 Activity 消失，别用。
- JS → Python：`window.airscript.call('start','1')` + `@win.on("start")`；Python → JS：`win.call("setState({...})")`，主线程每秒推一次状态。
- 自动化跑在后台线程，主线程只负责刷 UI。
- 控制条自己也在截图里，所以：① 显示文案前把「领取成功 / 领取奖励 / 广告 / 秒后」拆字（`领取·成功`），避免 OCR 把自己的字当成页面文字；② 全屏 OCR 统一加 `scan_rect()` 限制，跳过底部 14%。
- WebView 视口是 752×162 CSS px（dpr 2.25），字号按 dp 设计。

## 目录结构

```
qishuiAScriptProject-android/
├── qishui_android/
│   └── __init__.py        # 设备端工程源码（无界面版，配电脑控制台用）
├── qishui_tab/
│   ├── __init__.py        # 设备端工程源码（平板端带悬浮控制条，工程名 qishuiTab）
│   └── res/ui/panel.html  # 控制条界面（WebWindow）
├── panel.py               # 本机网页控制台（Flask，默认 127.0.0.1:8765）
├── 启动控制面板.bat        # 双击即可起控制台并打开浏览器
├── dev.py                 # 本机调试桥：命令行直连平板，替代 MCP 客户端
├── config.py              # 平板地址 / 截图目录（支持 QISHUI_IP 环境变量覆盖）
├── docs/screenshots/      # 实测截图存档（JPEG，压缩后约 2MB）
├── tests/                 # 本机离线测试（mock 设备，不需要平板）
├── .venv/                 # 仅本机调试用，不参与设备端运行
└── README.md
```

## 脚本流程

```
启动汽水音乐 → 跳过开屏广告 → 点右上角「免 x天」
    ↓
广告倒计时（右上角「xx秒后可领取奖励」）
    ↓
点「领取成功」→ 弹窗按钮（「领取奖励」/「继续观看」）→ 进入下一条广告
    ↓
循环，直到 MAX_ROUNDS 或连续 MAX_IDLE_ROUNDS 轮找不到入口
```

关键点：汽水音乐安卓版主界面是自绘 UI，**控件树几乎为空**（`dump_ui_tree` 只能拿到零星几个节点，且 id 是 `dqd`/`dxx` 这类混淆串），所以全部用 OCR 定位，不用 Selector。

## 本机调试（dev.py）

```powershell
cd C:\Users\79000\Desktop\qishuiAScriptProject-android

.\.venv\Scripts\python.exe dev.py status        # 设备信息 / 权限 / 运行模式
.\.venv\Scripts\python.exe dev.py shot out.png  # 截屏
.\.venv\Scripts\python.exe dev.py texts 2       # 控件树文字（mode: 0/1/2/3）
.\.venv\Scripts\python.exe dev.py ocr           # OCR 全屏文字
.\.venv\Scripts\python.exe dev.py tap 900 1400  # 点击坐标
.\.venv\Scripts\python.exe dev.py eval "..."    # 直接跑代码片段（结果放 _result）
.\.venv\Scripts\python.exe dev.py run qishuiAndroid
.\.venv\Scripts\python.exe dev.py log 20        # 收 20 秒运行日志
.\.venv\Scripts\python.exe dev.py stop
```

> 截图（`dev.py shot`、`panel.py` 的平板画面）依赖 AScript 的**录屏授权**。没授权时截出来是全黑图，可在设备上执行
> `from ascript.android.screen import set_source, SOURCE_MEDIA_PROJECTION; set_source(SOURCE_MEDIA_PROJECTION)` 触发授权；
> OCR 不受影响（走 AScript 内部识别通道）。

上传新代码：

```powershell
.\.venv\Scripts\python.exe -c "from ascript_mcp import device as D; import pathlib; D.connect('192.168.1.6',9096); print(D.upload_file('qishuiAndroid','__init__.py',pathlib.Path(r'qishui_android\__init__.py').read_bytes()))"
```

## 本机测试（不需要平板）

`tests/` 里自带一套 mock 设备（伪造 `ascript.*` 与 `ascript_mcp.device`），离屏就能跑完整流程：

```powershell
.\.venv\Scripts\python.exe tests\run_tests.py    # 两版脚本的逻辑回归（领取/误触/超时/宽限期/停止）
.\.venv\Scripts\python.exe tests\test_panel.py   # 控制面板接口回归
```

改完代码先跑这两个，再去平板上实测。

## 防误触跳转（自动退出 + 自动恢复）

广告页底部有整条「立即下载」、全屏「查看详情」，误点会把界面带离广告流程。脚本做了三层兜底，实测可用：

| 场景 | 判断依据 | 处理 |
| --- | --- | --- |
| 跳到别的 App（应用市场 / 浏览器） | 前台包名 ≠ `com.luna.music` | 按返回键最多 3 次 → 仍回不来就 `system.open` 重启汽水音乐 |
| App 内的广告落地页（WebView 表单页） | 没有倒计时、没有「免」入口 | 按一次返回键退出落地页，继续找入口 |
| 只是倒计时那一行 OCR 没认全 | 页面仍有「反馈 / 秒后 / 广告」等广告特征 | 判定为仍在广告中，不乱按返回 |

另外两处防手滑：

- `click_text` 默认跳过屏幕顶部 3% 和底部 14% 区域（下载条、广告条），命中也不点。
- 连续误触达到 `MAX_JUMP_RECOVER`（默认 5 次）会**主动结束本轮**并弹通知，避免整轮跑偏、白耗额度。

## 已知限制

- **每次点「免」消耗 1 条广告额度**，脚本跑满 `MAX_ROUNDS`（默认 30 次）会自己停；调试时先把 `MAX_ROUNDS` 调小。
- 「领取成功」按钮文案在部分广告里是「领取成功 X」（X 是关闭按钮），OCR 正则要留容错。
- 广告中间可能弹「再看 xx 秒继续解锁 第 N 天 VIP」的挽留框，脚本会自动点「继续观看」，弹「坚持退出」则是额度用完的信号。
- 平板需保持亮屏、AScript 不被后台清理（设置 → 应用 → AScript → 耗电管理 → 允许后台活动）。
- 进广告后有一段 `AD_GRACE`（默认 8 秒）宽限期：广告页还没渲染出倒计时/广告标识时只等待、不按返回，避免把广告退掉。面板参数里暂未暴露，需要改就改两版 `__init__.py` 顶部的常量。

## 截图存档

实测截图放在 `docs/screenshots/`（JPEG，压缩后约 2.4MB）：

| 文件 | 内容 |
| --- | --- |
| `live_1_idle.jpg` ~ `live_4_stopped.jpg` | 实机复测：待机 → 设置弹窗 → 运行中(已领 1 次) → 已停止 |
| `tab1.jpg` ~ `tab6.jpg` | 平板悬浮控制条：待机 / 运行 / 停止 / 设置弹窗 |
| `run1.jpg` ~ `run3.jpg` | 领取过程与计数变化 |
| `wake.jpg` / `m3_a.jpg` ~ `m3_c.jpg` | 亮屏与 mode(3) 悬浮窗验证 |
| `cfg1.jpg` / `stop1.jpg` / `now.jpg` | 设置、停止、当时画面 |

![平板控制条](docs/screenshots/live_1_idle.jpg)

![运行中](docs/screenshots/live_3_running.jpg)