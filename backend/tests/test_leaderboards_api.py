import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Dataset, EvaluationRun
from tests.conftest import make_dataset, make_ready_dataset, make_run, make_task


def _succeeded(
    session: Session, model_id: str, dataset: Dataset, score: float, completed_at: datetime
) -> EvaluationRun:
    task = make_task(session, model_id=model_id, status="succeeded")
    return make_run(
        session,
        task,
        dataset,
        status="succeeded",
        score=score,
        primary_metric="accuracy",
        completed_at=completed_at,
        sample_processed=dataset.sample_count or 0,
    )


def _create(client: TestClient, name: str, dataset_ids: list[uuid.UUID], description: str = "简介") -> dict:
    response = client.post(
        "/api/v1/leaderboards",
        json={"name": name, "description": description, "dataset_ids": [str(item) for item in dataset_ids]},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_leaderboard_crud_and_validation(client: TestClient, session: Session) -> None:
    aime = make_ready_dataset(session, "aime26")
    ifeval = make_ready_dataset(session, "ifeval", sample_count=541)
    importing = make_dataset(session, "hmmt26")

    created = _create(client, "数学榜", [aime.id, ifeval.id, aime.id], description="数学与指令")
    assert created["name"] == "数学榜"
    assert created["dataset_count"] == 2
    assert [item["benchmark_name"] for item in created["datasets"]] == ["aime26", "ifeval"]
    assert created["datasets"][1]["sample_count"] == 541
    assert created["ranked_model_count"] == 0
    assert created["partial_model_count"] == 0
    assert len(created["dataset_preview"]) == 2
    assert created["remaining_dataset_count"] == 0
    assert created["ranking_activity_at"] == created["updated_at"]

    duplicate = client.post(
        "/api/v1/leaderboards", json={"name": " 数学榜 ", "description": "x", "dataset_ids": [str(aime.id)]}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "leaderboard_name_conflict"
    code_board = _create(client, "Code Board", [aime.id])
    assert (
        client.post(
            "/api/v1/leaderboards", json={"name": "code board", "description": "x", "dataset_ids": [str(aime.id)]}
        ).status_code
        == 409
    )

    not_ready = client.post(
        "/api/v1/leaderboards", json={"name": "未就绪", "description": "x", "dataset_ids": [str(importing.id)]}
    )
    assert not_ready.status_code == 422
    assert not_ready.json()["error"]["code"] == "dataset_not_ready"
    missing = client.post(
        "/api/v1/leaderboards", json={"name": "缺失", "description": "x", "dataset_ids": [str(uuid.uuid4())]}
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "dataset_not_found"
    empty = client.post("/api/v1/leaderboards", json={"name": "空", "description": "x", "dataset_ids": []})
    assert empty.status_code == 422
    assert (
        client.post(
            "/api/v1/leaderboards", json={"name": "   ", "description": "x", "dataset_ids": [str(aime.id)]}
        ).status_code
        == 422
    )

    listed = client.get("/api/v1/leaderboards").json()
    assert listed["total_items"] == 2
    assert listed["has_more"] is False
    assert {item["name"] for item in listed["items"]} == {"数学榜", "Code Board"}
    assert client.get("/api/v1/leaderboards", params={"query": "指令"}).json()["items"][0]["name"] == "数学榜"
    by_name = client.get("/api/v1/leaderboards", params={"sort": "name"}).json()["items"]
    assert [item["name"] for item in by_name] == ["Code Board", "数学榜"]
    by_datasets = client.get("/api/v1/leaderboards", params={"sort": "datasets"}).json()["items"]
    assert by_datasets[0]["name"] == "数学榜"
    paged = client.get("/api/v1/leaderboards", params={"sort": "name", "limit": 1}).json()
    assert paged["has_more"] is True and paged["next_cursor"] == "1"
    assert (
        client.get("/api/v1/leaderboards", params={"sort": "name", "limit": 1, "cursor": "1"}).json()["items"][0][
            "name"
        ]
        == "数学榜"
    )
    assert client.get("/api/v1/leaderboards", params={"cursor": "abc"}).status_code == 400

    detail = client.get(f"/api/v1/leaderboards/{created['id']}").json()
    assert detail["datasets"][0]["id"] == str(aime.id)

    updated = client.put(
        f"/api/v1/leaderboards/{created['id']}",
        json={"name": "指令榜", "description": "只看指令遵循", "dataset_ids": [str(ifeval.id)]},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "指令榜"
    assert [item["benchmark_name"] for item in updated.json()["datasets"]] == ["ifeval"]
    assert updated.json()["updated_at"] > created["updated_at"]
    conflict = client.put(
        f"/api/v1/leaderboards/{created['id']}",
        json={"name": "CODE BOARD", "description": "x", "dataset_ids": [str(ifeval.id)]},
    )
    assert conflict.status_code == 409
    same_name = client.put(
        f"/api/v1/leaderboards/{created['id']}",
        json={"name": "指令榜", "description": "改简介", "dataset_ids": [str(ifeval.id), str(aime.id)]},
    )
    assert same_name.status_code == 200
    assert [item["benchmark_name"] for item in same_name.json()["datasets"]] == ["ifeval", "aime26"]

    assert client.delete(f"/api/v1/leaderboards/{created['id']}").status_code == 204
    assert client.get(f"/api/v1/leaderboards/{created['id']}").status_code == 404
    assert client.delete(f"/api/v1/leaderboards/{created['id']}").status_code == 404
    assert client.get(f"/api/v1/datasets/{aime.id}").status_code == 200
    assert client.get("/api/v1/leaderboards").json()["total_items"] == 1
    assert client.get(f"/api/v1/leaderboards/{code_board['id']}/rankings").json()["items"] == []


def test_rankings_follow_latest_success_ties_and_partial_models(client: TestClient, session: Session) -> None:
    aime = make_ready_dataset(session, "aime26")
    ifeval = make_ready_dataset(session, "ifeval", sample_count=541)
    board = _create(client, "综合榜", [aime.id, ifeval.id])
    now = datetime.now(UTC).replace(microsecond=0)

    _succeeded(session, "model-x", aime, 80, now - timedelta(hours=2))
    newest_x = _succeeded(session, "model-x", aime, 90, now - timedelta(hours=1))
    _succeeded(session, "model-x", ifeval, 70, now - timedelta(minutes=30))
    _succeeded(session, "model-y", aime, 85, now - timedelta(hours=3))
    _succeeded(session, "model-y", ifeval, 75, now - timedelta(hours=3))
    _succeeded(session, "model-z", aime, 95, now - timedelta(minutes=10))
    _succeeded(session, "model-z", ifeval, 95, now - timedelta(hours=5))
    _succeeded(session, "model-w", aime, 50, now - timedelta(days=1))
    failed_task = make_task(session, model_id="model-v", status="failed")
    make_run(session, failed_task, aime, status="failed", completed_at=now)
    running_task = make_task(session, model_id="model-u", status="running")
    make_run(session, running_task, ifeval, status="running")

    rankings = client.get(f"/api/v1/leaderboards/{board['id']}/rankings").json()
    assert [column["id"] for column in rankings["dataset_columns"]] == [str(aime.id), str(ifeval.id)]
    assert rankings["total_models"] == 4
    assert rankings["has_more"] is False
    assert [(item["model_id"], item["rank"], item["average_score"]) for item in rankings["items"]] == [
        ("model-z", 1, 95.0),
        ("model-x", 2, 80.0),
        ("model-y", 2, 80.0),
        ("model-w", None, None),
    ]
    x = rankings["items"][1]
    assert x["complete"] is True
    assert x["result_count"] == 2 and x["required_result_count"] == 2
    assert x["dataset_scores"][0]["score"] == 90.0
    assert x["dataset_scores"][0]["run_id"] == str(newest_x.id)
    assert x["dataset_scores"][0]["task_id"] == str(newest_x.task_id)
    assert datetime.fromisoformat(x["latest_result_at"]) == now - timedelta(minutes=30)
    w = rankings["items"][3]
    assert w["complete"] is False
    assert w["result_count"] == 1
    assert w["dataset_scores"][1] == {
        "dataset_id": str(ifeval.id),
        "score": None,
        "run_id": None,
        "task_id": None,
        "completed_at": None,
    }

    page = client.get(f"/api/v1/leaderboards/{board['id']}/rankings", params={"limit": 2}).json()
    assert [item["model_id"] for item in page["items"]] == ["model-z", "model-x"]
    assert page["has_more"] is True and page["next_cursor"] == "2"
    rest = client.get(f"/api/v1/leaderboards/{board['id']}/rankings", params={"limit": 2, "cursor": "2"}).json()
    assert [item["model_id"] for item in rest["items"]] == ["model-y", "model-w"]
    searched = client.get(f"/api/v1/leaderboards/{board['id']}/rankings", params={"query": "MODEL-X"}).json()
    assert [item["model_id"] for item in searched["items"]] == ["model-x"]

    detail = client.get(f"/api/v1/leaderboards/{board['id']}").json()
    assert detail["ranked_model_count"] == 3
    assert detail["partial_model_count"] == 1
    # 榜单本身比全部结果都新，最近活跃取榜单更新时间
    assert detail["ranking_activity_at"] == detail["updated_at"]
    listed = client.get("/api/v1/leaderboards").json()["items"][0]
    assert listed["ranked_model_count"] == 3
    assert listed["partial_model_count"] == 1

    # 移除一个评估集后，只剩单列，缺少结果的模型也进入正式排名
    client.put(
        f"/api/v1/leaderboards/{board['id']}",
        json={"name": "综合榜", "description": "x", "dataset_ids": [str(aime.id)]},
    )
    single = client.get(f"/api/v1/leaderboards/{board['id']}/rankings").json()
    assert [(item["model_id"], item["rank"]) for item in single["items"]] == [
        ("model-z", 1),
        ("model-x", 2),
        ("model-y", 3),
        ("model-w", 4),
    ]

    # 出现比榜单更新时间更新的成功结果后，最近活跃取该结果时间
    later = now + timedelta(minutes=5)
    _succeeded(session, "model-w", aime, 60, later)
    refreshed = client.get(f"/api/v1/leaderboards/{board['id']}").json()
    assert datetime.fromisoformat(refreshed["ranking_activity_at"]) == later
    assert (
        client.get(f"/api/v1/leaderboards/{board['id']}/rankings").json()["items"][3]["dataset_scores"][0]["score"]
        == 60.0
    )
