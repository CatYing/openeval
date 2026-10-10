from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import EvaluationAttempt, EvaluationRun
from tests.conftest import make_attempt, make_ready_dataset, make_run, make_task

TOKEN = "attempt-token"
HEADERS = {"X-Runner-Callback-Token": TOKEN}


def test_checkpoint_progress_marks_attempt_resumable(client: TestClient, session: Session) -> None:
    aime = make_ready_dataset(session, "aime26", sample_count=30)
    task = make_task(session)
    run = make_run(session, task, aime)
    attempt = make_attempt(session, run, token=TOKEN, job_name="evaluation-a")
    now = datetime.now(UTC).isoformat()
    events = [
        {"type": "progress", "sequence": 1, "occurred_at": now, "stage": "evaluating", "processed": 12, "total": 30},
        {
            "type": "progress",
            "sequence": 2,
            "occurred_at": now,
            "stage": "evaluating",
            "processed": 12,
            "total": 30,
            "artifacts_uploaded": True,
        },
    ]
    response = client.post(
        f"/internal/v1/evaluation-attempts/{attempt.id}/events", json={"events": events}, headers=HEADERS
    )
    assert response.status_code == 200, response.text
    session.expire_all()
    stored = session.get(EvaluationAttempt, attempt.id)
    assert stored.artifacts_uploaded is True
    assert stored.progress_processed == 12

    # 模拟 Job 被强杀后巡检把 attempt 标记为失败：重试要从这个检查点续跑
    stored.status = "failed"
    stored.error_code = "job_failed"
    session.get(EvaluationRun, run.id).status = "failed"
    session.commit()
    retried = client.post(f"/api/v1/evaluation-runs/{run.id}/retry", json={})
    assert retried.status_code == 202, retried.text
    assert retried.json()["current_attempt"]["resume_from_attempt_id"] == str(attempt.id)
    assert retried.json()["current_attempt"]["attempt_number"] == 2
