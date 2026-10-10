import threading
import time
from collections.abc import Iterator

import httpx
import pytest
import uvicorn
from sqlalchemy import text

from app.main import create_app
from app.settings import Settings
from tests.conftest import TRUNCATE_ALL, seed_enabled_benchmarks

pytestmark = pytest.mark.e2e

IMPORT_TIMEOUT_SECONDS = 900


@pytest.fixture(scope="module")
def live_app(settings: Settings):
    # 真实的 uvicorn 服务器，kind 中的 Job 通过 RUNNER_CALLBACK_BASE_URL 回调它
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


@pytest.fixture(scope="module")
def api(live_app, settings: Settings) -> Iterator[httpx.Client]:
    # trust_env=False：不使用本机的代理环境变量访问本地服务
    with httpx.Client(base_url=f"http://127.0.0.1:{settings.app_port}", timeout=30, trust_env=False) as client:
        yield client


def _wait_terminal(api: httpx.Client, import_id: str) -> dict:
    deadline = time.time() + IMPORT_TIMEOUT_SECONDS
    while time.time() < deadline:
        body = api.get(f"/api/v1/dataset-imports/{import_id}").json()
        if body["status"] in ("succeeded", "failed", "cancelled"):
            return body
        time.sleep(3)
    raise TimeoutError(f"引入任务 {import_id} 在 {IMPORT_TIMEOUT_SECONDS} 秒内未结束")


def _logs(api: httpx.Client, import_id: str) -> list[dict]:
    return api.get(f"/api/v1/dataset-imports/{import_id}/logs", params={"limit": 5000}).json()["items"]


def test_import_aime26_end_to_end(api: httpx.Client, live_app) -> None:
    response = api.post("/api/v1/dataset-imports", json={"benchmark_name": "aime26", "tags": ["Math", "e2e"]})
    assert response.status_code == 202, response.text
    created = response.json()
    assert created["status"] == "queued"
    assert live_app.state.jobs.job_state(created["job_name"]) == "active"

    finished = _wait_terminal(api, created["id"])
    assert finished["status"] == "succeeded", _logs(api, created["id"])
    assert finished["stage"] == "publishing"
    assert finished["started_at"] is not None
    assert finished["can_cancel"] is False

    stages = {item["stage"] for item in _logs(api, created["id"])}
    assert {"resolving_source", "downloading", "validating", "uploading", "publishing"} <= stages

    dataset = api.get(f"/api/v1/datasets/{created['dataset']['id']}").json()
    assert dataset["status"] == "ready"
    assert dataset["sample_count"] == 30
    assert dataset["split_counts"] == [{"split": "test", "sample_count": 30}]
    assert {"subset", "id", "input", "target"} <= {column["name"] for column in dataset["columns"]}
    assert dataset["sample_preview"][0]["target"]
    assert len(dataset["sample_preview"]) == 20
    assert dataset["evalscope_version"] == "1.11.0"
    assert dataset["tags"] == ["Math", "e2e"]
    assert dataset["download_available"] is True
    assert dataset["latest_import"]["id"] == created["id"]

    storage = live_app.state.storage
    keys = storage.list_keys(dataset["storage_prefix"])
    assert f"{dataset['storage_prefix']}manifest.json" in keys
    assert any(key.endswith(".jsonl") for key in keys)

    download = api.post(f"/api/v1/datasets/{dataset['id']}/downloads", json={"file": "manifest"}).json()
    manifest = httpx.get(download["url"], timeout=30, trust_env=False).json()
    assert manifest["benchmark_name"] == "aime26"
    assert manifest["file_count"] == len(keys) - 1

    catalog = api.get("/api/v1/evalscope/benchmarks").json()["items"]
    aime = next(item for item in catalog if item["benchmark_name"] == "aime26")
    assert aime["dataset"] == {"id": dataset["id"], "status": "ready"}


def test_conflict_cancel_and_retry(api: httpx.Client, live_app) -> None:
    first = api.post("/api/v1/dataset-imports", json={"benchmark_name": "hmmt26"})
    assert first.status_code == 202, first.text
    first_id = first.json()["id"]

    duplicate = api.post("/api/v1/dataset-imports", json={"benchmark_name": "hmmt26"})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["details"] == {"import_id": first_id}

    cancelled = api.post(f"/api/v1/dataset-imports/{first_id}/cancel")
    assert cancelled.status_code == 202, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["can_retry"] is True
    dataset_id = cancelled.json()["dataset"]["id"]
    assert api.get(f"/api/v1/datasets/{dataset_id}").json()["status"] == "failed"

    deadline = time.time() + 60
    while live_app.state.jobs.job_state(first.json()["job_name"]) != "missing":
        assert time.time() < deadline, "取消后的 Job 未被删除"
        time.sleep(2)

    retried = api.post(f"/api/v1/dataset-imports/{first_id}/retry")
    assert retried.status_code == 202, retried.text
    assert retried.json()["retry_of_import_id"] == first_id
    finished = _wait_terminal(api, retried.json()["id"])
    assert finished["status"] == "succeeded", _logs(api, retried.json()["id"])
    dataset = api.get(f"/api/v1/datasets/{dataset_id}").json()
    assert dataset["status"] == "ready"
    assert dataset["sample_count"] == 33
    assert dataset["split_counts"] == [{"split": "train", "sample_count": 33}]

    # 重新引入成功后旧的存储前缀被清理
    old_prefix = dataset["storage_prefix"]
    again = api.post("/api/v1/dataset-imports", json={"benchmark_name": "hmmt26"})
    assert again.status_code == 202, again.text
    assert api.get(f"/api/v1/datasets/{dataset_id}").json()["status"] == "importing"
    finished = _wait_terminal(api, again.json()["id"])
    assert finished["status"] == "succeeded", _logs(api, again.json()["id"])
    dataset = api.get(f"/api/v1/datasets/{dataset_id}").json()
    assert dataset["storage_prefix"] != old_prefix
    assert live_app.state.storage.list_keys(old_prefix) == []
    assert live_app.state.storage.list_keys(dataset["storage_prefix"])


@pytest.mark.parametrize("benchmark_name,expected_count", [("ifeval", 541), ("ifbench", 300), ("gpqa_diamond", 198)])
def test_import_remaining_benchmarks(api: httpx.Client, benchmark_name: str, expected_count: int) -> None:
    response = api.post("/api/v1/dataset-imports", json={"benchmark_name": benchmark_name})
    assert response.status_code == 202, response.text
    finished = _wait_terminal(api, response.json()["id"])
    assert finished["status"] == "succeeded", _logs(api, response.json()["id"])
    dataset = api.get(f"/api/v1/datasets/{finished['dataset']['id']}").json()
    assert dataset["status"] == "ready"
    assert dataset["sample_count"] == expected_count
