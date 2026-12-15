@echo off
chcp 65001 >nul
REM AIGC Experience 一键启动（Windows）
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 Python。请先安装 Python 3.10+，并勾选 Add to PATH。
    pause
    exit /b 1
)

if not exist .env (
    if exist .env.example (
        copy /Y .env.example .env >nul
        echo 已从 .env.example 生成 .env
    )
)

if not exist .venv (
    echo 正在创建虚拟环境...
    python -m venv .venv
    if errorlevel 1 (
        echo [错误] 创建虚拟环境失败。
        pause
        exit /b 1
    )
)

call .venv\Scripts\activate.bat
echo 正在检查 / 安装依赖...
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo [错误] 依赖安装失败，请检查网络后重试。
    pause
    exit /b 1
)

echo.
echo ========================================
echo   AIGC Experience 已启动
echo   竖屏体验： http://localhost:8000/portrait
echo   横屏页：   http://localhost:8000
echo   取件请另开 aigc-pickup： http://localhost:8001/portrait
echo   按 Ctrl+C 可停止服务
echo ========================================
echo.
start "" "http://localhost:8000/portrait"
python run.py
pause
