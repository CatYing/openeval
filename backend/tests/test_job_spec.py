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
