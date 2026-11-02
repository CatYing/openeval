#!/usr/bin/env bash
# 检查在 Linux 上搭建本平台所需的系统依赖，缺失时给出对应发行版的安装命令，不执行任何安装
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
MISSING=0

ok() { printf '  [正常] %s\n' "$1"; }
bad() {
  printf '  [缺失] %s\n' "$1"
  printf '         安装：%s\n' "$2"
  MISSING=1
}

DISTRO="unknown"
if [[ -r /etc/os-release ]]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  DISTRO="${ID:-unknown}"
fi

case "${DISTRO}" in
  ubuntu | debian) PM="apt-get" ;;
  centos | rhel | rocky | almalinux | fedora) PM="dnf" ;;
  *) PM="" ;;
esac

echo "系统依赖检查（发行版：${DISTRO}）"

if command -v python3.11 >/dev/null 2>&1; then
  ok "Python $(python3.11 --version 2>&1 | sed 's/^Python //')"
elif [[ "${PM}" == "apt-get" ]]; then
  bad "Python 3.11" "apt-get install -y python3.11 python3.11-venv"
elif [[ "${PM}" == "dnf" ]]; then
  bad "Python 3.11" "dnf install -y python3.11"
else
  bad "Python 3.11" "参考发行版文档安装 Python 3.11"
fi

NODE_MAJOR=""
if command -v node >/dev/null 2>&1; then
  NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)"
  if [[ "${NODE_MAJOR}" =~ ^[0-9]+$ ]] && ((NODE_MAJOR >= 18)); then
    ok "Node $(node --version)"
  else
    bad "Node 18 及以上（当前 $(node --version)）" "参考 https://nodejs.org 安装 LTS 版本"
  fi
elif [[ "${PM}" == "apt-get" ]]; then
  bad "Node.js" "apt-get install -y nodejs npm，或按 https://nodejs.org 安装 LTS 版本"
elif [[ "${PM}" == "dnf" ]]; then
  bad "Node.js" "dnf install -y nodejs npm，或按 https://nodejs.org 安装 LTS 版本"
else
  bad "Node.js" "参考 https://nodejs.org 安装 LTS 版本"
fi

if command -v git >/dev/null 2>&1; then
  ok "git $(git --version | sed 's/^git version //')"
elif [[ "${PM}" == "apt-get" ]]; then
  bad "git" "apt-get install -y git"
elif [[ "${PM}" == "dnf" ]]; then
  bad "git" "dnf install -y git"
else
  bad "git" "参考发行版文档安装 git"
fi

if command -v gcc >/dev/null 2>&1 && command -v g++ >/dev/null 2>&1; then
  ok "编译工具链 $(gcc -dumpfullversion)"
elif [[ "${PM}" == "apt-get" ]]; then
  bad "编译工具链（gcc/g++）" "apt-get install -y build-essential"
elif [[ "${PM}" == "dnf" ]]; then
  bad "编译工具链（gcc/g++）" "dnf install -y gcc gcc-c++"
else
  bad "编译工具链（gcc/g++）" "参考发行版文档安装 gcc 与 g++"
fi

if command -v docker >/dev/null 2>&1; then
  if docker info >/dev/null 2>&1; then
    ok "Docker $(docker version --format '{{.Server.Version}}' 2>/dev/null)"
  else
    bad "Docker 服务未运行或当前用户无权限" "systemctl start docker，并把用户加入 docker 组后重新登录"
  fi
else
  bad "Docker" "参考 https://docs.docker.com/engine/install/ 安装 Docker Engine"
fi

if command -v kind >/dev/null 2>&1; then
  ok "kind $(kind --version | awk '{print $3}')"
else
  bad "kind" "参考 https://kind.sigs.k8s.io/docs/user/quick-start/ 下载对应架构的二进制到 /usr/local/bin"
fi

if command -v kubectl >/dev/null 2>&1; then
  ok "kubectl $(kubectl version --client -o json 2>/dev/null | grep -o '"gitVersion": "[^"]*"' | head -n 1 | cut -d '"' -f 4)"
else
  bad "kubectl" "参考 https://kubernetes.io/docs/tasks/tools/ 安装 kubectl"
fi

if [[ -f "${ROOT_DIR}/.env" ]]; then
  ok ".env 已存在"
else
  printf '  [提示] .env 不存在，搭建时执行 cp .env.example .env\n'
fi

if ((MISSING > 0)); then
  echo "存在未满足的依赖，补齐后重新执行 make env-check"
  exit 1
fi
echo "系统依赖检查通过"
