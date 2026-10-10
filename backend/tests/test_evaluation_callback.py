import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import evaluation_service
from app.models import EvaluationAttempt, EvaluationRun, EvaluationTask, JudgeProfile, SandboxProfile
from tests.conftest import make_attempt, make_ready_dataset, make_run, make_task

TOKEN = "attempt-token"
HEADERS = {"X-Runner-Callback-Token": TOKEN}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _summary(score: float | None = 0.8, errored: int = 0) -> dict:
    return {
        "score": score * 100 if score is not None else None,
        "primary_metric": "accuracy",
        "metrics": {"accuracy": score if score is not None else 0.0},
        "sample_total": 30,
        "execution_summary": {"requested": 30, "succeeded": 30 - errored, "errored": errored, "incomplete": False},
        "report": {"schema_version": 2, "name": "m@aime26"},
        "perf_summary": {"latency_mean": 1.5},
        "artifacts": [
            {"kind": "report", "key": "evaluations/t/r/a/work/reports/m/aime26.json", "size_bytes": 100},
            {
                "kind": "predictions",
                "key": "evaluations/t/r/a/work/predictions/m/aime26_default.jsonl",
                "size_bytes": 5,
            },
        ],
        "evalscope_version": "1.11.0",
    }


def _events_url(attempt_id: uuid.UUID) -> str:
    return f"/internal/v1/evaluation-attempts/{attempt_id}/events"


def test_input_and_token(client: TestClient, session: Session) -> None:
    dataset = make_ready_dataset(session, "aime26")
    task = make_task(session, generation_config={"temperature": 0.1, "max_tokens": 100})
    run = make_run(session, task, dataset, overrides={"generation": {"max_tokens": 50}, "few_shot_num": 0})
    previous = make_attempt(session, run, token="old", status="failed", artifacts_uploaded=True)
    attempt = make_attempt(session, run, token=TOKEN, resume_from_attempt_id=previous.id)

    url = f"/internal/v1/evaluation-attempts/{attempt.id}/input"
    assert client.get(url).status_code == 422
    assert client.get(url, headers={"X-Runner-Callback-Token": "wrong"}).status_code == 401
    body = client.get(url, headers=HEADERS).json()
    assert body["attempt_number"] == 2
    assert body["task"]["model_id"] == "test-model"
    assert body["task"]["generation_config"] == {"temperature": 0.1, "max_tokens": 100}
    assert body["run"]["benchmark_name"] == "aime26"
    assert body["run"]["eval_split"] == "test"
    assert body["run"]["subset_list"] == ["default"]
    assert body["run"]["overrides"] == {"generation": {"max_tokens": 50}, "few_shot_num": 0}
    assert body["dataset"]["snapshot_prefix"] == f"{dataset.storage_prefix}snapshot/"
    assert body["output"]["storage_prefix"] == attempt.storage_prefix
    assert body["resume_from"] == {"storage_prefix": previous.storage_prefix}
    assert body["judge"] is None
    assert body["sandbox"] is None
    assert body["run"]["extra_params"] == {}


def test_input_includes_judge_sandbox_and_extra_params(client: TestClient, session: Session) -> None:
    judge = JudgeProfile(
        id=uuid.uuid4(),
        name="裁判",
        model_id="judge-model",
        base_url="https://judge.example.com/v1",
        eval_type="openai_api",
        secret_name="judge-profile-test",
        api_key_configured=True,
        generation_config={"temperature": 0.0},
        model_args={},
    )
    sandbox = SandboxProfile(
        id=uuid.uuid4(),
        name="沙箱",
        engine="docker",
        base_url="http://host.docker.internal:1234",
        secret_name="sandbox-profile-test",
        api_key_configured=True,
        request_timeout=300,
        default_config={"memory_limit": "2g"},
        pool_size=2,
    )
    session.add_all([judge, sandbox])
    session.commit()
    dataset = make_ready_dataset(session, "humaneval")
    task = make_task(session)
    run = make_run(
        session,
        task,
        dataset,
        judge_profile_id=judge.id,
        judge_policy={
            "strategy": "llm",
            "repeats": 2,
            "position_swap": "auto",
            "aggregation": "mean",
            "min_valid_judges": 1,
        },
        sandbox_profile_id=sandbox.id,
        extra_params={"provide_background": True},
    )
    attempt = make_attempt(session, run, token=TOKEN)
    body = client.get(f"/internal/v1/evaluation-attempts/{attempt.id}/input", headers=HEADERS).json()
    assert body["judge"]["strategy"] == "llm"
    assert body["judge"]["repeats"] == 2
    assert body["judge"]["models"] == [
        {
            "judge_id": "primary",
            "model_id": "judge-model",
            "api_url": "https://judge.example.com/v1",
            "eval_type": "openai_api",
            "generation_config": {"temperature": 0.0},
            "model_args": {},
            "api_key_env": "JUDGE_API_KEY",
        }
    ]
    assert body["sandbox"] == {
        "engine": "docker",
        "manager_config": {
            "base_url": "http://host.docker.internal:1234",
            "timeout": 300,
            "api_key_env": "SANDBOX_API_KEY",
        },
        "default_config": {"memory_limit": "2g"},
        "pool_size": 2,
    }
    assert body["run"]["extra_params"] == {"provide_background": True}
    assert body["run"]["sample_total"] == 30
    session.expire_all()
    assert evaluation_service.run_secret_names(session.get(EvaluationRun, run.id)) == [
        task.secret_name,
        "judge-profile-test",
        "sandbox-profile-test",
    ]


