<#
.SYNOPSIS
    一键启动：本机 ComfyUI（Qwen-Image-2.1 图生图）+ AIGC Experience 竖屏体验站。

.DESCRIPTION
    流程：
      1. 检查 / 首次自动拉取 ComfyUI（含 ComfyUI-GGUF 节点），并创建其虚拟环境
      2. 把 models/qwen-image-2.1 下的权重链接到 ComfyUI/models
      3. 后台启动 ComfyUI（默认 127.0.0.1:8188），等待就绪
      4. 启动 AIGC Experience（IMAGE_PROVIDER=qwen），打开竖屏体验页

.PARAMETER ComfyDir
    ComfyUI 安装目录，默认 tools/ComfyUI。

.PARAMETER ComfyPort
    ComfyUI 端口，默认 8188（也可用环境变量 COMFYUI_PORT）。

.PARAMETER AppPort
    体验站端口，默认 8000（也可用环境变量 APP_PORT / .env 的 PORT）。

.PARAMETER Unet
    GGUF 模型文件名，默认 qwen-image-2.1-Q6_K.gguf。

.PARAMETER SkipInstall
    只启动，不检查 / 安装依赖（ComfyUI 已装好时更快）。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\start_local_qwen.ps1

.EXAMPLE
    .\start_local_qwen.ps1 -ComfyPort 8188 -AppPort 8000 -Unet qwen-image-2.1-Q4_K_M.gguf
#>
[CmdletBinding()]
param(
    [string]$ComfyDir,
    [int]$ComfyPort = $(if ($env:COMFYUI_PORT) { [int]$env:COMFYUI_PORT } else { 8188 }),
    [int]$AppPort = $(if ($env:APP_PORT) { [int]$env:APP_PORT } else { 8000 }),
    [string]$Unet = $(if ($env:QWEN_UNET_NAME) { $env:QWEN_UNET_NAME } else { "qwen-image-2.1-Q6_K.gguf" }),
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
if (-not $ComfyDir) { $ComfyDir = Join-Path $Root "tools\ComfyUI" }
$Models = Join-Path $Root "models\qwen-image-2.1"
$ComfyUrl = "http://127.0.0.1:$ComfyPort"
$PortraitUrl = "http://localhost:$AppPort/portrait"

function Info($msg) { Write-Host "[local-qwen] $msg" -ForegroundColor Cyan }
function Fail($msg) { Write-Host "[local-qwen] 错误：$msg" -ForegroundColor Red; exit 1 }

function Test-Http($url, [int]$timeoutSec = 2) {
    try { Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec $timeoutSec | Out-Null; return $true }
    catch { return $false }
}

function Wait-Http($url, [int]$timeoutSec, $proc, $logFile, $name) {
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    $lastError = ""
    while ((Get-Date) -lt $deadline) {
        try { Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 5 | Out-Null; return }
        catch { $lastError = $_.Exception.Message }
        if ($proc -and $proc.HasExited) { Fail "$name 启动后退出了，日志见 $logFile" }
        Start-Sleep -Seconds 2
    }
    Fail "等待 $name 就绪超时（${timeoutSec}s）：$lastError。日志见 $logFile"
}

function Get-ListenerPid([int]$port) {
    Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1 -ExpandProperty OwningProcess
}

# ---------- 0. Python ----------
$Python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $Python) { Fail "未找到 python，请安装 Python 3.10+ 并加入 PATH。" }
Info "使用 Python：$Python ($(& $Python --version 2>&1))"

# ---------- 1. ComfyUI 本体 ----------
if (-not (Test-Path (Join-Path $ComfyDir "main.py"))) {
    if ($SkipInstall) { Fail "未找到 ComfyUI：$ComfyDir（去掉 -SkipInstall 可自动安装）" }
    $git = (Get-Command git -ErrorAction SilentlyContinue).Source
    if (-not $git) { Fail "首次安装 ComfyUI 需要 git，请先安装 git。" }
    Info "首次运行：拉取 ComfyUI 到 $ComfyDir ……"
    New-Item -ItemType Directory -Force -Path (Split-Path $ComfyDir) | Out-Null
    git clone https://github.com/comfyanonymous/ComfyUI.git $ComfyDir
    if ($LASTEXITCODE -ne 0) { Fail "git clone ComfyUI 失败（检查网络 / 代理）。" }
} else {
    Info "已找到 ComfyUI：$ComfyDir"
}

