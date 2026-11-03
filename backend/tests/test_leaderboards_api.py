import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Dataset, EvaluationRun
from tests.conftest import (
    make_dataset,
    make_ready_dataset,
    make_run,
    make_score_entry,
    make_score_task,
    make_task,
)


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
    assert not_ready.json()["error"]["code"] == "dataset_importing"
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

    # 引入失败的评估集不需要跑数据，可以加入榜单
    failed = make_dataset(session, "gpqa_diamond", status="failed")
    with_failed = _create(client, "含引入失败", [failed.id])
    assert [item["benchmark_name"] for item in with_failed["datasets"]] == ["gpqa_diamond"]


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
        "source": None,
        "score_task_id": None,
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


def _ranking_item(client: TestClient, board_id: str, model_id: str) -> dict:
    rankings = client.get(f"/api/v1/leaderboards/{board_id}/rankings").json()
    return next(item for item in rankings["items"] if item["model_id"] == model_id)


def test_rankings_merge_manual_score_entries(client: TestClient, session: Session) -> None:
    aime = make_ready_dataset(session, "aime26")
    ifeval = make_ready_dataset(session, "ifeval", sample_count=541)
    board = _create(client, "综合榜", [aime.id, ifeval.id])
    now = datetime.now(UTC).replace(microsecond=0)

    # model-m：两个评估集都是录入成绩，直接进入正式排名
    task_m = make_score_task(session, model_id="model-m")
    make_score_entry(session, task_m, aime, 88, "https://example.com/m-aime", updated_at=now - timedelta(hours=1))
    make_score_entry(session, task_m, ifeval, 66, "https://example.com/m-ifeval", updated_at=now - timedelta(hours=1))
    item = _ranking_item(client, board["id"], "model-m")
    assert (item["rank"], item["average_score"]) == (1, 77.0)
    assert item["complete"] is True
    aime_score = item["dataset_scores"][0]
    assert aime_score["score"] == 88.0
    assert aime_score["source"] == "manual"
    assert aime_score["score_task_id"] == str(task_m.id)
    assert aime_score["run_id"] is None and aime_score["task_id"] is None
    assert datetime.fromisoformat(aime_score["completed_at"]) == now - timedelta(hours=1)

    # model-e：自动评估与录入成绩取最新
    _succeeded(session, "model-e", aime, 70, now - timedelta(hours=3))
    task_e = make_score_task(session, model_id="model-e")
    make_score_entry(session, task_e, aime, 75, "https://example.com/e", updated_at=now - timedelta(hours=2))
    e_score = _ranking_item(client, board["id"], "model-e")["dataset_scores"][0]
    assert e_score["score"] == 75.0 and e_score["source"] == "manual"
    _succeeded(session, "model-e", aime, 72, now - timedelta(minutes=30))
    e_score = _ranking_item(client, board["id"], "model-e")["dataset_scores"][0]
    assert e_score["score"] == 72.0 and e_score["source"] == "evaluation"
    assert e_score["run_id"] is not None

    # model-g：多个任务的录入成绩取 updated_at 最新的一条
    task_g1 = make_score_task(session, model_id="model-g")
    make_score_entry(session, task_g1, aime, 60, "https://example.com/g-old", updated_at=now - timedelta(hours=5))
    task_g2 = make_score_task(session, model_id="model-g")
    make_score_entry(session, task_g2, aime, 65, "https://example.com/g-new", updated_at=now - timedelta(hours=1))
    g_score = _ranking_item(client, board["id"], "model-g")["dataset_scores"][0]
    assert g_score["score"] == 65.0 and g_score["score_task_id"] == str(task_g2.id)

    # model-h：修改录入成绩会刷新比较时间，盖过修改前更新的自动评估结果
    _succeeded(session, "model-h", aime, 52, now - timedelta(minutes=10))
    task_h = make_score_task(session, model_id="model-h")
    make_score_entry(session, task_h, aime, 50, "https://example.com/h", updated_at=now - timedelta(hours=2))
    h_score = _ranking_item(client, board["id"], "model-h")["dataset_scores"][0]
    assert h_score["score"] == 52.0 and h_score["source"] == "evaluation"
    updated = client.put(
        f"/api/v1/score-tasks/{task_h.id}",
        json={
            "name": "成绩任务",
            "entries": [{"dataset_id": str(aime.id), "score": 55, "source_url": "https://example.com/h-v2"}],
        },
    )
    assert updated.status_code == 200, updated.text
    h_score = _ranking_item(client, board["id"], "model-h")["dataset_scores"][0]
    assert h_score["score"] == 55.0 and h_score["source"] == "manual"

    # model-f：只有录入成绩的模型，删除任务后从榜单消失
    task_f = make_score_task(session, model_id="model-f")
    make_score_entry(session, task_f, aime, 40, "https://example.com/f", updated_at=now - timedelta(minutes=5))
    assert _ranking_item(client, board["id"], "model-f")["dataset_scores"][0]["score"] == 40.0
    assert client.delete(f"/api/v1/score-tasks/{task_f.id}").status_code == 204
    rankings = client.get(f"/api/v1/leaderboards/{board['id']}/rankings").json()
    assert "model-f" not in [item["model_id"] for item in rankings["items"]]
    assert rankings["total_models"] == 4

    # 录入成绩刷新榜单最近活跃时间
    detail = client.get(f"/api/v1/leaderboards/{board['id']}").json()
    assert detail["ranked_model_count"] == 1 and detail["partial_model_count"] == 3
