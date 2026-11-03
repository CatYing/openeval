import uuid
from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import ScoreEntry
from tests.conftest import make_dataset, make_ready_dataset


def test_score_task_crud_and_validation(client: TestClient, session: Session) -> None:
    aime = make_ready_dataset(session, "aime26")
    ifeval = make_ready_dataset(session, "ifeval", sample_count=541)
    importing = make_dataset(session, "hmmt26")
    failed = make_dataset(session, "math_500", status="failed")

    created = client.post(
        "/api/v1/score-tasks",
        json={
            "name": "外部成绩登记",
            "model_id": "qwen-max",
            "entries": [
                {"dataset_id": str(aime.id), "score": 80, "source_url": "https://example.com/aime"},
                {"dataset_id": str(ifeval.id), "score": 90, "source_url": "https://example.com/ifeval"},
            ],
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["name"] == "外部成绩登记"
    assert body["model_id"] == "qwen-max"
    assert body["entry_count"] == 2
    assert body["average_score"] == 85.0
    assert [entry["pretty_name"] for entry in body["entries"]] == ["AIME26", "IFEVAL"]
    assert body["entries"][0]["benchmark_name"] == "aime26"

    # 校验：评估集不存在、未引入完成、任务内评估集重复、空成绩、分数越界、URL 协议非法、名称空白
    assert (
        client.post(
            "/api/v1/score-tasks",
            json={
                "name": "缺失",
                "model_id": "m",
                "entries": [{"dataset_id": str(uuid.uuid4()), "score": 1, "source_url": "https://x.example"}],
            },
        ).status_code
        == 404
    )
    not_ready = client.post(
        "/api/v1/score-tasks",
        json={
            "name": "未就绪",
            "model_id": "m",
            "entries": [{"dataset_id": str(importing.id), "score": 1, "source_url": "https://x.example"}],
        },
    )
    assert not_ready.status_code == 422
    assert not_ready.json()["error"]["code"] == "dataset_importing"
    # 引入失败的评估集不需要跑数据，可以录入成绩
    with_failed = client.post(
        "/api/v1/score-tasks",
        json={
            "name": "含引入失败",
            "model_id": "m",
            "entries": [{"dataset_id": str(failed.id), "score": 60, "source_url": "https://x.example"}],
        },
    )
    assert with_failed.status_code == 201, with_failed.text
    duplicate = client.post(
        "/api/v1/score-tasks",
        json={
            "name": "重复",
            "model_id": "m",
            "entries": [
                {"dataset_id": str(aime.id), "score": 1, "source_url": "https://x.example"},
                {"dataset_id": str(aime.id), "score": 2, "source_url": "https://y.example"},
            ],
        },
    )
    assert duplicate.status_code == 422
    assert duplicate.json()["error"]["code"] == "score_entry_dataset_duplicate"
    assert client.post("/api/v1/score-tasks", json={"name": "空", "model_id": "m", "entries": []}).status_code == 422
    assert (
        client.post(
            "/api/v1/score-tasks",
            json={
                "name": "越界",
                "model_id": "m",
                "entries": [{"dataset_id": str(aime.id), "score": 101, "source_url": "https://x.example"}],
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/score-tasks",
            json={
                "name": "协议",
                "model_id": "m",
                "entries": [{"dataset_id": str(aime.id), "score": 50, "source_url": "ftp://x.example"}],
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/score-tasks",
            json={
                "name": "   ",
                "model_id": "m",
                "entries": [{"dataset_id": str(aime.id), "score": 50, "source_url": "https://x.example"}],
            },
        ).status_code
        == 422
    )

    # 列表：搜索、按评估集筛选、分页
    other = client.post(
        "/api/v1/score-tasks",
        json={
            "name": "另一个任务",
            "model_id": "deepseek-v4",
            "entries": [{"dataset_id": str(aime.id), "score": 70, "source_url": "https://x.example/report?utm=1"}],
        },
    ).json()
    listed = client.get("/api/v1/score-tasks").json()
    assert listed["total_items"] == 3
    assert {item["id"] for item in listed["items"]} == {
        body["id"],
        other["id"],
        with_failed.json()["id"],
    }
    assert [item["id"] for item in client.get("/api/v1/score-tasks", params={"query": "qwen"}).json()["items"]] == [
        body["id"]
    ]
    assert [
        item["id"] for item in client.get("/api/v1/score-tasks", params={"dataset_id": str(ifeval.id)}).json()["items"]
    ] == [body["id"]]
    paged = client.get("/api/v1/score-tasks", params={"limit": 1}).json()
    assert paged["has_more"] is True and paged["next_cursor"] == "1"
    assert len(client.get("/api/v1/score-tasks", params={"limit": 1, "cursor": "1"}).json()["items"]) == 1
    assert client.get("/api/v1/score-tasks", params={"cursor": "abc"}).status_code == 400

    detail = client.get(f"/api/v1/score-tasks/{body['id']}").json()
    assert detail["average_score"] == 85.0
    assert client.get(f"/api/v1/score-tasks/{uuid.uuid4()}").status_code == 404

    # 编辑：改名、改一条成绩（刷新时间）、保留一条（时间不变）
    aime_entry = next(entry for entry in body["entries"] if entry["dataset_id"] == str(aime.id))
    ifeval_entry = next(entry for entry in body["entries"] if entry["dataset_id"] == str(ifeval.id))
    update_payload = {
        "name": "外部成绩登记（修订）",
        "entries": [
            {"dataset_id": str(aime.id), "score": 95, "source_url": "https://example.com/aime-v2"},
            {"dataset_id": str(ifeval.id), "score": 90, "source_url": "https://example.com/ifeval"},
        ],
    }
    updated = client.put(f"/api/v1/score-tasks/{body['id']}", json=update_payload)
    assert updated.status_code == 200, updated.text
    updated_body = updated.json()
    assert updated_body["name"] == "外部成绩登记（修订）"
    assert updated_body["average_score"] == 92.5
    new_aime = next(entry for entry in updated_body["entries"] if entry["dataset_id"] == str(aime.id))
    new_ifeval = next(entry for entry in updated_body["entries"] if entry["dataset_id"] == str(ifeval.id))
    assert new_aime["id"] == aime_entry["id"]
    assert datetime.fromisoformat(new_aime["updated_at"]) > datetime.fromisoformat(aime_entry["updated_at"])
    assert new_ifeval["id"] == ifeval_entry["id"]
    assert datetime.fromisoformat(new_ifeval["updated_at"]) == datetime.fromisoformat(ifeval_entry["updated_at"])

    # 原样提交不刷新任何时间
    same = client.put(f"/api/v1/score-tasks/{body['id']}", json=update_payload)
    assert same.status_code == 200
    assert datetime.fromisoformat(same.json()["updated_at"]) == datetime.fromisoformat(updated_body["updated_at"])

    # 删除一条、新增一条，平均分重算
    gpqa = make_ready_dataset(session, "gpqa_diamond")
    updated2 = client.put(
        f"/api/v1/score-tasks/{body['id']}",
        json={
            "name": "外部成绩登记（修订）",
            "entries": [
                {"dataset_id": str(aime.id), "score": 95, "source_url": "https://example.com/aime-v2"},
                {"dataset_id": str(gpqa.id), "score": 100, "source_url": "https://example.com/gpqa"},
            ],
        },
    )
    assert updated2.status_code == 200
    updated2_body = updated2.json()
    assert updated2_body["entry_count"] == 2
    assert {entry["dataset_id"] for entry in updated2_body["entries"]} == {str(aime.id), str(gpqa.id)}
    assert updated2_body["average_score"] == 97.5
    assert session.get(ScoreEntry, ifeval_entry["id"]) is None

    # 删除任务：级联删除成绩条目
    assert client.delete(f"/api/v1/score-tasks/{body['id']}").status_code == 204
    assert client.get(f"/api/v1/score-tasks/{body['id']}").status_code == 404
    assert client.delete(f"/api/v1/score-tasks/{body['id']}").status_code == 404
    assert session.get(ScoreEntry, new_aime["id"]) is None

    # 有录入成绩的评估集不能删除；成绩清空后可以删除
    blocked = client.delete(f"/api/v1/datasets/{aime.id}")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "dataset_in_use"
    assert blocked.json()["error"]["details"]["score_entries"] == 1
    assert client.delete(f"/api/v1/datasets/{ifeval.id}").status_code == 204