def test_progress_logs_and_success_completion(client: TestClient, session: Session) -> None:
    aime = make_ready_dataset(session, "aime26", sample_count=30)
    ifeval = make_ready_dataset(session, "ifeval", sample_count=541)
    task = make_task(session)
    run_a = make_run(session, task, aime)
    run_b = make_run(session, task, ifeval)
    attempt_a = make_attempt(session, run_a, token=TOKEN, job_name="evaluation-a")
    make_attempt(session, run_b, token="other", job_name="evaluation-b")

    events = [
        {"type": "progress", "sequence": 1, "occurred_at": _now(), "stage": "preparing", "processed": 0},
        {
            "type": "log",
            "sequence": 2,
            "occurred_at": _now(),
            "level": "info",
            "source": "runner",
            "stage": "preparing",
            "message": "下载快照",
        },
        {
            "type": "progress",
            "sequence": 3,
            "occurred_at": _now(),
            "stage": "evaluating",
            "processed": 12,
            "total": 30,
        },
        {
            "type": "log",
            "sequence": 4,
            "occurred_at": _now(),
            "level": "warning",
            "source": "evalscope",
            "message": "Evaluating[aime26] 40%",
        },
    ]
    response = client.post(_events_url(attempt_a.id), json={"events": events}, headers=HEADERS)
    assert response.status_code == 200, response.text
    assert response.json() == {"accepted_through_sequence": 4, "attempt_status": "running"}

    detail = client.get(f"/api/v1/evaluation-tasks/{task.id}").json()
    assert detail["status"] == "running"
    assert detail["sample_processed"] == 12
    run_detail = next(run for run in detail["run_details"] if run["id"] == str(run_a.id))
    assert run_detail["status"] == "running"
    assert run_detail["current_attempt"]["stage"] == "evaluating"
    assert run_detail["current_attempt"]["progress"] == {"processed": 12, "total": 30}

    logs = client.get(f"/api/v1/evaluation-runs/{run_a.id}/attempts/{attempt_a.id}/logs").json()
    assert [(item["source"], item["message"]) for item in logs["items"]] == [
        ("runner", "下载快照"),
        ("evalscope", "Evaluating[aime26] 40%"),
    ]

    samples = [
        {
            "subset": "default",
            "sample_index": index,
            "input_text": f"problem {index}",
            "target": "7",
            "prediction": "The answer is 7" if index % 3 else "unknown",
            "extracted_prediction": "7" if index % 3 else "",
            "score": 1.0 if index % 3 else 0.0,
            "metric_values": {"accuracy": 1.0 if index % 3 else 0.0},
            "status": "success",
            "input_tokens": 100,
            "output_tokens": 20,
            "latency_seconds": 1.25,
        }
        for index in range(30)
    ]
    samples[5]["status"] = "transport_error"
    samples[5]["score"] = None
    response = client.post(
        f"/internal/v1/evaluation-attempts/{attempt_a.id}/samples", json={"items": samples}, headers=HEADERS
    )
    assert response.status_code == 200
    assert response.json() == {"accepted": 30}
    samples[0]["prediction"] = "updated"
    response = client.post(
        f"/internal/v1/evaluation-attempts/{attempt_a.id}/samples", json={"items": samples[:1]}, headers=HEADERS
    )
    assert response.status_code == 200

    completion = {
        "type": "completion",
        "sequence": 5,
        "occurred_at": _now(),
        "status": "succeeded",
        "summary": _summary(score=0.8, errored=2),
    }
    response = client.post(_events_url(attempt_a.id), json={"events": [completion]}, headers=HEADERS)
    assert response.status_code == 200, response.text
    assert response.json()["attempt_status"] == "succeeded"

    session.expire_all()
    run = session.get(EvaluationRun, run_a.id)
    assert run.status == "succeeded"
    assert float(run.score) == 80.0
    assert run.primary_metric == "accuracy"
    assert run.sample_errored == 2
    assert run.sample_processed == 28
    assert [item["kind"] for item in run.artifacts] == ["report", "predictions"]
    refreshed_task = session.get(EvaluationTask, task.id)
    assert refreshed_task.status == "running"
    assert refreshed_task.succeeded_run_count == 1
    assert refreshed_task.average_score is None

    page = client.get(f"/api/v1/evaluation-runs/{run_a.id}/samples", params={"page_size": 10}).json()
    assert page["total_items"] == 30
    assert page["total_pages"] == 3
    assert page["counts"] == {"passed": 19, "partial": 10, "failed": 1}
    assert page["items"][0]["prediction"] == "updated"
    assert page["items"][0]["result"] == "partial"
    failed_page = client.get(f"/api/v1/evaluation-runs/{run_a.id}/samples", params={"status": "failed"}).json()
    assert [item["sample_index"] for item in failed_page["items"]] == [5]
    searched = client.get(f"/api/v1/evaluation-runs/{run_a.id}/samples", params={"query": "problem 2"}).json()
    assert searched["total_items"] == 11

    late = client.post(
        _events_url(attempt_a.id),
        json={
            "events": [
                {"type": "progress", "sequence": 6, "occurred_at": _now(), "stage": "publishing", "processed": 1}
            ]
        },
        headers=HEADERS,
    )
    assert late.status_code == 409
    assert late.json()["error"]["code"] == "attempt_finished"
    late_samples = client.post(
        f"/internal/v1/evaluation-attempts/{attempt_a.id}/samples", json={"items": samples[:1]}, headers=HEADERS
    )
    assert late_samples.status_code == 409


