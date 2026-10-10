import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import make_dataset, make_import, set_benchmark_setting


def test_list_datasets_pagination_and_filters(client: TestClient, session: Session) -> None:
    base = datetime(2026, 9, 1, tzinfo=UTC)
    names = ["aime26", "hmmt26", "ifbench", "ifeval", "gpqa_diamond"]
    for index, name in enumerate(names):
        make_dataset(
            session,
            name,
            status="ready" if index % 2 == 0 else "failed",
            tags=["Math"] if index < 2 else ["Instruction"],
            created_at=base + timedelta(minutes=index),
        )

    # 允许发起评估的排在前面（组内按创建时间倒序），其余排在后面
    set_benchmark_setting(session, "aime26", enabled=True)
    set_benchmark_setting(session, "ifbench", enabled=True)
    for name in ("hmmt26", "ifeval", "gpqa_diamond"):
        set_benchmark_setting(session, name, enabled=False)

    first = client.get("/api/v1/datasets", params={"limit": 2}).json()
    assert [item["benchmark_name"] for item in first["items"]] == ["ifbench", "aime26"]
    assert [item["evaluation_enabled"] for item in first["items"]] == [True, True]
    assert first["has_more"] is True
    second = client.get("/api/v1/datasets", params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert [item["benchmark_name"] for item in second["items"]] == ["gpqa_diamond", "ifeval"]
    assert [item["evaluation_enabled"] for item in second["items"]] == [False, False]
    third = client.get("/api/v1/datasets", params={"limit": 2, "cursor": second["next_cursor"]}).json()
    assert [item["benchmark_name"] for item in third["items"]] == ["hmmt26"]
    assert third["has_more"] is False
    assert third["next_cursor"] is None

    allowed = client.get("/api/v1/datasets", params={"evaluation_enabled": "true"}).json()
    assert [item["benchmark_name"] for item in allowed["items"]] == ["ifbench", "aime26"]
    blocked = client.get("/api/v1/datasets", params={"evaluation_enabled": "false", "limit": 2}).json()
    assert [item["benchmark_name"] for item in blocked["items"]] == ["gpqa_diamond", "ifeval"]
    assert blocked["has_more"] is True
    rest = client.get(
        "/api/v1/datasets", params={"evaluation_enabled": "false", "limit": 2, "cursor": blocked["next_cursor"]}
    ).json()
    assert [item["benchmark_name"] for item in rest["items"]] == ["hmmt26"]

    ready = client.get("/api/v1/datasets", params={"status": "ready"}).json()
    assert {item["benchmark_name"] for item in ready["items"]} == {"aime26", "ifbench", "gpqa_diamond"}

    math = client.get("/api/v1/datasets", params={"tag": "Math"}).json()
    assert {item["benchmark_name"] for item in math["items"]} == {"aime26", "hmmt26"}

    searched = client.get("/api/v1/datasets", params={"query": "IFEVAL"}).json()
    assert [item["benchmark_name"] for item in searched["items"]] == ["ifeval"]

    assert client.get("/api/v1/datasets", params={"status": "bogus"}).status_code == 422
    assert client.get("/api/v1/datasets", params={"cursor": "not-a-cursor"}).status_code == 400


def test_dataset_tags(client: TestClient, session: Session) -> None:
    make_dataset(session, "aime26", tags=["Math", "Reasoning"])
    make_dataset(session, "ifeval", tags=["Instruction", "Math"])
    response = client.get("/api/v1/dataset-tags")
    assert response.json() == {"tags": ["Instruction", "Math", "Reasoning"]}


def test_dataset_detail_and_latest_import(client: TestClient, session: Session) -> None:
    dataset = make_dataset(
        session,
        "aime26",
        status="ready",
        storage_prefix="datasets/x/imports/y/",
        sample_count=30,
        split_counts=[{"split": "test", "sample_count": 30}],
        columns=[{"name": "problem", "data_type": "string"}],
        sample_preview=[{"problem": "1+1", "answer": "2"}],
    )
    dataset_import = make_import(session, dataset, status="succeeded", stage="publishing")
    response = client.get(f"/api/v1/datasets/{dataset.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["download_available"] is True
    assert body["split_counts"] == [{"split": "test", "sample_count": 30}]
    assert body["columns"] == [{"name": "problem", "data_type": "string"}]
    assert body["sample_preview"] == [{"problem": "1+1", "answer": "2"}]
    assert body["latest_import"]["id"] == str(dataset_import.id)
    assert body["latest_import"]["status"] == "succeeded"

    listed = client.get("/api/v1/datasets").json()["items"][0]
    assert listed["latest_import"]["id"] == str(dataset_import.id)

    assert client.get(f"/api/v1/datasets/{uuid.uuid4()}").status_code == 404


def test_update_dataset(client: TestClient, session: Session) -> None:
    dataset = make_dataset(session, "aime26")
    response = client.patch(
        f"/api/v1/datasets/{dataset.id}",
        json={"description": "新的简介", "tags": [" Math ", "math", "Reasoning", ""]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["description"] == "新的简介"
    assert body["tags"] == ["Math", "Reasoning"]

    too_long = client.patch(f"/api/v1/datasets/{dataset.id}", json={"tags": ["x" * 33]})
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "validation_error"
    too_many = client.patch(f"/api/v1/datasets/{dataset.id}", json={"tags": [f"t{i}" for i in range(21)]})
    assert too_many.status_code == 422


def test_download_requires_ready_dataset(client: TestClient, session: Session) -> None:
    dataset = make_dataset(session, "aime26")
    response = client.post(f"/api/v1/datasets/{dataset.id}/downloads", json={"file": "manifest"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "dataset_not_ready"

    ready = make_dataset(session, "ifeval", status="ready", storage_prefix="datasets/a/imports/b/")
    response = client.post(f"/api/v1/datasets/{ready.id}/downloads", json={"file": "manifest"})
    assert response.status_code == 200
    assert "datasets/a/imports/b/manifest.json" in response.json()["url"]
    assert "X-Amz-Signature" in response.json()["url"]
