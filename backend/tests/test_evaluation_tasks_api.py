import json
import uuid
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import EvaluationAttempt, EvaluationRun, EvaluationTask, JudgeProfile, SandboxProfile
from tests.conftest import (
    delete_task_secrets,
    make_attempt,
    make_dataset,
    make_ready_dataset,
    make_run,
    make_task,
    set_benchmark_setting,
)


@pytest.fixture(autouse=True)
def _cleanup_secrets(application: FastAPI) -> Iterator[None]:
    yield
    delete_task_secrets(application)


def _payload(dataset_ids: list[str], **overrides) -> dict:
    payload = {
        "name": "Qwen 数学能力评估",
        "model_id": "qwen-test",
        "base_url": "https://api.example.com/compatible-mode/v1/",
        "api_key": "sk-test-key",
        "extra_headers": [{"name": "X-Workspace", "value": "ws-1"}],
        "generation_config": {"temperature": 0.2, "max_tokens": 4096, "reasoning_effort": None},
        "eval_batch_size": 4,
        "datasets": [{"dataset_id": dataset_id} for dataset_id in dataset_ids],
    }
    payload.update(overrides)
    return payload


def test_create_task_resolves_judge_and_sandbox(client: TestClient, session: Session) -> None:
    judge = JudgeProfile(
        id=uuid.uuid4(),
        name="裁判",
        model_id="judge-model",
        base_url="https://judge.example.com/v1",
        eval_type="openai_api",
        secret_name="judge-profile-a",
        api_key_configured=True,
        generation_config={},
        model_args={},
    )
    sandbox = SandboxProfile(
        id=uuid.uuid4(),
        name="沙箱",
        engine="docker",
        base_url="http://host.docker.internal:1234",
        secret_name="sandbox-profile-a",
        api_key_configured=True,
        request_timeout=600,
        default_config={},
    )
    session.add_all([judge, sandbox])
    session.commit()
    simple_qa = make_ready_dataset(session, "simple_qa")
    mbpp = make_ready_dataset(session, "mbpp")
    humaneval = make_ready_dataset(session, "humaneval")
    aime = make_ready_dataset(session, "aime26")
    # 直接把这些评估集标为允许评估，只验证裁判与沙箱的解析规则
    for name in ("simple_qa", "mbpp", "humaneval"):
        set_benchmark_setting(session, name, enabled=True)

    # 需要裁判但没有任何配置
    response = client.post("/api/v1/evaluation-tasks", json=_payload([str(simple_qa.id)]))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "judge_profile_required"
    # 需要沙箱但没有配置
    response = client.post("/api/v1/evaluation-tasks", json=_payload([str(mbpp.id)]))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "sandbox_profile_required"
    # 发起评估时指定裁判与沙箱；aime26 显式要求 llm 策略也需要裁判
    payload = _payload([str(simple_qa.id), str(mbpp.id), str(humaneval.id), str(aime.id)])
    payload["datasets"][0]["judge_profile_id"] = judge.id.__str__()
    payload["datasets"][0]["judge_policy"] = {"strategy": "llm", "repeats": 2}
    payload["datasets"][1]["sandbox_profile_id"] = str(sandbox.id)
    payload["datasets"][2]["sandbox_profile_id"] = str(sandbox.id)
    payload["datasets"][3]["judge_policy"] = {"strategy": "llm"}
    response = client.post("/api/v1/evaluation-tasks", json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "judge_profile_required"
    assert response.json()["error"]["details"] == {"dataset_id": str(aime.id)}
    payload["datasets"][3]["judge_profile_id"] = str(judge.id)
    response = client.post("/api/v1/evaluation-tasks", json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "multiple_sandbox_runs"
    payload["datasets"].pop(2)
    response = client.post("/api/v1/evaluation-tasks", json=payload)
    assert response.status_code == 202, response.text
    runs = {run["dataset"]["benchmark_name"]: run for run in response.json()["run_details"]}
    assert runs["simple_qa"]["judge_profile"]["name"] == "裁判"
    assert runs["simple_qa"]["judge_policy"]["strategy"] == "llm"
    assert runs["simple_qa"]["judge_policy"]["repeats"] == 2
    assert runs["simple_qa"]["sandbox_profile"] is None
    assert runs["mbpp"]["sandbox_profile"]["name"] == "沙箱"
    assert runs["mbpp"]["judge_profile"] is None
    assert runs["aime26"]["judge_profile"]["name"] == "裁判"

    # 评估集默认设置生效，且 extra_params 被冻结到子任务
    set_benchmark_setting(
        session,
        "simple_qa",
        enabled=True,
        judge_profile_id=judge.id,
        judge_policy={
            "strategy": "auto",
            "repeats": 1,
            "position_swap": "auto",
            "aggregation": "mean",
            "min_valid_judges": 1,
        },
    )
    set_benchmark_setting(session, "humaneval", enabled=True, sandbox_profile_id=sandbox.id, extra_params={})
    payload = _payload([str(simple_qa.id), str(humaneval.id)], model_id="another-model")
    response = client.post("/api/v1/evaluation-tasks", json=payload)
    assert response.status_code == 202, response.text
    runs = {run["dataset"]["benchmark_name"]: run for run in response.json()["run_details"]}
    assert runs["simple_qa"]["judge_profile"]["id"] == str(judge.id)
    assert runs["simple_qa"]["judge_policy"]["strategy"] == "auto"
    assert runs["humaneval"]["sandbox_profile"]["id"] == str(sandbox.id)
    assert runs["humaneval"]["judge_profile"] is None


def test_create_task_validations(client: TestClient, session: Session) -> None:
    ready = make_ready_dataset(session, "aime26")
    importing = make_dataset(session, "hmmt26")

    response = client.post("/api/v1/evaluation-tasks", json=_payload([str(uuid.uuid4())]))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "dataset_not_found"

    response = client.post("/api/v1/evaluation-tasks", json=_payload([str(importing.id)]))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "dataset_not_ready"

    response = client.post("/api/v1/evaluation-tasks", json=_payload([str(ready.id)], base_url="ftp://x/v1"))
    assert response.status_code == 422
    response = client.post(
        "/api/v1/evaluation-tasks", json=_payload([str(ready.id)], base_url="https://u:p@api.example.com/v1")
    )
    assert response.status_code == 422
    response = client.post("/api/v1/evaluation-tasks", json=_payload([str(ready.id), str(ready.id)]))
    assert response.status_code == 422
    response = client.post(
        "/api/v1/evaluation-tasks",
        json=_payload([str(ready.id)], extra_headers=[{"name": "Authorization", "value": "Bearer x"}]),
    )
    assert response.status_code == 422
    response = client.post("/api/v1/evaluation-tasks", json=_payload([]))
    assert response.status_code == 422


def test_create_task_success_and_conflict(client: TestClient, session: Session, application: FastAPI) -> None:
    aime = make_ready_dataset(session, "aime26", sample_count=30)
    ifeval = make_ready_dataset(session, "ifeval", sample_count=541)
    payload = _payload([str(aime.id), str(ifeval.id)])
    payload["datasets"][1]["overrides"] = {
        "generation": {"max_tokens": 2048},
        "few_shot_num": 0,
        "system_prompt": "You are precise.",
    }
    response = client.post("/api/v1/evaluation-tasks", json=payload)
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "queued"
    assert body["base_url"] == "https://api.example.com/compatible-mode/v1"
    assert body["api_key_configured"] is True
    assert body["extra_header_names"] == ["X-Workspace"]
    assert body["generation_config"] == {"temperature": 0.2, "max_tokens": 4096}
    assert body["sample_total"] == 571
    assert body["run_count"] == 2
    assert len(body["run_details"]) == 2
    ifeval_run = next(run for run in body["run_details"] if run["dataset"]["benchmark_name"] == "ifeval")
    assert ifeval_run["overrides"] == {
        "generation": {"max_tokens": 2048},
        "few_shot_num": 0,
        "system_prompt": "You are precise.",
    }
    assert ifeval_run["current_attempt"]["status"] == "queued"
    assert ifeval_run["current_attempt"]["job_name"] is None
    assert ifeval_run["attempt_count"] == 1

    task = session.get(EvaluationTask, uuid.UUID(body["id"]))
    secret = application.state.secrets.read(task.secret_name)
    assert secret["EVAL_API_KEY"] == "sk-test-key"
    assert json.loads(secret["EVAL_EXTRA_HEADERS"]) == {"X-Workspace": "ws-1"}

    conflict = client.post("/api/v1/evaluation-tasks", json=_payload([str(aime.id)]))
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "evaluation_already_active"
    assert conflict.json()["error"]["details"]["task_id"] == body["id"]

    other_model = client.post("/api/v1/evaluation-tasks", json=_payload([str(aime.id)], model_id="other-model"))
    assert other_model.status_code == 202

    detail = client.get(f"/api/v1/evaluation-tasks/{body['id']}").json()
    assert detail["runner_image"] == application.state.settings.runner_image
    assert client.get(f"/api/v1/evaluation-tasks/{uuid.uuid4()}").status_code == 404


def test_list_filter_and_summary(client: TestClient, session: Session) -> None:
    aime = make_ready_dataset(session, "aime26")
    ifeval = make_ready_dataset(session, "ifeval")
    running = make_task(session, model_id="model-a", name="running one", status="running")
    make_run(session, running, aime, status="running")
    done = make_task(session, model_id="model-b", name="done one", status="succeeded", average_score=88.5)
    make_run(session, done, ifeval, status="succeeded", score=88.5)
    from app.models import utcnow

    done.completed_at = utcnow()
    session.commit()

    page = client.get("/api/v1/evaluation-tasks").json()
    assert [item["name"] for item in page["items"]] == ["done one", "running one"]
    assert page["items"][0]["runs"][0]["score"] == 88.5
    assert page["items"][0]["average_score"] == 88.5

    running_only = client.get("/api/v1/evaluation-tasks", params={"status": "running"}).json()["items"]
    assert [item["id"] for item in running_only] == [str(running.id)]
    by_dataset = client.get("/api/v1/evaluation-tasks", params={"dataset_id": str(ifeval.id)}).json()["items"]
    assert [item["id"] for item in by_dataset] == [str(done.id)]
    searched = client.get("/api/v1/evaluation-tasks", params={"query": "model-a"}).json()["items"]
    assert [item["id"] for item in searched] == [str(running.id)]
    assert client.get("/api/v1/evaluation-tasks", params={"status": "bogus"}).status_code == 422

    paged = client.get("/api/v1/evaluation-tasks", params={"limit": 1}).json()
    assert paged["has_more"] is True
    rest = client.get("/api/v1/evaluation-tasks", params={"limit": 1, "cursor": paged["next_cursor"]}).json()
    assert [item["id"] for item in rest["items"]] == [str(running.id)]

    summary = client.get("/api/v1/evaluation-tasks/summary").json()
    assert summary == {"running": 1, "queued": 0, "succeeded_today": 1, "partial_today": 0}


def test_cancel_and_retry_queued_task(client: TestClient, session: Session, application: FastAPI) -> None:
    aime = make_ready_dataset(session, "aime26")
    created = client.post("/api/v1/evaluation-tasks", json=_payload([str(aime.id)])).json()
    task_id = created["id"]

    cancelled = client.post(f"/api/v1/evaluation-tasks/{task_id}/cancel")
    assert cancelled.status_code == 202, cancelled.text
    body = cancelled.json()
    assert body["status"] == "cancelled"
    assert body["run_details"][0]["status"] == "cancelled"
    assert body["run_details"][0]["current_attempt"]["status"] == "cancelled"
    assert body["can_retry"] is True
    assert client.post(f"/api/v1/evaluation-tasks/{task_id}/cancel").status_code == 409

    retried = client.post(
        f"/api/v1/evaluation-tasks/{task_id}/retry",
        json={"api_key": "sk-new-key", "extra_headers": []},
    )
    assert retried.status_code == 202, retried.text
    body = retried.json()
    assert body["status"] == "queued"
    run = body["run_details"][0]
    assert run["status"] == "queued"
    assert run["attempt_count"] == 2
    assert run["current_attempt"]["attempt_number"] == 2
    assert run["current_attempt"]["resume_from_attempt_id"] is None
    assert body["api_key_configured"] is True
    assert body["extra_header_names"] == []
    task = session.get(EvaluationTask, uuid.UUID(task_id))
    secret = application.state.secrets.read(task.secret_name)
    assert secret["EVAL_API_KEY"] == "sk-new-key"
    assert json.loads(secret["EVAL_EXTRA_HEADERS"]) == {}

    assert client.post(f"/api/v1/evaluation-tasks/{task_id}/retry").status_code == 409


def test_run_cancel_retry_rules_and_downloads(client: TestClient, session: Session) -> None:
    aime = make_ready_dataset(session, "aime26")
    task = make_task(session, status="succeeded")
    run = make_run(session, task, aime, status="succeeded", score=90.0)
    make_attempt(session, run, status="succeeded", artifacts_uploaded=True)

    assert client.post(f"/api/v1/evaluation-runs/{run.id}/cancel").status_code == 409
    assert client.post(f"/api/v1/evaluation-runs/{run.id}/retry").status_code == 409
    assert client.post(f"/api/v1/evaluation-runs/{uuid.uuid4()}/cancel").status_code == 404

    missing = client.post(f"/api/v1/evaluation-runs/{run.id}/downloads", json={"file": "report"})
    assert missing.status_code == 409
    assert missing.json()["error"]["code"] == "artifact_not_available"

    run.artifacts = [{"kind": "report", "key": "evaluations/a/b/c/work/reports/m/aime26.json", "size_bytes": 10}]
    session.commit()
    download = client.post(f"/api/v1/evaluation-runs/{run.id}/downloads", json={"file": "report"})
    assert download.status_code == 200
    assert "evaluations/a/b/c/work/reports/m/aime26.json" in download.json()["url"]

    failed_task = make_task(session, model_id="model-f", status="failed")
    failed_run = make_run(session, failed_task, aime, status="failed")
    make_attempt(session, failed_run, status="failed", artifacts_uploaded=True)
    retried = client.post(f"/api/v1/evaluation-runs/{failed_run.id}/retry")
    assert retried.status_code == 202, retried.text
    assert retried.json()["status"] == "queued"
    assert retried.json()["current_attempt"]["resume_from_attempt_id"] is not None
    session.expire_all()
    assert session.get(EvaluationTask, failed_task.id).status == "queued"
    attempts = session.query(EvaluationAttempt).filter_by(run_id=failed_run.id).count()
    assert attempts == 2
    assert session.get(EvaluationRun, failed_run.id).attempt_count == 2
