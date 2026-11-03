# 检查在 Windows 上搭建本平台所需的系统依赖，缺失时给出 winget 安装命令，不执行任何安装
# 本文件须保存为 UTF-8 with BOM，否则 Windows PowerShell 5.1 按本地代码页解析会破坏中文
$root = Split-Path -Parent $PSScriptRoot
$missing = 0

function Ok($text) {
    Write-Output "  [正常] $text"
}

function Bad($text, $hint) {
    Write-Output "  [缺失] $text"
    Write-Output "         安装：$hint"
    $script:missing = 1
}

Write-Output "系统依赖检查（Windows）"

$python = Get-Command python -ErrorAction SilentlyContinue
if ($python) {
    $version = (& python --version 2>&1) -replace 'Python ', ''
    if ($version -like '3.11.*') {
        Ok "Python $version"
    }
    else {
        Bad "Python 3.11（当前 $version）" "winget install Python.Python.3.11"
    }
}
else {
    Bad "Python 3.11" "winget install Python.Python.3.11"
}

$node = Get-Command node -ErrorAction SilentlyContinue
if ($node) {
    $major = (& node -p "process.versions.node.split('.')[0]") 2>$null
    if ($major -as [int] -ge 18) {
        Ok "Node $(& node --version)"
    }
    else {
        Bad "Node 18 及以上（当前 $(& node --version)）" "winget install OpenJS.NodeJS.LTS"
    }
}
else {
    Bad "Node.js" "winget install OpenJS.NodeJS.LTS"
}

$git = Get-Command git -ErrorAction SilentlyContinue
if ($git) {
    Ok "git $(& git --version | ForEach-Object { $_ -replace 'git version ', '' })"
}
else {
    Bad "git" "winget install Git.Git"
}

$docker = Get-Command docker -ErrorAction SilentlyContinue
if ($docker) {
    & docker info *> $null
    if ($LASTEXITCODE -eq 0) {
        Ok "Docker $(& docker version --format '{{.Server.Version}}')"
    }
    else {
        Bad "Docker 服务未运行" "启动 Docker Desktop"
    }
}
else {
    Bad "Docker" "winget install Docker.DockerDesktop"
}

$kind = Get-Command kind -ErrorAction SilentlyContinue
if ($kind) {
    Ok "kind $(& kind --version | ForEach-Object { ($_ -split ' ')[2] })"
}
else {
    Bad "kind" "winget install Kubernetes.kind"
}

$kubectl = Get-Command kubectl -ErrorAction SilentlyContinue
if ($kubectl) {
    $kubectlVersion = (& kubectl version --client -o json | ConvertFrom-Json).clientVersion.gitVersion
    Ok "kubectl $kubectlVersion"
}
else {
    Bad "kubectl" "winget install Kubernetes.kubectl"
}

if (Test-Path (Join-Path $root '.env')) {
    Ok ".env 已存在"
}
else {
    Write-Output "  [提示] .env 不存在，搭建时执行 Copy-Item .env.example .env"
}

if ($missing -gt 0) {
    Write-Output "存在未满足的依赖，补齐后重新执行 make env-check"
    exit 1
}
Write-Output "系统依赖检查通过"
