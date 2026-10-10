import base64
import uuid

from kubernetes import client, config
from kubernetes.client.exceptions import ApiException

from app.settings import Settings

TASK_API_KEY_ENV = "EVAL_API_KEY"
TASK_EXTRA_HEADERS_ENV = "EVAL_EXTRA_HEADERS"
JUDGE_API_KEY_ENV = "JUDGE_API_KEY"
SANDBOX_API_KEY_ENV = "SANDBOX_API_KEY"

TASK_SECRET_LABEL = "evaluation-task"
JUDGE_SECRET_LABEL = "judge-profile"
SANDBOX_SECRET_LABEL = "sandbox-profile"


def secret_name_for_task(task_id: uuid.UUID) -> str:
    return f"eval-task-{task_id.hex[:12]}"


def secret_name_for_judge(profile_id: uuid.UUID) -> str:
    return f"judge-profile-{profile_id.hex[:12]}"


def secret_name_for_sandbox(profile_id: uuid.UUID) -> str:
    return f"sandbox-profile-{profile_id.hex[:12]}"


class SecretManager:
    # 评估任务、裁判模型、沙箱服务的凭据都保存在 Kubernetes Secret 里，通过 Job 的 envFrom 注入
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._core: client.CoreV1Api | None = None

    def _api(self) -> client.CoreV1Api:
        if self._core is None:
            if self.settings.kubernetes_in_cluster:
                config.load_incluster_config()
            else:
                config.load_kube_config(context=self.settings.kubernetes_context)
            self._core = client.CoreV1Api()
        return self._core

    def _labels(self, label: str) -> dict[str, str]:
        # 开发库与测试库共用一个命名空间，用实例标签区分各自创建的 Secret，按标签批量删除时只删自己的
        return {"app.kubernetes.io/name": label, "workbench/instance": self.settings.instance_name}

    def write(self, secret_name: str, data: dict[str, str], label: str) -> None:
        body = client.V1Secret(
            api_version="v1",
            kind="Secret",
            metadata=client.V1ObjectMeta(
                name=secret_name,
                namespace=self.settings.kubernetes_namespace,
                labels=self._labels(label),
            ),
            type="Opaque",
            string_data=data,
        )
        try:
            self._api().create_namespaced_secret(namespace=self.settings.kubernetes_namespace, body=body)
        except ApiException as exc:
            if exc.status != 409:
                raise
            self._api().replace_namespaced_secret(
                name=secret_name, namespace=self.settings.kubernetes_namespace, body=body
            )

    def read(self, secret_name: str) -> dict[str, str]:
        secret = self._api().read_namespaced_secret(name=secret_name, namespace=self.settings.kubernetes_namespace)
        return {key: base64.b64decode(value).decode("utf-8") for key, value in (secret.data or {}).items()}

    def labels_of(self, secret_name: str) -> dict[str, str]:
        secret = self._api().read_namespaced_secret(name=secret_name, namespace=self.settings.kubernetes_namespace)
        return dict(secret.metadata.labels or {})

    def delete(self, secret_name: str) -> None:
        try:
            self._api().delete_namespaced_secret(name=secret_name, namespace=self.settings.kubernetes_namespace)
        except ApiException as exc:
            if exc.status != 404:
                raise

    def delete_by_label(self, label: str) -> None:
        selector = ",".join(f"{key}={value}" for key, value in self._labels(label).items())
        self._api().delete_collection_namespaced_secret(
            namespace=self.settings.kubernetes_namespace, label_selector=selector
        )
