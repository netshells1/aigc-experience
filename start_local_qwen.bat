@echo off
chcp 65001 >nul
REM AIGC Experience 竖屏体验 + 本机千问图生图（ComfyUI）一键启动
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_local_qwen.ps1" %*
pause
