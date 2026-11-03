import uuid

from app.kubernetes_jobs import JobManager
from app.settings import Settings


def test_evaluation_job_deadline_follows_settings(settings: Settings) -> None:
    job = JobManager(settings).build_evaluation_job(uuid.uuid4(), "evaluation-spec", "token", ["eval-task-x"])
    assert job.spec.active_deadline_seconds == settings.evaluation_job_active_deadline_seconds
    container = job.spec.template.spec.containers[0]
    assert container.resources.requests["memory"] == "1Gi"
    assert container.resources.limits["memory"] == "4Gi"

    # 配置为 0 时不设运行上限
    unlimited = JobManager(settings.model_copy(update={"evaluation_job_active_deadline_seconds": 0}))
    job = unlimited.build_evaluation_job(uuid.uuid4(), "evaluation-spec", "token", ["eval-task-x"])
    assert job.spec.active_deadline_seconds is None


def test_job_host_alias_follows_settings(settings: Settings) -> None:
    # Windows 下由 Docker Desktop 解析 host.docker.internal，即使留着网关地址也不加 hostAliases
    windows = JobManager(settings.model_copy(update={"host_platform": "windows", "runner_host_alias_ip": "172.18.0.1"}))
    job = windows.build_import_job(uuid.uuid4(), "dataset-import-spec", "token")
    assert job.spec.template.spec.host_aliases is None

    # Linux 下未配置网关地址时不加 hostAliases
    linux_empty = JobManager(settings.model_copy(update={"host_platform": "linux", "runner_host_alias_ip": ""}))
    job = linux_empty.build_import_job(uuid.uuid4(), "dataset-import-spec", "token")
    assert job.spec.template.spec.host_aliases is None

    configured = JobManager(
        settings.model_copy(update={"host_platform": "linux", "runner_host_alias_ip": "172.18.0.1"})
    )
    job = configured.build_import_job(uuid.uuid4(), "dataset-import-spec", "token")
    aliases = job.spec.template.spec.host_aliases
    assert len(aliases) == 1
    assert aliases[0].ip == "172.18.0.1"
    assert aliases[0].hostnames == ["host.docker.internal"]
