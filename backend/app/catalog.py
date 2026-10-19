import json
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class BenchmarkCatalogEntry:
    name: str
    pretty_name: str
    category: str
    description: str
    tags: list[str]
    dataset_id: str
    subset_list: list[str]
    default_subsets: list[str]
    default_subset: str
    eval_split: str | None
    train_split: str | None
    few_shot_num: int
    prompt_template: str | None
    system_prompt: str | None
    metric_list: list[Any]
    primary_metric: Any
    aggregation: str
    evaluation_version: str
    review_timeout: float | None
    extra_params: dict[str, Any]
    sandbox_config: dict[str, Any]
    scoring_policy: str
    judge_required: bool
    judge_by_default: bool
    has_judge_definition: bool
    supports_position_swap: bool
    split_as_subset: bool
    reformat_subset: bool
    custom_loader: list[str]
    pip_requirements: list[str]
    import_modules: list[str]
    nltk_resources: list[str]
    sandbox_mode: str
    snapshot_compatible: bool
    limitation: str | None
    sample_count: int | None
    sample_example: dict[str, Any] | None
    readme_zh: str
    readme_en: str

    @property
    def benchmark_name(self) -> str:
        return self.name

    @property
    def primary_metric_name(self) -> str | None:
        if self.primary_metric is None:
            return None
        if isinstance(self.primary_metric, str):
            return self.primary_metric
        return self.primary_metric.get("name")

    @property
    def needs_judge(self) -> bool:
        return self.judge_required or self.judge_by_default


FIELD_NAMES = {field.name for field in fields(BenchmarkCatalogEntry)}


class BenchmarkCatalog:
    # 读取 evalscripts 导出的 LLM benchmark 目录 JSON
    def __init__(self, catalog_path: Path) -> None:
        if not catalog_path.is_file():
            raise FileNotFoundError(f"benchmark 目录文件不存在: {catalog_path}")
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
        self.evalscope_version: str = data["evalscope_version"]
        self.generated_at: str = data["generated_at"]
        self._entries: dict[str, BenchmarkCatalogEntry] = {}
        for item in data["benchmarks"]:
            entry = BenchmarkCatalogEntry(**{key: value for key, value in item.items() if key in FIELD_NAMES})
            self._entries[entry.name] = entry

    @property
    def names(self) -> list[str]:
        return sorted(self._entries)

    def has(self, benchmark_name: str) -> bool:
        return benchmark_name in self._entries

    def get(self, benchmark_name: str) -> BenchmarkCatalogEntry:
        return self._entries[benchmark_name]

    def search(self, query: str | None) -> list[BenchmarkCatalogEntry]:
        entries = [self._entries[name] for name in self.names]
        if query:
            needle = query.strip().lower()
            entries = [
                entry
                for entry in entries
                if needle in entry.name.lower()
                or needle in entry.pretty_name.lower()
                or any(needle in tag.lower() for tag in entry.tags)
            ]
        return entries