def test_task_status_derivation(client: TestClient, session: Session) -> None:
    aime = make_ready_dataset(session, "aime26")
    ifeval = make_ready_dataset(session, "ifeval")
    task = make_task(session)
    run_a = make_run(session, task, aime)
    run_b = make_run(session, task, ifeval)
    attempt_a = make_attempt(session, run_a, token="a", job_name="evaluation-a")
    attempt_b = make_attempt(session, run_b, token="b", job_name="evaluation-b")

    ok = {"type": "completion", "sequence": 1, "occurred_at": _now(), "status": "succeeded", "summary": _summary(0.5)}
    assert (
        client.post(
            _events_url(attempt_a.id), json={"events": [ok]}, headers={"X-Runner-Callback-Token": "a"}
        ).status_code
        == 200
    )
    session.expire_all()
    assert session.get(EvaluationTask, task.id).status == "running"

    failed = {
        "type": "completion",
        "sequence": 1,
        "occurred_at": _now(),
        "status": "failed",
        "error": {"code": "evaluating_failed", "message": "boom"},
        "artifacts_uploaded": True,
    }
    assert (
        client.post(
            _events_url(attempt_b.id), json={"events": [failed]}, headers={"X-Runner-Callback-Token": "b"}
        ).status_code
        == 200
    )
    session.expire_all()
    refreshed = session.get(EvaluationTask, task.id)
    assert refreshed.status == "partial"
    assert refreshed.average_score is None
    assert refreshed.completed_at is not None
    attempt = session.get(EvaluationAttempt, attempt_b.id)
    assert attempt.status == "failed"
    assert attempt.error_code == "evaluating_failed"
    assert attempt.artifacts_uploaded is True

    detail = client.get(f"/api/v1/evaluation-tasks/{task.id}").json()
    assert detail["can_retry"] is True
    retried = client.post(f"/api/v1/evaluation-tasks/{task.id}/retry")
    assert retried.status_code == 202
    run_b_detail = next(run for run in retried.json()["run_details"] if run["id"] == str(run_b.id))
    assert run_b_detail["current_attempt"]["resume_from_attempt_id"] == str(attempt_b.id)
    assert retried.json()["status"] == "running"

    new_attempt = session.get(EvaluationAttempt, uuid.UUID(run_b_detail["current_attempt"]["id"]))
    new_attempt.callback_token_hash = attempt_b.callback_token_hash
    session.commit()
    ok2 = {"type": "completion", "sequence": 1, "occurred_at": _now(), "status": "succeeded", "summary": _summary(0.7)}
    assert (
        client.post(
            _events_url(new_attempt.id), json={"events": [ok2]}, headers={"X-Runner-Callback-Token": "b"}
        ).status_code
        == 200
    )
    session.expire_all()
    refreshed = session.get(EvaluationTask, task.id)
    assert refreshed.status == "succeeded"
    assert float(refreshed.average_score) == 60.0


def test_all_failed_and_completion_validation(client: TestClient, session: Session) -> None:
    aime = make_ready_dataset(session, "aime26")
    task = make_task(session)
    run = make_run(session, task, aime)
    attempt = make_attempt(session, run, token=TOKEN, job_name="evaluation-x")
    bad = {"type": "completion", "sequence": 1, "occurred_at": _now(), "status": "succeeded"}
    assert client.post(_events_url(attempt.id), json={"events": [bad]}, headers=HEADERS).status_code == 422
    failed = {
        "type": "completion",
        "sequence": 1,
        "occurred_at": _now(),
        "status": "failed",
        "error": {"code": "preparing_failed", "message": "no snapshot"},
    }
    assert client.post(_events_url(attempt.id), json={"events": [failed]}, headers=HEADERS).status_code == 200
    session.expire_all()
    assert session.get(EvaluationTask, task.id).status == "failed"
    assert session.get(EvaluationRun, run.id).status == "failed"
