@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动汽水音乐控制面板，浏览器会自动打开 http://127.0.0.1:8765
echo 关闭本窗口即停止控制台。
".venv\Scripts\python.exe" panel.py
pause