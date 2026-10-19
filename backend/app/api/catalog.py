from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import catalog_service
from app.api.deps import get_catalog
from app.catalog import BenchmarkCatalog
from app.catalog_service import ResolvedBenchmark
from app.database import get_session
from app.errors import ApiError
from app.schemas import BenchmarkCatalogDetail, BenchmarkCatalogItem, BenchmarkCatalogResponse, DatasetRef

router = APIRouter(prefix="/evalscope/benchmarks", tags=["catalog"])


def _item(resolved: ResolvedBenchmark) -> dict:
    entry = resolved.entry
    dataset = resolved.dataset
    return {
        "benchmark_name": entry.name,
        "pretty_name": entry.pretty_name,
        "category": entry.category,
        "tags": entry.tags,
        "dataset_id": entry.dataset_id,
        "eval_split": entry.eval_split,
        "metric_list": entry.metric_list,
        "primary_metric": entry.primary_metric_name,
        "sample_count": entry.sample_count,
        "enabled": resolved.enabled,
        "dataset": DatasetRef(id=dataset.id, status=dataset.status) if dataset else None,
        "scoring_policy": entry.scoring_policy,
        "sandbox_mode": entry.sandbox_mode,
        "snapshot_compatible": entry.snapshot_compatible,
        "pip_requirements": entry.pip_requirements,
        # enabled 表示允许发起评估；disabled_reason 只说明为何不能引入
        "disabled_reason": None if entry.snapshot_compatible else f"无法用快照方式引入：{entry.limitation}",
    }


@router.get("", response_model=BenchmarkCatalogResponse)
def list_benchmarks(
    query: str | None = Query(default=None, max_length=120),
    catalog: BenchmarkCatalog = Depends(get_catalog),
    session: Session = Depends(get_session),
) -> BenchmarkCatalogResponse:
    resolved = catalog_service.resolve_all(session, catalog, query)
    return BenchmarkCatalogResponse(items=[BenchmarkCatalogItem(**_item(item)) for item in resolved])


@router.get("/{benchmark_name}", response_model=BenchmarkCatalogDetail)
def get_benchmark(
    benchmark_name: str,
    catalog: BenchmarkCatalog = Depends(get_catalog),
    session: Session = Depends(get_session),
) -> BenchmarkCatalogDetail:
    if not catalog.has(benchmark_name):
        raise ApiError(404, "benchmark_not_found", f"目录中没有名为 {benchmark_name} 的 LLM benchmark")
    resolved = catalog_service.resolve_one(session, catalog, benchmark_name)
    entry = resolved.entry
    return BenchmarkCatalogDetail(
        **_item(resolved),
        train_split=entry.train_split,
        subset_list=entry.subset_list,
        import_subsets=catalog_service.effective_subsets(entry, resolved.setting),
        few_shot_num=entry.few_shot_num,
        prompt_template=entry.prompt_template,
        description=entry.description,
        readme_zh=entry.readme_zh,
        readme_en=entry.readme_en,
        sample_example=entry.sample_example,
    )