$ComfyVenv = Join-Path $ComfyDir ".venv"
$ComfyPy = Join-Path $ComfyVenv "Scripts\python.exe"
if (-not (Test-Path $ComfyPy)) {
    if ($SkipInstall) { Fail "ComfyUI 虚拟环境不存在：$ComfyVenv" }
    Info "创建 ComfyUI 虚拟环境……"
    & $Python -m venv $ComfyVenv
    if ($LASTEXITCODE -ne 0) { Fail "创建 ComfyUI 虚拟环境失败。" }
}

if (-not $SkipInstall) {
    Info "安装 ComfyUI 依赖（首次较慢，会下载 PyTorch CUDA 版）……"
    & $ComfyPy -m pip install --upgrade pip --quiet
    & $ComfyPy -m pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu129 --quiet
    if ($LASTEXITCODE -ne 0) { Fail "安装 PyTorch 失败（检查网络）。" }
    Push-Location $ComfyDir
    try {
        & $ComfyPy -m pip install -r requirements.txt --quiet
        if ($LASTEXITCODE -ne 0) { Fail "安装 ComfyUI requirements.txt 失败。" }
    } finally { Pop-Location }
}

# ComfyUI-GGUF 自定义节点（加载 .gguf 必需）
$GgufNode = Join-Path $ComfyDir "custom_nodes\ComfyUI-GGUF"
if (-not (Test-Path $GgufNode)) {
    if ($SkipInstall) { Fail "缺少 ComfyUI-GGUF：$GgufNode" }
    Info "安装 ComfyUI-GGUF 节点……"
    git clone https://github.com/city96/ComfyUI-GGUF.git $GgufNode
    if ($LASTEXITCODE -ne 0) { Fail "克隆 ComfyUI-GGUF 失败。" }
    & $ComfyPy -m pip install -r (Join-Path $GgufNode "requirements.txt") --quiet
    & $ComfyPy -m pip install gguf --quiet
    if ($LASTEXITCODE -ne 0) { Fail "安装 ComfyUI-GGUF 依赖失败。" }
}
# 兜底：GGUF 节点依赖的 gguf 包缺失会导致节点加载失败
& $ComfyPy -c "import gguf" 2>$null
if ($LASTEXITCODE -ne 0 -and -not $SkipInstall) {
    Info "补齐缺失的 gguf 包……"
    & $ComfyPy -m pip install gguf --quiet
}

# ---------- 2. 权重 ----------
$UnetFile = Join-Path $Models "unet\$Unet"
if (-not (Test-Path $UnetFile)) {
    $fallback = Join-Path $Models "unet\qwen-image-2.1-Q5_K_M.gguf"
    if (Test-Path $fallback) {
        Info "未找到 $Unet，回退到 qwen-image-2.1-Q5_K_M.gguf"
        $Unet = "qwen-image-2.1-Q5_K_M.gguf"; $UnetFile = $fallback
    } else { Fail "缺少模型权重：$UnetFile（可运行 tools\download_qwen_weights.py 下载）" }
}
$TeFile = Join-Path $Models "text_encoders\qwen3vl_8b_int8_convrot.safetensors"
$VaeFile = Join-Path $Models "vae\qwen_image_2.1_vae_bf16.safetensors"
if (-not (Test-Path $TeFile)) { Fail "缺少 text encoder：$TeFile" }
if (-not (Test-Path $VaeFile)) { Fail "缺少 vae：$VaeFile" }

Info "链接权重到 ComfyUI/models ……"
$links = @(
    @{ Src = $UnetFile; Dest = Join-Path $ComfyDir "models\unet\$Unet" },
    @{ Src = $UnetFile; Dest = Join-Path $ComfyDir "models\diffusion_models\$Unet" },
    @{ Src = $TeFile; Dest = Join-Path $ComfyDir "models\text_encoders\qwen3vl_8b_int8_convrot.safetensors" },
    @{ Src = $VaeFile; Dest = Join-Path $ComfyDir "models\vae\qwen_image_2.1_vae_bf16.safetensors" }
)
foreach ($l in $links) {
    New-Item -ItemType Directory -Force -Path (Split-Path $l.Dest) | Out-Null
    if (Test-Path $l.Dest) { Remove-Item $l.Dest -Force }
    try {
        New-Item -ItemType HardLink -Path $l.Dest -Target $l.Src -ErrorAction Stop | Out-Null
    } catch {
        Copy-Item $l.Src $l.Dest -Force
    }
}

