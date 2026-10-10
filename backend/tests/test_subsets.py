from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import catalog_service
from app.catalog import BenchmarkCatalog
from app.settings import Settings
from tests.conftest import set_benchmark_setting


def test_catalog_default_subsets(settings: Settings) -> None:
    catalog = BenchmarkCatalog(settings.catalog_path)
    lcb = catalog.get("live_code_bench")
    assert lcb.default_subsets == ["v6"]
    assert len(lcb.subset_list) == 28
    assert catalog.get("mmlu").default_subsets == []
    # 未设置时用目录默认值；目录没有默认值的用全部 subset
    assert catalog_service.effective_subsets(lcb, None) == ["v6"]
    assert catalog_service.effective_subsets(catalog.get("aime26"), None) == ["default"]
    assert len(catalog_service.effective_subsets(catalog.get("mmlu"), None)) == 57


def test_subset_settings_and_import_subsets(client: TestClient, session: Session) -> None:
    detail = client.get("/api/v1/benchmarks/live_code_bench").json()
    assert detail["default_subsets"] == ["v6"]
    assert detail["effective_subsets"] == ["v6"]
    assert detail["settings"]["subset_list"] is None
    assert client.get("/api/v1/evalscope/benchmarks/live_code_bench").json()["import_subsets"] == ["v6"]

    unknown = client.patch("/api/v1/benchmarks/live_code_bench/settings", json={"subset_list": ["v6", "v9"]})
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "invalid_subset_list"
    assert unknown.json()["error"]["details"] == {"unknown": ["v9"]}
    assert client.patch("/api/v1/benchmarks/live_code_bench/settings", json={"subset_list": []}).status_code == 422

    # 选择顺序按目录顺序整理并去重
    chosen = client.patch(
        "/api/v1/benchmarks/live_code_bench/settings", json={"subset_list": ["v6", "release_v6", "v6"]}
    )
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["settings"]["subset_list"] == ["release_v6", "v6"]
    assert chosen.json()["effective_subsets"] == ["release_v6", "v6"]
    assert client.get("/api/v1/evalscope/benchmarks/live_code_bench").json()["import_subsets"] == ["release_v6", "v6"]

    cleared = client.patch("/api/v1/benchmarks/live_code_bench/settings", json={"clear_subset_list": True})
    assert cleared.json()["settings"]["subset_list"] is None
    assert cleared.json()["effective_subsets"] == ["v6"]

    set_benchmark_setting(session, "mmlu", subset_list=["abstract_algebra", "anatomy"])
    assert client.get("/api/v1/benchmarks/mmlu").json()["effective_subsets"] == ["abstract_algebra", "anatomy"]
