import threading
import time
from collections.abc import Iterator

import httpx
import pytest
import uvicorn
from sqlalchemy import text

from app.main import create_app
from app.settings import Settings
from tests.conftest import TRUNCATE_ALL, delete_task_secrets, seed_enabled_benchmarks
from tests.credentials import load_model_credentials

pytestmark = pytest.mark.e2e

TASK_TIMEOUT_SECONDS = 1800
TERMINAL = ("succeeded", "partial", "failed", "cancelled")


@pytest.fixture(scope="module")
def live_app(settings: Settings):
    app = create_app(settings, start_watcher=True)
    with app.state.engine.begin() as connection:
        connection.execute(text(TRUNCATE_ALL))
    seed_enabled_benchmarks(app.state.engine)
    config = uvicorn.Config(app, host="0.0.0.0", port=settings.app_port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 30
    while not server.started:
        if time.time() > deadline:
            raise RuntimeError("uvicorn 未能在 30 秒内启动")
        time.sleep(0.2)
    yield app
    server.should_exit = True
    thread.join(timeout=30)
    delete_task_secrets(app)


@pytest.fixture(scope="module")
def api(live_app, settings: Settings) -> Iterator[httpx.Client]:
    with httpx.Client(base_url=f"http://127.0.0.1:{settings.app_port}", timeout=60, trust_env=False) as client:
        yield client


@pytest.fixture(scope="module")
def aime_dataset(api: httpx.Client) -> dict:
    response = api.post("/api/v1/dataset-imports", json={"benchmark_name": "aime26"})
    assert response.status_code == 202, response.text
    import_id = response.json()["id"]
    deadline = time.time() + 600
    while time.time() < deadline:
        body = api.get(f"/api/v1/dataset-imports/{import_id}").json()
        if body["status"] in ("succeeded", "failed", "cancelled"):
            assert body["status"] == "succeeded", body
            break
        time.sleep(3)
    dataset = api.get(f"/api/v1/datasets/{response.json()['dataset']['id']}").json()
    assert dataset["status"] == "ready"
    return dataset


def _wait_task(api: httpx.Client, task_id: str, timeout: float = TASK_TIMEOUT_SECONDS) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = api.get(f"/api/v1/evaluation-tasks/{task_id}").json()
        if body["status"] in TERMINAL:
            return body
        time.sleep(5)
    raise TimeoutError(f"评估任务 {task_id} 在 {timeout} 秒内未结束")


def _attempt_logs(api: httpx.Client, run: dict, attempt_id: str) -> list[dict]:
    return api.get(f"/api/v1/evaluation-runs/{run['id']}/attempts/{attempt_id}/logs", params={"limit": 5000}).json()[
        "items"
    ]


def _task_payload(credentials, dataset_id: str, **overrides) -> dict:
    payload = {
        "name": "aime26 端到端评估",
        "model_id": credentials.model_id,
        "base_url": credentials.base_url,
        "api_key": credentials.api_key,
        "extra_headers": [],
        "generation_config": {"temperature": 0.0},
        "eval_batch_size": 8,
        "datasets": [{"dataset_id": dataset_id}],
    }
    payload.update(overrides)
    return payload


def test_connection_test_uses_real_endpoint(api: httpx.Client) -> None:
    credentials = load_model_credentials()
    response = api.post(
        "/api/v1/evaluation-connections/test",
        json={
            "model_id": credentials.model_id,
            "base_url": credentials.base_url,
            "api_key": credentials.api_key,
            "extra_headers": [],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is True, body
    assert body["latency_ms"] > 0

    wrong = api.post(
        "/api/v1/evaluation-connections/test",
        json={"model_id": credentials.model_id, "base_url": credentials.base_url, "api_key": "wrong-key"},
    ).json()
    assert wrong["ok"] is False
    assert wrong["error"]


def test_evaluate_aime26_end_to_end(api: httpx.Client, live_app, aime_dataset: dict) -> None:
    credentials = load_model_credentials()
    created = api.post("/api/v1/evaluation-tasks", json=_task_payload(credentials, aime_dataset["id"]))
    assert created.status_code == 202, created.text
    task = created.json()
    assert task["status"] == "queued"

    finished = _wait_task(api, task["id"])
    run = finished["run_details"][0]
    attempt = run["current_attempt"]
    assert finished["status"] == "succeeded", _attempt_logs(api, run, attempt["id"])
    assert run["status"] == "succeeded"
    assert run["attempt_count"] == 1
    assert attempt["job_name"] is not None
    assert run["score"] is not None and 0 <= run["score"] <= 100
    assert run["primary_metric"] == "accuracy"
    assert run["sample_total"] == 30
    assert run["sample_processed"] + run["sample_errored"] == 30
    assert run["execution_summary"]["requested"] == 30
    assert {"report", "predictions", "reviews", "log", "config"} <= set(run["artifact_kinds"])
    assert run["evalscope_version"] == "1.11.0"
    assert finished["average_score"] == run["score"]
    assert finished["completed_at"] is not None

    logs = _attempt_logs(api, run, attempt["id"])
    sources = {item["source"] for item in logs}
    assert sources == {"runner", "evalscope"}
    stages = {item["stage"] for item in logs}
    assert {"preparing", "evaluating", "uploading", "publishing"} <= stages

    samples = api.get(f"/api/v1/evaluation-runs/{run['id']}/samples", params={"page_size": 50}).json()
    assert samples["total_items"] == run["sample_processed"]
    assert (
        samples["counts"]["passed"] + samples["counts"]["partial"] + samples["counts"]["failed"]
        == samples["total_items"]
    )
    first = samples["items"][0]
    assert first["input_text"]
    assert first["prediction"]
    assert first["result"] in ("passed", "partial", "failed")

    keys = live_app.state.storage.list_keys(f"evaluations/{task['id']}/{run['id']}/{attempt['id']}/work/")
    assert any("/reports/" in key for key in keys)
    assert any("/predictions/" in key for key in keys)
    download = api.post(f"/api/v1/evaluation-runs/{run['id']}/downloads", json={"file": "report"}).json()
    report = httpx.get(download["url"], timeout=30, trust_env=False).json()
    assert report["dataset_name"] == "aime26"

    listed = api.get("/api/v1/evaluation-tasks", params={"dataset_id": aime_dataset["id"]}).json()["items"]
    assert [item["id"] for item in listed] == [task["id"]]
    assert listed[0]["runs"][0]["score"] == run["score"]
    summary = api.get("/api/v1/evaluation-tasks/summary").json()
    assert summary["succeeded_today"] >= 1

    board = api.post(
        "/api/v1/leaderboards",
        json={"name": "aime26 榜单", "description": "端到端验证", "dataset_ids": [aime_dataset["id"]]},
    )
    assert board.status_code == 201, board.text
    ranking = api.get(f"/api/v1/leaderboards/{board.json()['id']}/rankings").json()
    top = ranking["items"][0]
    assert top["model_id"] == credentials.model_id
    assert top["rank"] == 1
    assert top["average_score"] == run["score"]
    assert top["dataset_scores"][0]["task_id"] == task["id"]
    assert api.get(f"/api/v1/leaderboards/{board.json()['id']}").json()["ranked_model_count"] == 1


def test_failed_credentials_then_retry_resumes(api: httpx.Client, aime_dataset: dict) -> None:
    credentials = load_model_credentials()
    created = api.post(
        "/api/v1/evaluation-tasks",
        json=_task_payload(credentials, aime_dataset["id"], name="错误凭据后重试", api_key="wrong-key"),
    )
    assert created.status_code == 202, created.text
    task_id = created.json()["id"]
    finished = _wait_task(api, task_id)
    run = finished["run_details"][0]
    first_attempt = run["current_attempt"]
    assert finished["status"] == "failed", _attempt_logs(api, run, first_attempt["id"])
    assert first_attempt["error"]["code"] == "no_successful_samples"
    assert first_attempt["artifacts_uploaded"] is True

    # 重试时同时把并发数从 8 调到 4：缓存指纹变化，runner 要自动改用 rerun_review 续跑
    retried = api.post(
        f"/api/v1/evaluation-tasks/{task_id}/retry", json={"api_key": credentials.api_key, "eval_batch_size": 4}
    )
    assert retried.status_code == 202, retried.text
    assert retried.json()["status"] == "queued"
    retried_run = retried.json()["run_details"][0]
    second_attempt = retried_run["current_attempt"]
    assert second_attempt["attempt_number"] == 2
    assert second_attempt["resume_from_attempt_id"] == first_attempt["id"]
    assert retried_run["overrides"]["eval_batch_size"] == 4

    finished = _wait_task(api, task_id)
    run = finished["run_details"][0]
    assert finished["status"] == "succeeded", _attempt_logs(api, run, second_attempt["id"])
    assert run["attempt_count"] == 2
    assert run["score"] is not None
    logs = _attempt_logs(api, run, second_attempt["id"])
    assert any("续跑" in item["message"] for item in logs)
    assert any("重新判分" in item["message"] for item in logs if item["source"] == "runner")
    assert any("并发 4" in item["message"] for item in logs if item["source"] == "runner")
    assert any("cache" in item["message"] for item in logs if item["source"] == "evalscope")


def test_cancel_running_task(api: httpx.Client, live_app, aime_dataset: dict) -> None:
    credentials = load_model_credentials()
    created = api.post("/api/v1/evaluation-tasks", json=_task_payload(credentials, aime_dataset["id"], name="取消测试"))
    assert created.status_code == 202, created.text
    task_id = created.json()["id"]

    deadline = time.time() + 300
    while time.time() < deadline:
        body = api.get(f"/api/v1/evaluation-tasks/{task_id}").json()
        if body["status"] == "running" and body["run_details"][0]["current_attempt"]["job_name"]:
            break
        time.sleep(3)
    else:
        raise TimeoutError("任务未进入运行状态")

    cancelled = api.post(f"/api/v1/evaluation-tasks/{task_id}/cancel")
    assert cancelled.status_code == 202, cancelled.text
    body = cancelled.json()
    assert body["status"] == "cancelled"
    run = body["run_details"][0]
    assert run["status"] == "cancelled"
    assert run["current_attempt"]["status"] == "cancelled"
    job_name = run["current_attempt"]["job_name"]
    deadline = time.time() + 60
    while live_app.state.jobs.job_state(job_name) != "missing":
        assert time.time() < deadline, "取消后的 Job 未被删除"
        time.sleep(2)
    assert api.get("/api/v1/evaluation-tasks", params={"status": "cancelled"}).json()["items"][0]["id"] == task_id


def test_evaluate_with_llm_judge(api: httpx.Client, aime_dataset: dict) -> None:
    credentials = load_model_credentials()
    profile = api.post(
        "/api/v1/judge-profiles",
        json={
            "name": "端到端裁判",
            "model_id": credentials.model_id,
            "base_url": credentials.base_url,
            "api_key": credentials.api_key,
            "generation_config": {"temperature": 0.0},
        },
    )
    assert profile.status_code == 201, profile.text
    judge_id = profile.json()["id"]
    checked = api.post(f"/api/v1/judge-profiles/{judge_id}/test").json()
    assert checked["ok"] is True, checked

    created = api.post(
        "/api/v1/evaluation-tasks",
        json=_task_payload(
            credentials,
            aime_dataset["id"],
            name="aime26 裁判评估",
            datasets=[
                {"dataset_id": aime_dataset["id"], "judge_profile_id": judge_id, "judge_policy": {"strategy": "llm"}}
            ],
        ),
    )
    assert created.status_code == 202, created.text
    task = created.json()
    run = task["run_details"][0]
    assert run["judge_profile"] == {"id": judge_id, "name": "端到端裁判"}
    assert run["judge_policy"]["strategy"] == "llm"
    assert run["sandbox_profile"] is None

    finished = _wait_task(api, task["id"])
    run = finished["run_details"][0]
    attempt = run["current_attempt"]
    logs = _attempt_logs(api, run, attempt["id"])
    assert finished["status"] == "succeeded", logs
    assert run["score"] is not None and 0 <= run["score"] <= 100
    assert run["sample_total"] == 30
    runner_logs = [item["message"] for item in logs if item["source"] == "runner"]
    assert any("裁判模型" in message and "llm" in message for message in runner_logs)
    samples = api.get(f"/api/v1/evaluation-runs/{run['id']}/samples", params={"page_size": 50}).json()
    assert samples["total_items"] == run["sample_processed"]

    in_use = api.delete(f"/api/v1/judge-profiles/{judge_id}")
    assert in_use.status_code == 409, in_use.text
    assert in_use.json()["error"]["details"]["runs"] == 1


def test_evaluate_humaneval_with_sandbox(api: httpx.Client, live_app) -> None:
    credentials = load_model_credentials()
    profile = api.post(
        "/api/v1/sandbox-profiles",
        json={
            "name": "本机沙箱",
            "engine": "docker",
            "base_url": "http://host.docker.internal:1234",
            "check_url": "http://127.0.0.1:1234",
            "api_key": "sandbox-local-only",
            "request_timeout": 600,
        },
    )
    assert profile.status_code == 201, profile.text
    sandbox_id = profile.json()["id"]
    checked = api.post(f"/api/v1/sandbox-profiles/{sandbox_id}/check").json()
    assert checked["ok"] is True, checked

    settings = api.patch(
        "/api/v1/benchmarks/humaneval/settings", json={"enabled": True, "sandbox_profile_id": sandbox_id}
    )
    assert settings.status_code == 200, settings.text
    assert settings.json()["settings"]["enabled"] is True
    assert settings.json()["settings"]["sandbox_profile"]["id"] == sandbox_id

    imported = api.post("/api/v1/dataset-imports", json={"benchmark_name": "humaneval"})
    assert imported.status_code == 202, imported.text
    import_id = imported.json()["id"]
    deadline = time.time() + 600
    while time.time() < deadline:
        body = api.get(f"/api/v1/dataset-imports/{import_id}").json()
        if body["status"] in ("succeeded", "failed", "cancelled"):
            assert body["status"] == "succeeded", body
            break
        time.sleep(3)
    dataset = api.get(f"/api/v1/datasets/{imported.json()['dataset']['id']}").json()
    assert dataset["status"] == "ready"
    assert dataset["sample_count"] == 164

    created = api.post(
        "/api/v1/evaluation-tasks",
        json=_task_payload(credentials, dataset["id"], name="humaneval 沙箱评估", eval_batch_size=16),
    )
    assert created.status_code == 202, created.text
    task = created.json()
    run = task["run_details"][0]
    assert run["sandbox_profile"] == {"id": sandbox_id, "name": "本机沙箱"}
    assert run["judge_profile"] is None

    # 164 个代码样本经沙箱执行，推理模型生成较慢，给足一小时
    finished = _wait_task(api, task["id"], timeout=3600)
    run = finished["run_details"][0]
    attempt = run["current_attempt"]
    logs = _attempt_logs(api, run, attempt["id"])
    assert finished["status"] == "succeeded", logs
    assert run["primary_metric"] == "accuracy"
    # 沙箱失效时正确代码也会被判错，得分会掉到三成左右，这里要求明显高于该水平
    assert run["score"] is not None and 60 < run["score"] <= 100, run["score"]
    assert run["sample_total"] == 164
    runner_logs = [item["message"] for item in logs if item["source"] == "runner"]
    assert any("沙箱服务 http://host.docker.internal:1234" in message for message in runner_logs)
    samples = api.get(f"/api/v1/evaluation-runs/{run['id']}/samples", params={"page_size": 20}).json()
    assert samples["counts"]["passed"] > 0
    assert samples["items"][0]["prediction"]

    in_use = api.delete(f"/api/v1/sandbox-profiles/{sandbox_id}")
    assert in_use.status_code == 409
    assert in_use.json()["error"]["code"] == "sandbox_profile_in_use"
