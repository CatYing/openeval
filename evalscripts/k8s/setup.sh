#!/usr/bin/env bash
# 创建命名空间与 runner 使用的对象存储 Secret，配置值来自仓库根目录的 .env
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
