<#
.SYNOPSIS
    生成与开发原版严格区分的「老师验收交付版」目录与 ZIP 压缩包，并执行源码 SHA-256 一致性校验。
    - 网站代码（backend / frontend）与独立测试包（test-suite）分目录存放；
    - 内置预编译 frontend/dist 与干净演示数据库 backend/data/examrush.db；
    - 严格剔除 .env / ai_settings.json / .venv / node_modules / .git。
.EXAMPLE
    .\package_submission.ps1
    .\package_submission.ps1 -OutZip "..\计科1班+第1组+期末冲刺刷题系统.zip"
#>
param(
    [string]$OutDir = "..\老师验收版-examrush",
    [string]$OutZip = "..\老师验收版-examrush.zip"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Resolve-OutPath([string]$p) {
    if ([System.IO.Path]::IsPathRooted($p)) { return [System.IO.Path]::GetFullPath($p) }
    return [System.IO.Path]::GetFullPath((Join-Path $Root $p))
}

$ResolvedDir = Resolve-OutPath $OutDir
$ResolvedZip = Resolve-OutPath $OutZip

Write-Host "[1/5] 编译前端静态产物 (frontend/dist)..." -ForegroundColor Cyan
Push-Location frontend
npm run build | Out-Null
Pop-Location

Write-Host "[2/5] 组装「老师验收版」目录（与开发原版隔离，排除 .env / ai_settings.json / .venv / node_modules / .git）..." -ForegroundColor Cyan
if (Test-Path $ResolvedDir) { Remove-Item $ResolvedDir -Recurse -Force }
New-Item -ItemType Directory -Path $ResolvedDir -Force | Out-Null

# 根目录文件与文档
foreach ($f in @("README.md", "start.bat", ".gitignore", ".gitattributes")) {
    if (Test-Path $f) { Copy-Item $f $ResolvedDir }
}
Copy-Item "docs" (Join-Path $ResolvedDir "docs") -Recurse

# 网站后端（纯业务源码 + 干净演示库，不含测试、虚拟环境、密钥）
$BackendDest = Join-Path $ResolvedDir "backend"
New-Item -ItemType Directory -Path $BackendDest -Force | Out-Null
foreach ($item in @("app", "requirements.txt", "seed.py", ".env.example")) {
    Copy-Item (Join-Path "backend" $item) (Join-Path $BackendDest $item) -Recurse
}
Get-ChildItem $BackendDest -Directory -Recurse -Filter "__pycache__" | Remove-Item -Recurse -Force
$DataDest = Join-Path $BackendDest "data"
New-Item -ItemType Directory -Path $DataDest -Force | Out-Null

Write-Host "[3/5] 在交付目录生成全新干净演示数据库 (seed.py --reset)..." -ForegroundColor Cyan
$TargetDbPath = Join-Path $DataDest "examrush.db"
$TargetDbUrl = "sqlite:///" + ($TargetDbPath -replace '\\', '/')
Push-Location backend
$prevDbUrl = $env:DATABASE_URL
$env:DATABASE_URL = $TargetDbUrl
try {
    .\.venv\Scripts\python seed.py --reset
} finally {
    if ($null -eq $prevDbUrl) { Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue }
    else { $env:DATABASE_URL = $prevDbUrl }
}
Pop-Location

# 网站前端（完整源码 + 预编译 dist，不含 node_modules）
$FrontendDest = Join-Path $ResolvedDir "frontend"
New-Item -ItemType Directory -Path $FrontendDest -Force | Out-Null
foreach ($item in @("src", "public", "dist", "index.html", "package.json", "package-lock.json", "vite.config.js")) {
    if (Test-Path (Join-Path "frontend" $item)) {
        Copy-Item (Join-Path "frontend" $item) (Join-Path $FrontendDest $item) -Recurse
    }
}

# 独立测试包（test-suite）
$TestDest = Join-Path $ResolvedDir "test-suite"
New-Item -ItemType Directory -Path $TestDest -Force | Out-Null
foreach ($item in @("tests", "pytest.ini", "run_tests.bat", "README.md")) {
    if (Test-Path (Join-Path "test-suite" $item)) {
        Copy-Item (Join-Path "test-suite" $item) (Join-Path $TestDest $item) -Recurse
    }
}
Get-ChildItem $TestDest -Directory -Recurse -Filter "__pycache__" | Remove-Item -Recurse -Force

Write-Host "[4/5] 校验「老师验收版」与「开发原版」源码 SHA-256 一致性..." -ForegroundColor Cyan
$checked = 0
$mismatched = 0
foreach ($relDir in @("backend\app", "frontend\src", "test-suite\tests")) {
    $origFiles = Get-ChildItem (Join-Path $Root $relDir) -File -Recurse | Where-Object { $_.FullName -notmatch '__pycache__' }
    foreach ($of in $origFiles) {
        $rel = $of.FullName.Substring($Root.Length + 1)
        $copyPath = Join-Path $ResolvedDir $rel
        if (-not (Test-Path $copyPath)) {
            Write-Host "  [缺失] $rel" -ForegroundColor Red
            $mismatched++
            continue
        }
        $h1 = (Get-FileHash $of.FullName -Algorithm SHA256).Hash
        $h2 = (Get-FileHash $copyPath -Algorithm SHA256).Hash
        if ($h1 -ne $h2) {
            Write-Host "  [不一致] $rel" -ForegroundColor Red
            $mismatched++
        }
        $checked++
    }
}
if ($mismatched -gt 0) {
    throw "源码一致性校验发现 $mismatched 处差异！"
}
Write-Host "  一致性校验通过：共核对 $checked 个源码与测试文件，SHA-256 100% 与原版一致！" -ForegroundColor Green

Write-Host "[5/5] 压缩生成提交用 ZIP..." -ForegroundColor Cyan
if (Test-Path $ResolvedZip) { Remove-Item $ResolvedZip -Force }
Compress-Archive -Path $ResolvedDir -DestinationPath $ResolvedZip -CompressionLevel Optimal

$SizeMB = [Math]::Round((Get-Item $ResolvedZip).Length / 1MB, 2)
Write-Host ""
Write-Host "交付目录：$ResolvedDir" -ForegroundColor Green
Write-Host "提交压缩包：$ResolvedZip ($SizeMB MB)" -ForegroundColor Green
Write-Host "安全自检：已排除 .env / ai_settings.json / .venv / node_modules / .git。" -ForegroundColor Green
