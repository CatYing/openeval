import uuid
from typing import Literal

from kubernetes import client, config
from kubernetes.client.exceptions import ApiException

from app.settings import Settings

JobState = Literal["active", "succeeded", "failed", "missing"]

JOB_NAME_LABEL = "app.kubernetes.io/name"
IMPORT_ID_LABEL = "workbench/import-id"
ATTEMPT_ID_LABEL = "workbench/attempt-id"
HOST_DOCKER_INTERNAL = "host.docker.internal"


def job_name_for_import(import_id: uuid.UUID) -> str:
    return f"dataset-import-{import_id.hex[:12]}"


def job_name_for_attempt(attempt_id: uuid.UUID) -> str:
    return f"evaluation-{attempt_id.hex[:12]}"


class JobManager:
    # 统一创建、删除、读取数据集引入与模型评估两类 Job
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._batch: client.BatchV1Api | None = None

    def _api(self) -> client.BatchV1Api:
        if self._batch is None:
            if self.settings.kubernetes_in_cluster:
                config.load_incluster_config()
            else:
                config.load_kube_config(context=self.settings.kubernetes_context)
            self._batch = client.BatchV1Api()
        return self._batch

    def _build_job(
        self,
        job_name: str,
        command: str,
        env: dict[str, str],
        labels: dict[str, str],
        secret_names: list[str],
        requests: dict[str, str],
        limits: dict[str, str],
        active_deadline_seconds: int,
    ) -> client.V1Job:
        settings = self.settings
        base_env = {
            "CALLBACK_BASE_URL": settings.runner_callback_base_url,
            "WORK_DIR": "/work",
            "MODELSCOPE_CACHE": "/work/modelscope",
            "EVALSCOPE_CACHE": "/work/evalscope",
            "HF_HOME": "/work/hf",
        }
        container = client.V1Container(
            name="runner",
            image=settings.runner_image,
            image_pull_policy="IfNotPresent",
            command=[command],
            env=[client.V1EnvVar(name=key, value=value) for key, value in {**base_env, **env}.items()],
            env_from=[
                client.V1EnvFromSource(secret_ref=client.V1SecretEnvSource(name=name))
                for name in [settings.runner_s3_secret_name, *secret_names]
            ],
            volume_mounts=[client.V1VolumeMount(name="work", mount_path="/work")],
            resources=client.V1ResourceRequirements(requests=requests, limits=limits),
        )
        pod_spec = client.V1PodSpec(
            restart_policy="Never",
            containers=[container],
            volumes=[client.V1Volume(name="work", empty_dir=client.V1EmptyDirVolumeSource())],
            host_aliases=(
                [client.V1HostAlias(ip=settings.runner_host_alias_ip, hostnames=[HOST_DOCKER_INTERNAL])]
                if settings.runner_host_alias_ip
                else None
            ),
        )
        return client.V1Job(
            api_version="batch/v1",
            kind="Job",
            metadata=client.V1ObjectMeta(name=job_name, namespace=settings.kubernetes_namespace, labels=labels),
            spec=client.V1JobSpec(
                backoff_limit=0,
                # 配置为 0 时不设运行上限，Job 只会因完成、失败或取消而结束
                active_deadline_seconds=active_deadline_seconds if active_deadline_seconds > 0 else None,
                ttl_seconds_after_finished=600,
                template=client.V1PodTemplateSpec(metadata=client.V1ObjectMeta(labels=labels), spec=pod_spec),
            ),
        )

    def build_import_job(self, import_id: uuid.UUID, job_name: str, callback_token: str) -> client.V1Job:
        return self._build_job(
            job_name=job_name,
            command="dataset-import-runner",
            env={"IMPORT_ID": str(import_id), "CALLBACK_TOKEN": callback_token},
            labels={JOB_NAME_LABEL: "dataset-import", IMPORT_ID_LABEL: str(import_id)},
            secret_names=[],
            requests={"cpu": "500m", "memory": "1Gi"},
            limits={"cpu": "2", "memory": "4Gi"},
            active_deadline_seconds=self.settings.import_job_active_deadline_seconds,
        )

    def build_evaluation_job(
        self, attempt_id: uuid.UUID, job_name: str, callback_token: str, secret_names: list[str]
    ) -> client.V1Job:
        return self._build_job(
            job_name=job_name,
            command="evaluation-runner",
            env={"ATTEMPT_ID": str(attempt_id), "CALLBACK_TOKEN": callback_token},
            labels={JOB_NAME_LABEL: "evaluation-run", ATTEMPT_ID_LABEL: str(attempt_id)},
            secret_names=list(secret_names),
            requests={"cpu": "1", "memory": "1Gi"},
            limits={"cpu": "2", "memory": "4Gi"},
            active_deadline_seconds=self.settings.evaluation_job_active_deadline_seconds,
        )

    def create_import_job(self, import_id: uuid.UUID, job_name: str, callback_token: str) -> None:
        job = self.build_import_job(import_id, job_name, callback_token)
        self._api().create_namespaced_job(namespace=self.settings.kubernetes_namespace, body=job)

    def create_evaluation_job(
        self, attempt_id: uuid.UUID, job_name: str, callback_token: str, secret_names: list[str]
    ) -> None:
        job = self.build_evaluation_job(attempt_id, job_name, callback_token, secret_names)
        self._api().create_namespaced_job(namespace=self.settings.kubernetes_namespace, body=job)

    def delete_job(self, job_name: str) -> None:
        try:
            self._api().delete_namespaced_job(
                name=job_name,
                namespace=self.settings.kubernetes_namespace,
                propagation_policy="Background",
            )
        except ApiException as exc:
            # Job 可能已经被 ttlSecondsAfterFinished 清理
            if exc.status != 404:
                raise

    def job_state(self, job_name: str) -> JobState:
        try:
            job = self._api().read_namespaced_job(name=job_name, namespace=self.settings.kubernetes_namespace)
        except ApiException as exc:
            if exc.status == 404:
                return "missing"
            raise
        conditions = (job.status.conditions or []) if job.status else []
        for condition in conditions:
            if condition.status != "True":
                continue
            if condition.type == "Complete":
                return "succeeded"
            if condition.type in ("Failed", "FailureTarget"):
                return "failed"
        return "active"
