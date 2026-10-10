from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import make_ready_dataset, set_benchmark_setting


def _payload(dataset_ids: list[str]) -> dict:
    return {
        "name": "未允许评估",
        "model_id": "test-model",
        "base_url": "https://api.example.com/v1",
        "api_key": "k",
        "extra_headers": [],
        "generation_config": {},
        "eval_batch_size": 4,
        "datasets": [{"dataset_id": dataset_id} for dataset_id in dataset_ids],
    }


def test_create_task_requires_evaluation_enabled(client: TestClient, session: Session) -> None:
    # 已引入但未在评估集管理中允许发起评估的评估集不能加入任务
    mmlu = make_ready_dataset(session, "mmlu", sample_count=100)
    aime = make_ready_dataset(session, "aime26")
    response = client.post("/api/v1/evaluation-tasks", json=_payload([str(aime.id), str(mmlu.id)]))
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "benchmark_not_enabled"
    assert response.json()["error"]["details"] == {"datasets": ["MMLU"]}

    set_benchmark_setting(session, "mmlu", enabled=True)
    detail = client.get(f"/api/v1/datasets/{mmlu.id}").json()
    assert detail["evaluation_enabled"] is True
    assert client.get(f"/api/v1/datasets/{aime.id}").json()["evaluation_enabled"] is True
