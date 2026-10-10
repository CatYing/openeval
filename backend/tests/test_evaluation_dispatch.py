from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session

from app import evaluation_service
from app.models import EvaluationAttempt, EvaluationTask
from tests.conftest import delete_task_secrets, make_attempt, make_ready_dataset, make_run, make_task


@pytest.fixture
def created_jobs(application: FastAPI) -> Iterator[list[str]]:
    names: list[str] = []
    yield names
    for name in names:
        application.state.jobs.delete_job(name)
    delete_task_secrets(application)


def test_dispatch_respects_limit_and_reconcile(
    client, session: Session, application: FastAPI, created_jobs: list[str]
) -> None:
    settings = application.state.settings.model_copy(update={"evaluation_max_active_runs": 2})
    dataset = make_ready_dataset(session, "aime26")
    task = make_task(session)
    application.state.secrets.write(
        task.secret_name, {"EVAL_API_KEY": "sk-test", "EVAL_EXTRA_HEADERS": "{}"}, "evaluation-task"
    )
    attempts = []
    for index in range(3):
        run = make_run(session, task, dataset)
        attempts.append(
            make_attempt(session, run, token=f"t{index}", created_at=datetime.now(UTC) + timedelta(seconds=index))
        )

    dispatched = evaluation_service.dispatch_queued_attempts(session, application.state.jobs, settings)
    assert dispatched == [attempts[0].id, attempts[1].id]
    session.expire_all()
    for attempt in attempts[:2]:
        refreshed = session.get(EvaluationAttempt, attempt.id)
        assert refreshed.job_name is not None
        assert refreshed.dispatched_at is not None
        created_jobs.append(refreshed.job_name)
        assert application.state.jobs.job_state(refreshed.job_name) == "active"
    assert session.get(EvaluationAttempt, attempts[2].id).job_name is None

    assert evaluation_service.dispatch_queued_attempts(session, application.state.jobs, settings) == []

    failed = evaluation_service.reconcile_active_attempts(session, application.state.jobs, datetime.now(UTC))
    assert failed == []

    # 删除其中一个 Job 后，超过宽限期的 attempt 被标记为 failed，并释放并发额度
    first = session.get(EvaluationAttempt, attempts[0].id)
    application.state.jobs.delete_job(first.job_name)
    deadline = datetime.now(UTC) + timedelta(seconds=60)
    while application.state.jobs.job_state(first.job_name) != "missing":
        assert datetime.now(UTC) < deadline
    failed = evaluation_service.reconcile_active_attempts(
        session, application.state.jobs, datetime.now(UTC) + timedelta(minutes=5)
    )
    assert failed == [first.id]
    session.expire_all()
    assert session.get(EvaluationAttempt, first.id).status == "failed"
    assert session.get(EvaluationAttempt, first.id).error_code == "job_missing"
    assert session.get(EvaluationTask, task.id).status == "running"

    dispatched = evaluation_service.dispatch_queued_attempts(session, application.state.jobs, settings)
    assert dispatched == [attempts[2].id]
    session.expire_all()
    created_jobs.append(session.get(EvaluationAttempt, attempts[2].id).job_name)
