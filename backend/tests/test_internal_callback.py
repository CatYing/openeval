import uuid
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Dataset, DatasetImport
from tests.conftest import make_dataset, make_import

TOKEN = "runner-token"
HEADERS = {"X-Runner-Callback-Token": TOKEN}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _summary(manifest_key: str) -> dict:
    return {
        "sample_count": 30,
        "split_counts": [{"split": "test", "sample_count": 30}],
        "columns": [{"name": "problem", "data_type": "string"}, {"name": "answer", "data_type": "string"}],
        "sample_preview": [{"problem": "Find x", "answer": "7"}],
        "total_size_bytes": 12345,
        "file_count": 2,
        "content_sha256": "a" * 64,
        "evalscope_version": "1.11.0",
        "manifest_key": manifest_key,
    }


def test_input_requires_valid_token(client: TestClient, session: Session, application: FastAPI) -> None:
    dataset = make_dataset(session, "aime26")
    dataset_import = make_import(session, dataset, token=TOKEN)
    url = f"/internal/v1/dataset-imports/{dataset_import.id}/input"
    assert client.get(url).status_code == 422
    assert client.get(url, headers={"X-Runner-Callback-Token": "wrong"}).status_code == 401
    assert client.get(f"/internal/v1/dataset-imports/{uuid.uuid4()}/input", headers=HEADERS).status_code == 401
    response = client.get(url, headers=HEADERS)
    assert response.status_code == 200
    body = response.json()
    assert body["benchmark_name"] == "aime26"
    assert body["source_dataset_id"] == "evalscope/aime26"
    assert body["output"]["bucket"] == application.state.settings.s3_bucket
    assert body["output"]["storage_prefix"] == f"datasets/{dataset.id}/imports/{dataset_import.id}/"