# ---------- 3. 端口检查 ----------
foreach ($p in @($ComfyPort, $AppPort)) {
    $owner = Get-ListenerPid $p
    if ($owner) {
        $name = (Get-Process -Id $owner -ErrorAction SilentlyContinue).ProcessName
        if ($p -eq $ComfyPort -and $name -match "python" -and (Test-Http $ComfyUrl)) {
            Info "端口 $p 已有 ComfyUI 在运行，复用。"
        } else {
            Fail "端口 $p 已被占用（$name，PID $owner）。请用 -ComfyPort / -AppPort 换端口，或先关闭该进程。"
        }
    }
}

$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$ComfyLog = Join-Path $LogDir "comfyui.log"
$AppLog = Join-Path $LogDir "aigc-experience.log"

$ComfyProc = $null
$AppProc = $null
try {
    # ---------- 4. ComfyUI ----------
    if (Test-Http $ComfyUrl) {
        Info "ComfyUI 已在 $ComfyUrl 运行。"
    } else {
        Info "启动 ComfyUI（$ComfyUrl，日志：$ComfyLog）……"
        $ComfyArgs = @("main.py", "--listen", "127.0.0.1", "--port", "$ComfyPort", "--disable-auto-launch")
        # GGUF 权重按需加载：显存不足时再加 --lowvram
        $ComfyProc = Start-Process -FilePath $ComfyPy -ArgumentList $ComfyArgs `
            -WorkingDirectory $ComfyDir -NoNewWindow -RedirectStandardOutput $ComfyLog -RedirectStandardError "$ComfyLog.err" -PassThru
        Wait-Http $ComfyUrl 600 $ComfyProc $ComfyLog "ComfyUI"
        Info "ComfyUI 就绪。"
    }

    # ---------- 5. AIGC Experience ----------
    $AppVenv = Join-Path $Root ".venv"
    $AppPy = Join-Path $AppVenv "Scripts\python.exe"
    if (-not (Test-Path $AppPy)) {
        Info "创建体验站虚拟环境并安装依赖……"
        & $Python -m venv $AppVenv
        & $AppPy -m pip install -r (Join-Path $Root "requirements.txt")
        if ($LASTEXITCODE -ne 0) { Fail "体验站依赖安装失败。" }
    }

    Info "启动 AIGC Experience（端口 $AppPort，日志：$AppLog）……"
    $env:PORT = "$AppPort"
    $env:IMAGE_PROVIDER = "qwen"
    $env:COMFYUI_URL = $ComfyUrl
    $env:QWEN_UNET_NAME = $Unet
    $AppProc = Start-Process -FilePath $AppPy -ArgumentList @("run.py") `
        -WorkingDirectory $Root -NoNewWindow -RedirectStandardOutput $AppLog -RedirectStandardError "$AppLog.err" -PassThru
    Wait-Http "http://127.0.0.1:$AppPort/api/health" 120 $AppProc $AppLog "AIGC Experience"

    $health = (Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$AppPort/api/health").Content
    Info "体验站就绪：$health"
    Write-Host ""
    Write-Host "========================================" -ForegroundColor Green
    Write-Host "  竖屏体验： $PortraitUrl"
    Write-Host "  ComfyUI：  $ComfyUrl"
    Write-Host "  日志：     $LogDir"
    Write-Host "  按 Ctrl+C 停止两个服务"
    Write-Host "========================================" -ForegroundColor Green
    Start-Process $PortraitUrl

    # ---------- 6. 保持运行 ----------
    while ($true) {
        Start-Sleep -Seconds 3
        if ($ComfyProc -and $ComfyProc.HasExited) { Info "ComfyUI 已退出（exit $($ComfyProc.ExitCode)），见 $ComfyLog"; break }
        if ($AppProc -and $AppProc.HasExited) { Info "AIGC Experience 已退出（exit $($AppProc.ExitCode)），见 $AppLog"; break }
    }
}
finally {
    # 按端口结束整个进程树（uvicorn reload 会派生子进程，仅结束父进程会留下孤儿）
    foreach ($port in @($AppPort, $ComfyPort)) {
        $pids = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty OwningProcess -Unique
        foreach ($procId in $pids) {
            Info "停止端口 $port 上的进程 $procId ……"
            & taskkill /PID $procId /T /F 2>$null | Out-Null
        }
    }
}
