from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.catalog import BenchmarkCatalog
from app.settings import Settings
from tests.conftest import ENABLED_BENCHMARKS, make_dataset


def test_catalog_loads_exported_json(settings: Settings) -> None:
    catalog = BenchmarkCatalog(settings.catalog_path)
    assert catalog.evalscope_version == "1.11.0"
    assert len(catalog.names) == 221
    # llm / vlm / agent 三类都在目录里
    assert catalog.get("aime26").category == "llm"
    assert catalog.get("mmmu").category == "vlm"
    assert catalog.get("gaia").category == "agent"
    # aigc 类整类排除
    assert not catalog.has("hpdv2") and not catalog.has("gedit")
    assert not catalog.has("scicode") and not catalog.has("automation_bench")


def test_catalog_entry_fields(settings: Settings) -> None:
    catalog = BenchmarkCatalog(settings.catalog_path)
    aime = catalog.get("aime26")
    assert aime.pretty_name == "AIME-2026"
    assert aime.dataset_id == "evalscope/aime26"
    assert aime.eval_split == "test"
    assert aime.train_split is None
    assert aime.sample_count == 30
    assert aime.tags == ["数学", "推理"]
    assert "AIME" in aime.description and "概述" in aime.description
    assert aime.description.startswith("## 概述")
    assert aime.scoring_policy == "rule_default"
    assert aime.needs_judge is False
    assert "AIME" in aime.readme_zh
    assert catalog.get("hmmt26").eval_split == "train"
    ifeval = catalog.get("ifeval")
    assert ifeval.primary_metric_name == "prompt_level_strict"
    assert ifeval.sample_count == 541
    assert ifeval.pip_requirements
    simple_qa = catalog.get("simple_qa")
    assert simple_qa.judge_required and simple_qa.needs_judge
    humaneval = catalog.get("humaneval")
    assert humaneval.sandbox_mode == "optional"
    assert humaneval.primary_metric_name == "accuracy"
    assert catalog.get("swe_bench_verified").snapshot_compatible is False


def test_catalog_search(settings: Settings) -> None:
    catalog = BenchmarkCatalog(settings.catalog_path)
    names = [entry.name for entry in catalog.search("hmmt")]
    assert "hmmt26" in names
    assert all("hmmt" in name for name in names)


def test_list_benchmarks_api(client: TestClient, session: Session) -> None:
    dataset = make_dataset(session, "ifeval", status="ready")
    response = client.get("/api/v1/evalscope/benchmarks")
    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["benchmark_name"] for item in items[:5]] == sorted(ENABLED_BENCHMARKS)
    by_name = {item["benchmark_name"]: item for item in items}
    assert by_name["ifeval"]["dataset"] == {"id": str(dataset.id), "status": "ready"}
    assert by_name["aime26"]["dataset"] is None
    assert by_name["aime26"]["enabled"] is True
    assert by_name["aime26"]["disabled_reason"] is None
    assert by_name["mmlu"]["enabled"] is False
    assert by_name["mmlu"]["disabled_reason"] is None
    assert by_name["simple_qa"]["scoring_policy"] == "judge_only"
    assert by_name["simple_qa"]["disabled_reason"] is None
    assert by_name["swe_bench_verified"]["snapshot_compatible"] is False
    assert "oracle" in by_name["swe_bench_verified"]["disabled_reason"]
    assert by_name["humaneval"]["sandbox_mode"] == "optional"

    response = client.get("/api/v1/evalscope/benchmarks", params={"query": "gpqa"})
    names = [item["benchmark_name"] for item in response.json()["items"]]
    assert "gpqa_diamond" in names


def test_get_benchmark_api(client: TestClient) -> None:
    response = client.get("/api/v1/evalscope/benchmarks/gpqa_diamond")
    assert response.status_code == 200
    body = response.json()
    assert body["pretty_name"] == "GPQA-Diamond"
    assert body["sample_example"]["subset"] == "default"
    assert body["readme_zh"]
    response = client.get("/api/v1/evalscope/benchmarks/not_exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "benchmark_not_found"
