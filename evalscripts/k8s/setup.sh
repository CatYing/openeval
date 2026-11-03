#!/usr/bin/env bash
# 创建命名空间与 runner 使用的对象存储 Secret，配置值来自仓库根目录的 .env
# 同时探测 kind 节点访问宿主机所用的网关地址，写入 .env 的 RUNNER_HOST_ALIAS_IP
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"
if [[ ! -f "${ENV_FILE}" ]]; then
  echo "缺少 ${ENV_FILE}" >&2
  exit 1
fi
set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

KUBECTL=(kubectl --context "${KUBERNETES_CONTEXT}")

"${KUBECTL[@]}" create namespace "${KUBERNETES_NAMESPACE}" --dry-run=client -o yaml | "${KUBECTL[@]}" apply -f -
"${KUBECTL[@]}" -n "${KUBERNETES_NAMESPACE}" create secret generic "${RUNNER_S3_SECRET_NAME}" \
  --from-literal=S3_ENDPOINT_URL="${S3_RUNNER_ENDPOINT_URL}" \
  --from-literal=S3_ACCESS_KEY_ID="${S3_ACCESS_KEY_ID}" \
  --from-literal=S3_SECRET_ACCESS_KEY="${S3_SECRET_ACCESS_KEY}" \
  --from-literal=S3_REGION="${S3_REGION}" \
  --dry-run=client -o yaml | "${KUBECTL[@]}" apply -f -
echo "命名空间 ${KUBERNETES_NAMESPACE} 与 Secret ${RUNNER_S3_SECRET_NAME} 已就绪"

set_env_value() {
  # 更新 .env 中的单个配置项，不存在时追加
  local key="$1" value="$2"
  if grep -q "^${key}=" "${ENV_FILE}"; then
    sed -i "s|^${key}=.*|${key}=${value}|" "${ENV_FILE}"
  else
    printf '%s=%s\n' "${key}" "${value}" >>"${ENV_FILE}"
  fi
}

if [[ "${HOST_PLATFORM:-linux}" == "linux" ]]; then
  # kind 的 context 名为 kind-<集群名>，控制平面容器名为 <集群名>-control-plane
  # 网关地址挂在容器的具体网络下（容器可能接入多个网络），取第一个网络
  KIND_CLUSTER_NAME="${KUBERNETES_CONTEXT#kind-}"
  NODE_CONTAINER="${KIND_CLUSTER_NAME}-control-plane"
  GATEWAY_IP="$(docker inspect "${NODE_CONTAINER}" --format '{{range .NetworkSettings.Networks}}{{.Gateway}} {{end}}' 2>/dev/null | awk '{print $1}')"
  if [[ -z "${GATEWAY_IP}" ]]; then
    echo "无法从容器 ${NODE_CONTAINER} 读取宿主机网关地址" >&2
    exit 1
  fi
  set_env_value "RUNNER_HOST_ALIAS_IP" "${GATEWAY_IP}"
  echo "宿主机网关地址 ${GATEWAY_IP} 已写入 ${ENV_FILE} 的 RUNNER_HOST_ALIAS_IP"
  echo "Job 里的 host.docker.internal 会解析到该地址，后端与对象存储需要监听 0.0.0.0"
else
  # Windows 的 Docker Desktop 自带 host.docker.internal 解析，清空残留的网关地址
  set_env_value "RUNNER_HOST_ALIAS_IP" ""
  echo "平台为 ${HOST_PLATFORM}，host.docker.internal 由 Docker Desktop 解析，RUNNER_HOST_ALIAS_IP 已清空"
fi
echo "修改 .env 后需要重启后端才能生效"
