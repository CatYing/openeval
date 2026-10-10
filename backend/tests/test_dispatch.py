import uuid
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session

from app import evaluation_service
from app.models import EvaluationAttempt, SandboxProfile
from app.settings import Settings
from tests.conftest import make_attempt, make_ready_dataset, make_run, make_task


@pytest.fixture
def created_jobs(application: FastAPI) -> Iterator[list[str]]:
    # 调度会在 kind 里真实创建 Job，测试结束后删除
    names: list[str] = []
    yield names
    for name in names:
        application.state.jobs.delete_job(name)


def test_dispatch_serializes_runs_sharing_a_sandbox(
    client, application: FastAPI, session: Session, settings: Settings, created_jobs: list[str]
) -> None:
    assert settings.evaluation_max_active_runs >= 3
    sandbox = SandboxProfile(
        id=uuid.uuid4(),
        name="共享沙箱",
        engine="docker",
        base_url="http://host.docker.internal:1234",
        secret_name="sandbox-profile-shared",
        api_key_configured=False,
        request_timeout=600,
        default_config={},
    )
    session.add(sandbox)
    session.commit()
    humaneval = make_ready_dataset(session, "humaneval", sample_count=164)
    mbpp = make_ready_dataset(session, "mbpp", sample_count=500)
    aime = make_ready_dataset(session, "aime26")
    task = make_task(session, model_id="serial-model")
    first_sandbox = make_attempt(session, make_run(session, task, humaneval, sandbox_profile_id=sandbox.id))
    second_sandbox = make_attempt(session, make_run(session, task, mbpp, sandbox_profile_id=sandbox.id))
    plain = make_attempt(session, make_run(session, task, aime))

    dispatched = evaluation_service.dispatch_queued_attempts(session, application.state.jobs, settings)
    session.expire_all()
    created_jobs.extend(
        attempt.job_name for attempt in session.query(EvaluationAttempt).all() if attempt.job_name is not None
    )
    assert set(dispatched) == {first_sandbox.id, plain.id}
    assert session.get(EvaluationAttempt, second_sandbox.id).job_name is None

    # 第一个沙箱子任务结束后，下一次调度才轮到第二个
    finished = session.get(EvaluationAttempt, first_sandbox.id)
    finished.status = "succeeded"
    session.commit()
    dispatched = evaluation_service.dispatch_queued_attempts(session, application.state.jobs, settings)
    session.expire_all()
    assert dispatched == [second_sandbox.id]
    created_jobs.append(session.get(EvaluationAttempt, second_sandbox.id).job_name)