def test_progress_and_logs_update_import(client: TestClient, session: Session) -> None:
    dataset = make_dataset(session, "aime26")
    dataset_import = make_import(session, dataset, token=TOKEN)
    url = f"/internal/v1/dataset-imports/{dataset_import.id}/events"
    events = [
        {"type": "progress", "sequence": 1, "occurred_at": _now(), "stage": "downloading", "processed": 0},
        {
            "type": "log",
            "sequence": 2,
            "occurred_at": _now(),
            "level": "info",
            "stage": "downloading",
            "message": "开始下载",
        },
        {
            "type": "progress",
            "sequence": 3,
            "occurred_at": _now(),
            "stage": "uploading",
            "processed": 3,
            "total": 10,
            "unit": "files",
        },
    ]
    response = client.post(url, json={"events": events}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json() == {"accepted_through_sequence": 3, "import_status": "running"}

    detail = client.get(f"/api/v1/dataset-imports/{dataset_import.id}").json()
    assert detail["status"] == "running"
    assert detail["stage"] == "uploading"
    assert detail["progress"] == {"processed": 3, "total": 10, "unit": "files"}
    assert detail["started_at"] is not None
    assert detail["can_cancel"] is True

    logs = client.get(f"/api/v1/dataset-imports/{dataset_import.id}/logs").json()
    assert [item["message"] for item in logs["items"]] == ["开始下载"]
    assert logs["items"][0]["sequence"] == 2

    # 重复提交同样的序号会被跳过
    response = client.post(url, json={"events": events[:2]}, headers=HEADERS)
    assert response.json()["accepted_through_sequence"] == 3
    logs = client.get(f"/api/v1/dataset-imports/{dataset_import.id}/logs").json()
    assert len(logs["items"]) == 1

    # 序号必须递增
    bad = client.post(url, json={"events": [events[2], events[1]]}, headers=HEADERS)
    assert bad.status_code == 422


def test_success_completion_publishes_dataset_and_deletes_old_prefix(
    client: TestClient, session: Session, application: FastAPI
) -> None:
    storage = application.state.storage
    old_prefix = f"datasets/{uuid.uuid4()}/imports/{uuid.uuid4()}/"
    storage.client.put_object(Bucket=storage.bucket, Key=f"{old_prefix}manifest.json", Body=b"{}")
    storage.client.put_object(Bucket=storage.bucket, Key=f"{old_prefix}snapshot/a.parquet", Body=b"x")
    dataset = make_dataset(session, "aime26", status="importing", storage_prefix=old_prefix)
    dataset_import = make_import(session, dataset, token=TOKEN, status="running")
    new_prefix = f"datasets/{dataset.id}/imports/{dataset_import.id}/"
    url = f"/internal/v1/dataset-imports/{dataset_import.id}/events"
    events = [
        {
            "type": "completion",
            "sequence": 5,
            "occurred_at": _now(),
            "status": "succeeded",
            "summary": _summary(f"{new_prefix}manifest.json"),
            "error": None,
        }
    ]
    response = client.post(url, json={"events": events}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["import_status"] == "succeeded"

    session.expire_all()
    refreshed = session.get(Dataset, dataset.id)
    assert refreshed.status == "ready"
    assert refreshed.storage_prefix == new_prefix
    assert refreshed.sample_count == 30
    assert refreshed.columns[0]["name"] == "problem"
    assert refreshed.evalscope_version == "1.11.0"
    assert refreshed.imported_at is not None
    assert storage.list_keys(old_prefix) == []

    # 终态后拒绝新的事件
    late = client.post(
        url,
        json={"events": [{"type": "log", "sequence": 6, "occurred_at": _now(), "level": "info", "message": "x"}]},
        headers=HEADERS,
    )
    assert late.status_code == 409
    assert late.json()["error"]["code"] == "import_finished"
    assert client.get(f"/internal/v1/dataset-imports/{dataset_import.id}/input", headers=HEADERS).status_code == 200


def test_failed_completion_keeps_previous_snapshot(client: TestClient, session: Session) -> None:
    dataset = make_dataset(session, "aime26", status="importing", storage_prefix="datasets/old/imports/old/")
    dataset_import = make_import(session, dataset, token=TOKEN, status="running")
    url = f"/internal/v1/dataset-imports/{dataset_import.id}/events"
    events = [
        {
            "type": "completion",
            "sequence": 1,
            "occurred_at": _now(),
            "status": "failed",
            "summary": None,
            "error": {"code": "download_failed", "message": "网络不可达"},
        }
    ]
    response = client.post(url, json={"events": events}, headers=HEADERS)
    assert response.status_code == 200
    session.expire_all()
    assert session.get(Dataset, dataset.id).status == "ready"
    refreshed_import = session.get(DatasetImport, dataset_import.id)
    assert refreshed_import.status == "failed"
    assert refreshed_import.error_code == "download_failed"
    detail = client.get(f"/api/v1/dataset-imports/{dataset_import.id}").json()
    assert detail["error"] == {"code": "download_failed", "message": "网络不可达"}
    assert detail["can_retry"] is True


def test_failed_completion_without_snapshot_marks_dataset_failed(client: TestClient, session: Session) -> None:
    dataset = make_dataset(session, "hmmt26", status="importing")
    dataset_import = make_import(session, dataset, token=TOKEN)
    url = f"/internal/v1/dataset-imports/{dataset_import.id}/events"
    events = [
        {
            "type": "completion",
            "sequence": 1,
            "occurred_at": _now(),
            "status": "failed",
            "error": {"code": "validation_failed", "message": "adapter 无法加载"},
        }
    ]
    assert client.post(url, json={"events": events}, headers=HEADERS).status_code == 200
    session.expire_all()
    assert session.get(Dataset, dataset.id).status == "failed"


def test_completion_payload_validation(client: TestClient, session: Session) -> None:
    dataset = make_dataset(session, "aime26")
    dataset_import = make_import(session, dataset, token=TOKEN)
    url = f"/internal/v1/dataset-imports/{dataset_import.id}/events"
    missing_summary = {"type": "completion", "sequence": 1, "occurred_at": _now(), "status": "succeeded"}
    assert client.post(url, json={"events": [missing_summary]}, headers=HEADERS).status_code == 422
    missing_error = {"type": "completion", "sequence": 1, "occurred_at": _now(), "status": "failed"}
    assert client.post(url, json={"events": [missing_error]}, headers=HEADERS).status_code == 422
    assert client.post(url, json={"events": []}, headers=HEADERS).status_code == 422
