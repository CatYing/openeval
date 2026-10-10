import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import make_dataset, make_import


def test_create_import_rejects_unknown_and_disabled_benchmarks(client: TestClient) -> None:
    response = client.post("/api/v1/dataset-imports", json={"benchmark_name": "not_a_benchmark"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "benchmark_not_found"

    # 未允许发起评估不影响引入，只有快照不兼容的 benchmark 不能引入
    response = client.post("/api/v1/dataset-imports", json={"benchmark_name": "swe_bench_verified"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "benchmark_not_importable"
    assert "oracle" in response.json()["error"]["message"]

    response = client.post("/api/v1/dataset-imports", json={"benchmark_name": "aime26", "tags": ["x" * 40]})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_create_import_conflicts_with_active_import(client: TestClient, session: Session) -> None:
    dataset = make_dataset(session, "aime26")
    active = make_import(session, dataset, status="running")
    response = client.post("/api/v1/dataset-imports", json={"benchmark_name": "aime26"})
    assert response.status_code == 409
    body = response.json()["error"]
    assert body["code"] == "import_already_active"
    assert body["details"] == {"import_id": str(active.id)}


def test_list_imports_filters_and_pagination(client: TestClient, session: Session) -> None:
    aime = make_dataset(session, "aime26")
    ifeval = make_dataset(session, "ifeval")
    first = make_import(session, aime, status="failed", error_code="download_failed", error_message="x")
    second = make_import(session, ifeval, status="succeeded")
    third = make_import(session, aime, status="running", stage="uploading", progress_processed=2, progress_total=5)

    page = client.get("/api/v1/dataset-imports", params={"limit": 2}).json()
    assert [item["id"] for item in page["items"]] == [str(third.id), str(second.id)]
    assert page["has_more"] is True
    rest = client.get("/api/v1/dataset-imports", params={"limit": 2, "cursor": page["next_cursor"]}).json()
    assert [item["id"] for item in rest["items"]] == [str(first.id)]
    assert rest["has_more"] is False

    running = client.get("/api/v1/dataset-imports", params={"status": "running"}).json()["items"]
    assert [item["id"] for item in running] == [str(third.id)]
    assert running[0]["progress"] == {"processed": 2, "total": 5, "unit": None}
    assert running[0]["can_cancel"] is True
    assert running[0]["can_retry"] is False
    assert running[0]["dataset"]["benchmark_name"] == "aime26"

    searched = client.get("/api/v1/dataset-imports", params={"query": "ifeval"}).json()["items"]
    assert [item["id"] for item in searched] == [str(second.id)]

    assert client.get("/api/v1/dataset-imports", params={"status": "bogus"}).status_code == 422
    assert client.get(f"/api/v1/dataset-imports/{uuid.uuid4()}").status_code == 404


def test_cancel_and_retry_reject_wrong_states(client: TestClient, session: Session) -> None:
    dataset = make_dataset(session, "aime26", status="ready", storage_prefix="datasets/a/imports/b/")
    finished = make_import(session, dataset, status="succeeded")
    response = client.post(f"/api/v1/dataset-imports/{finished.id}/cancel")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "import_not_cancellable"
    response = client.post(f"/api/v1/dataset-imports/{finished.id}/retry")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "import_not_retryable"
    assert client.post(f"/api/v1/dataset-imports/{uuid.uuid4()}/cancel").status_code == 404


def test_logs_pagination(client: TestClient, session: Session) -> None:
    dataset = make_dataset(session, "aime26")
    dataset_import = make_import(session, dataset, token="t")
    url = f"/internal/v1/dataset-imports/{dataset_import.id}/events"
    events = [
        {
            "type": "log",
            "sequence": index,
            "occurred_at": "2026-09-18T00:00:00Z",
            "level": "info",
            "message": f"第 {index} 条",
        }
        for index in range(1, 6)
    ]
    assert client.post(url, json={"events": events}, headers={"X-Runner-Callback-Token": "t"}).status_code == 200
    page = client.get(f"/api/v1/dataset-imports/{dataset_import.id}/logs", params={"limit": 2}).json()
    assert [item["sequence"] for item in page["items"]] == [1, 2]
    assert page["has_more"] is True
    page = client.get(
        f"/api/v1/dataset-imports/{dataset_import.id}/logs", params={"limit": 10, "after_sequence": 2}
    ).json()
    assert [item["sequence"] for item in page["items"]] == [3, 4, 5]
    assert page["has_more"] is False
