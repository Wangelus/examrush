<#
.SYNOPSIS
    生成课程设计提交用干净源码 ZIP 压缩包（含预编译前端 dist 与初始化 SQLite 数据库，绝不含 .env / API Key / .venv / node_modules）。
.EXAMPLE
    .\package_submission.ps1 -OutZip "..\计科1班+第1组+期末冲刺刷题系统源码.zip"
#>
param(
    [string]$OutZip = "..\examrush-submission.zip"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "[1/4] 打包前端静态产物 (frontend/dist)..." -ForegroundColor Cyan
Push-Location frontend
npm run build | Out-Null
Pop-Location

Write-Host "[2/4] 重建干净的演示 SQLite 数据库 (seed.py --reset)..." -ForegroundColor Cyan
Push-Location backend
.\.venv\Scripts\python seed.py --reset
Pop-Location

Write-Host "[3/4] 组装干净的交付目录（严格排除 .env / ai_settings.json / .venv / node_modules / .git）..." -ForegroundColor Cyan
$Stage = Join-Path $env:TEMP ("examrush_pkg_" + [Guid]::NewGuid().ToString("N"))
$Target = Join-Path $Stage "examrush"
New-Item -ItemType Directory -Path $Target -Force | Out-Null

# 复制根文件
foreach ($f in @("README.md", "start.bat", ".gitignore", ".gitattributes")) {
    if (Test-Path $f) { Copy-Item $f $Target }
}
Copy-Item "docs" (Join-Path $Target "docs") -Recurse

# 复制 backend（排除虚拟环境、缓存、密钥与运行时临时文件）
$BackendDest = Join-Path $Target "backend"
New-Item -ItemType Directory -Path $BackendDest -Force | Out-Null
foreach ($item in @("app", "tests", "requirements.txt", "pytest.ini", "seed.py", ".env.example")) {
    Copy-Item (Join-Path "backend" $item) (Join-Path $BackendDest $item) -Recurse
}
# 清理 __pycache__
Get-ChildItem $BackendDest -Directory -Recurse -Filter "__pycache__" | Remove-Item -Recurse -Force
# 仅复制干净的 examrush.db（绝不复制 ai_settings.json / providers_override.json）
$DataDest = Join-Path $BackendDest "data"
New-Item -ItemType Directory -Path $DataDest -Force | Out-Null
Copy-Item "backend\data\examrush.db" (Join-Path $DataDest "examrush.db")

# 复制 frontend（含完整源码 + 预编译 dist，排除 node_modules）
$FrontendDest = Join-Path $Target "frontend"
New-Item -ItemType Directory -Path $FrontendDest -Force | Out-Null
foreach ($item in @("src", "public", "dist", "index.html", "package.json", "package-lock.json", "vite.config.js")) {
    if (Test-Path (Join-Path "frontend" $item)) {
        Copy-Item (Join-Path "frontend" $item) (Join-Path $FrontendDest $item) -Recurse
    }
}

Write-Host "[4/4] 压缩生成 ZIP..." -ForegroundColor Cyan
$ResolvedOut = if ([System.IO.Path]::IsPathRooted($OutZip)) {
    [System.IO.Path]::GetFullPath($OutZip)
} else {
    [System.IO.Path]::GetFullPath((Join-Path $Root $OutZip))
}
if (Test-Path $ResolvedOut) { Remove-Item $ResolvedOut -Force }
Compress-Archive -Path $Target -DestinationPath $ResolvedOut -CompressionLevel Optimal
Remove-Item $Stage -Recurse -Force

$SizeMB = [Math]::Round((Get-Item $ResolvedOut).Length / 1MB, 2)
Write-Host "打包完成：$ResolvedOut ($SizeMB MB)" -ForegroundColor Green
Write-Host "安全自检：已排除 .env / ai_settings.json / .venv / node_modules，内置 examrush.db 与 frontend/dist。" -ForegroundColor Green
