from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import DatasetImport, DatasetImportLog
from tests.conftest import make_dataset, make_import, make_ready_dataset, make_run, make_task


def test_delete_dataset_removes_imports_and_storage(client: TestClient, session: Session, application: FastAPI) -> None:
    dataset = make_dataset(session, "trivia_qa", status="failed")
    finished = make_import(session, dataset, status="cancelled")
    session.add(
        DatasetImportLog(
            import_id=finished.id, sequence=1, occurred_at=finished.created_at, level="info", stage=None, message="x"
        )
    )
    session.commit()
    storage = application.state.storage
    storage.client.put_object(Bucket=storage.bucket, Key=f"datasets/{dataset.id}/imports/x/manifest.json", Body=b"{}")
    dataset_id, import_id = dataset.id, finished.id

    response = client.delete(f"/api/v1/datasets/{dataset_id}")
    assert response.status_code == 204, response.text
    assert client.get(f"/api/v1/datasets/{dataset_id}").status_code == 404
    assert client.delete(f"/api/v1/datasets/{dataset_id}").status_code == 404
    session.expire_all()
    assert session.get(DatasetImport, import_id) is None
    assert storage.list_keys(f"datasets/{dataset_id}/") == []


def test_delete_dataset_refuses_active_import_and_references(client: TestClient, session: Session) -> None:
    importing = make_dataset(session, "hmmt26")
    make_import(session, importing, status="running")
    blocked = client.delete(f"/api/v1/datasets/{importing.id}")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "import_already_active"

    used = make_ready_dataset(session, "aime26")
    make_run(session, make_task(session), used, status="succeeded", score=90.0)
    in_use = client.delete(f"/api/v1/datasets/{used.id}")
    assert in_use.status_code == 409
    assert in_use.json()["error"]["code"] == "dataset_in_use"
    assert in_use.json()["error"]["details"]["evaluation_runs"] == 1

    board_dataset = make_ready_dataset(session, "ifeval", sample_count=541)
    created = client.post(
        "/api/v1/leaderboards",
        json={"name": "指令榜", "description": "x", "dataset_ids": [str(board_dataset.id)]},
    )
    assert created.status_code == 201
    in_board = client.delete(f"/api/v1/datasets/{board_dataset.id}")
    assert in_board.status_code == 409
    assert in_board.json()["error"]["details"]["leaderboards"] == 1
