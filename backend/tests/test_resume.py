from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import make_attempt, make_ready_dataset, make_run, make_task


def _finished_run(session: Session, task, dataset, errored: int):
    run = make_run(
        session,
        task,
        dataset,
        status="succeeded",
        score=92.0,
        primary_metric="accuracy",
        sample_processed=(dataset.sample_count or 0) - errored,
        sample_errored=errored,
        execution_summary={
            "requested": dataset.sample_count,
            "succeeded": (dataset.sample_count or 0) - errored,
            "errored": errored,
            "incomplete": errored > 0,
        },
        completed_at=datetime.now(UTC),
    )
    make_attempt(
        session,
        run,
        status="succeeded",
        job_name="evaluation-finished",
        artifacts_uploaded=True,
        completed_at=datetime.now(UTC),
    )
    return run


def test_resume_incomplete_run_with_smaller_batch(client: TestClient, session: Session) -> None:
    aime = make_ready_dataset(session, "aime26")
    ifeval = make_ready_dataset(session, "ifeval", sample_count=541)
    task = make_task(session, model_id="kimi-k3", status="succeeded", eval_batch_size=8)
    incomplete = _finished_run(session, task, aime, errored=5)
    complete = _finished_run(session, task, ifeval, errored=0)
    first_attempt_id = incomplete.current_attempt_id

    detail = client.get(f"/api/v1/evaluation-tasks/{task.id}").json()
    by_name = {run["dataset"]["benchmark_name"]: run for run in detail["run_details"]}
    assert by_name["aime26"]["can_resume"] is True
    assert by_name["aime26"]["can_retry"] is False
    assert by_name["ifeval"]["can_resume"] is False
    assert detail["can_retry"] is False

    refused = client.post(f"/api/v1/evaluation-runs/{complete.id}/retry", json={"eval_batch_size": 2})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "evaluation_run_not_retryable"
    assert client.post(f"/api/v1/evaluation-runs/{incomplete.id}/retry", json={"eval_batch_size": 0}).status_code == 422

    resumed = client.post(f"/api/v1/evaluation-runs/{incomplete.id}/retry", json={"eval_batch_size": 2})
    assert resumed.status_code == 202, resumed.text
    body = resumed.json()
    assert body["status"] == "queued"
    assert body["attempt_count"] == 2
    assert body["overrides"]["eval_batch_size"] == 2
    assert body["current_attempt"]["attempt_number"] == 2
    assert body["current_attempt"]["resume_from_attempt_id"] == str(first_attempt_id)
    assert body["can_resume"] is False
    assert body["can_cancel"] is True

    # 得分保留到新 attempt 出结果；上一次的样本进度与失败数清零，避免续评期间显示旧的失败提示
    assert body["score"] == 92.0
    assert body["sample_processed"] == 0
    assert body["sample_errored"] == 0
    refreshed = client.get(f"/api/v1/evaluation-tasks/{task.id}").json()
    assert refreshed["status"] == "running"
    assert refreshed["completed_at"] is None
