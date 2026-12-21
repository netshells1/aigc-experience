@echo off
setlocal
chcp 65001 >nul
title AIGC 一键启动
pushd "%~dp0" || exit /b 1

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import qrcode" >nul 2>&1
    if errorlevel 1 ".venv\Scripts\python.exe" -m pip install "qrcode>=7.4,<9"
    ".venv\Scripts\python.exe" run.py --start-phone
)

set "STUDIO_PORT=8000"
call :ensure_service "体验端" "." %STUDIO_PORT% experience
if "%errorlevel%"=="23" goto fallback
if errorlevel 1 goto failed
goto pickup

:fallback
echo 8000 端口的旧版服务不支持当前体验页，本次改用 8002 端口。
set "STUDIO_PORT=8002"
call :ensure_service "体验端" "." %STUDIO_PORT% experience
if errorlevel 1 goto failed

:pickup
call :ensure_service "取件端" "..\aigc-pickup" 8001 pickup
if errorlevel 1 goto failed

echo 两个服务均已就绪，正在打开竖屏体验页...
start "" "http://localhost:%STUDIO_PORT%/portrait"
if errorlevel 1 goto failed
popd
exit /b 0

:ensure_service
set "APP_NAME=%~1"
set "APP_DIR=%~f2"
set "APP_PORT=%~3"
set "APP_KIND=%~4"
echo 正在检查%APP_NAME%...
powershell.exe -NoProfile -Command ^
  "$ErrorActionPreference = 'Stop';" ^
  "$port = [int]$env:APP_PORT;" ^
  "$url = 'http://127.0.0.1:' + $port + '/api/health';" ^
  "$python = Join-Path $env:APP_DIR '.venv\Scripts\python.exe';" ^
  "$listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners();" ^
  "$proc = $null;" ^
  "if ($listeners.Port -notcontains $port) {" ^
  "  if (!(Test-Path -LiteralPath $python)) { throw ('找不到虚拟环境，请先运行该项目的 start.bat 后重试。' + $python) }" ^
  "  $log = Join-Path $env:TEMP ('aigc-' + $port + '-' + $PID);" ^
  "  $proc = Start-Process -FilePath $python -WorkingDirectory $env:APP_DIR -WindowStyle Hidden -PassThru -ArgumentList @('-m','uvicorn','backend.main:app','--host','127.0.0.1','--port',$port) -RedirectStandardOutput ($log + '.out') -RedirectStandardError ($log + '.err');" ^
  "  Write-Host ('已启动' + $env:APP_NAME + '，日志位于 ' + $log + '.err');" ^
  "}" ^
  "$deadline = (Get-Date).AddSeconds(30);" ^
  "do {" ^
  "  try { $health = Invoke-RestMethod -Uri $url -TimeoutSec 2 } catch { $health = $null }" ^
  "  if ($health.ok -and $env:APP_KIND -eq 'experience' -and $health.pickup_url) {" ^
  "    $schema = Invoke-RestMethod -Uri ('http://127.0.0.1:' + $port + '/openapi.json') -TimeoutSec 4;" ^
  "    if (!$schema.paths.'/api/transform'.post -or !$schema.paths.'/api/styles'.get) { exit 23 }" ^
  "    Write-Host ('体验端已就绪，端口 ' + $port); exit 0" ^
  "  }" ^
  "  if ($health.ok -and $env:APP_KIND -eq 'pickup' -and $health.service -eq 'pickup') { Write-Host ('取件端已就绪，端口 ' + $port); exit 0 }" ^
  "  if ($null -ne $health) { throw ('端口已被其他服务占用 ' + $port) }" ^
  "  if ($proc -and $proc.HasExited) { Get-Content -LiteralPath ($log + '.err') -Tail 12; exit 1 }" ^
  "  Start-Sleep -Milliseconds 400;" ^
  "} while ((Get-Date) -lt $deadline);" ^
  "throw ('服务未就绪，请检查端口 ' + $port + ' 和启动日志。')"
exit /b %errorlevel%

:failed
echo 启动未完成，请查看上方提示。
popd
pause
exit /b 1
