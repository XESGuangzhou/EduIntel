<#
.SYNOPSIS
    EduIntel 看板一键启动脚本（完全兼容中文路径与全角括号用户名）
#>
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$projectRoot = Split-Path $PSScriptRoot -Parent
$frontendDir = Join-Path $projectRoot "frontend"
$nodeBin = Join-Path $env:LOCALAPPDATA "Programs\Node\node-v22.14.0-win-x64"
$npmCmd = Join-Path $nodeBin "npm.cmd"

if (-not (Test-Path $npmCmd)) {
    Write-Host "[错误] 未找到 Node.js: $npmCmd" -ForegroundColor Red
    Read-Host "按回车键退出"
    exit 1
}

$env:PATH = "$nodeBin;$env:PATH"
Set-Location $frontendDir

Write-Host "正在启动 EduIntel 竞品情报看板 (http://127.0.0.1:5173/) ..." -ForegroundColor Cyan
Write-Host "如需关闭，直接关闭本窗口即可。" -ForegroundColor Gray
Start-Process "http://127.0.0.1:5173/"
& $npmCmd run dev -- --host 127.0.0.1 --port 5173
