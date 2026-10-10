import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.catalog import BenchmarkCatalog, BenchmarkCatalogEntry
from app.management_schemas import (
    BenchmarkDatasetRef,
    BenchmarkManagementDetail,
    BenchmarkManagementItem,
    BenchmarkRequirements,
    BenchmarkSettingsView,
    JudgePolicy,
    ProfileRef,
)
from app.models import BenchmarkSetting, Dataset


@dataclass
class ResolvedBenchmark:
    entry: BenchmarkCatalogEntry
    setting: BenchmarkSetting | None
    dataset: Dataset | None

    @property
    def enabled(self) -> bool:
        return bool(self.setting and self.setting.enabled)


def load_settings(session: Session) -> dict[str, BenchmarkSetting]:
    rows = session.scalars(
        select(BenchmarkSetting).options(
            selectinload(BenchmarkSetting.judge_profile), selectinload(BenchmarkSetting.sandbox_profile)
        )
    ).all()
    return {row.benchmark_name: row for row in rows}


def load_datasets(session: Session) -> dict[str, Dataset]:
    return {dataset.benchmark_name: dataset for dataset in session.scalars(select(Dataset)).all()}


def get_setting(session: Session, benchmark_name: str) -> BenchmarkSetting | None:
    return session.get(BenchmarkSetting, benchmark_name)


def is_enabled(session: Session, benchmark_name: str) -> bool:
    setting = get_setting(session, benchmark_name)
    return bool(setting and setting.enabled)


def resolve_all(session: Session, catalog: BenchmarkCatalog, query: str | None = None) -> list[ResolvedBenchmark]:
    settings = load_settings(session)
    datasets = load_datasets(session)
    resolved = [
        ResolvedBenchmark(entry=entry, setting=settings.get(entry.name), dataset=datasets.get(entry.name))
        for entry in catalog.search(query)
    ]
    resolved.sort(key=lambda item: (not item.enabled, item.entry.name))
    return resolved


def resolve_one(session: Session, catalog: BenchmarkCatalog, benchmark_name: str) -> ResolvedBenchmark:
    entry = catalog.get(benchmark_name)
    setting = session.get(
        BenchmarkSetting,
        benchmark_name,
        options=[selectinload(BenchmarkSetting.judge_profile), selectinload(BenchmarkSetting.sandbox_profile)],
    )
    dataset = session.scalar(select(Dataset).where(Dataset.benchmark_name == benchmark_name))
    return ResolvedBenchmark(entry=entry, setting=setting, dataset=dataset)


def judge_policy_of(setting: BenchmarkSetting | None) -> JudgePolicy | None:
    if setting is None or setting.judge_policy is None:
        return None
    return JudgePolicy(**setting.judge_policy)


def enable_blockers(entry: BenchmarkCatalogEntry, setting: BenchmarkSetting | None) -> list[str]:
    # 允许一个 benchmark 发起评估前必须满足的条件
    blockers: list[str] = []
    if not entry.snapshot_compatible:
        blockers.append(f"无法用快照方式引入：{entry.limitation}")
    policy = judge_policy_of(setting)
    strategy = policy.strategy if policy else "auto"
    judge_profile_id = setting.judge_profile_id if setting else None
    if entry.judge_required and judge_profile_id is None:
        blockers.append("该 benchmark 必须使用裁判模型，请先设置默认裁判模型")
    elif entry.judge_by_default and strategy != "rule" and judge_profile_id is None:
        blockers.append("该 benchmark 默认使用裁判模型，请设置默认裁判模型或把策略改为 rule")
    elif strategy in ("llm", "llm_recall") and judge_profile_id is None:
        blockers.append("裁判策略需要裁判模型，请设置默认裁判模型")
    if entry.sandbox_mode == "required" and (setting is None or setting.sandbox_profile_id is None):
        blockers.append("该 benchmark 必须使用沙箱，请先设置默认沙箱服务")
    return blockers


def _profile_ref(profile) -> ProfileRef | None:
    if profile is None:
        return None
    return ProfileRef(id=profile.id, name=profile.name)


def effective_subsets(entry: BenchmarkCatalogEntry, setting: BenchmarkSetting | None) -> list[str]:
    # 引入与评估实际使用的 subset：设置里的选择 > 目录默认值 > 全部 subset
    if setting is not None and setting.subset_list:
        return list(setting.subset_list)
    if entry.default_subsets:
        return list(entry.default_subsets)
    return list(entry.subset_list)


def settings_view(setting: BenchmarkSetting | None) -> BenchmarkSettingsView:
    if setting is None:
        return BenchmarkSettingsView(
            enabled=False,
            judge_profile=None,
            judge_policy=None,
            sandbox_profile=None,
            extra_params={},
            subset_list=None,
            notes="",
            updated_at=None,
        )
    return BenchmarkSettingsView(
        enabled=setting.enabled,
        judge_profile=_profile_ref(setting.judge_profile),
        judge_policy=judge_policy_of(setting),
        sandbox_profile=_profile_ref(setting.sandbox_profile),
        extra_params=setting.extra_params,
        subset_list=list(setting.subset_list) if setting.subset_list else None,
        notes=setting.notes,
        updated_at=setting.updated_at,
    )


def requirements_view(entry: BenchmarkCatalogEntry) -> BenchmarkRequirements:
    return BenchmarkRequirements(
        scoring_policy=entry.scoring_policy,
        judge_required=entry.judge_required,
        judge_by_default=entry.judge_by_default,
        has_judge_definition=entry.has_judge_definition,
        supports_position_swap=entry.supports_position_swap,
        sandbox_mode=entry.sandbox_mode,
        sandbox_image=entry.sandbox_config.get("image") if entry.sandbox_config else None,
        review_timeout=entry.review_timeout,
        pip_requirements=entry.pip_requirements,
        import_modules=entry.import_modules,
        nltk_resources=entry.nltk_resources,
        custom_loader=entry.custom_loader,
        split_as_subset=entry.split_as_subset,
        reformat_subset=entry.reformat_subset,
        snapshot_compatible=entry.snapshot_compatible,
        limitation=entry.limitation,
    )


def metric_names(entry: BenchmarkCatalogEntry) -> list[str]:
    names: list[str] = []
    for metric in entry.metric_list:
        if isinstance(metric, str):
            names.append(metric)
        elif isinstance(metric, dict):
            names.extend(metric.keys())
    return names


def _item_fields(resolved: ResolvedBenchmark) -> dict:
    entry = resolved.entry
    dataset = resolved.dataset
    return {
        "name": entry.name,
        "pretty_name": entry.pretty_name,
        "tags": entry.tags,
        "dataset_id": entry.dataset_id,
        "subset_count": len(entry.subset_list),
        "eval_split": entry.eval_split,
        "train_split": entry.train_split,
        "few_shot_num": entry.few_shot_num,
        "metric_names": metric_names(entry),
        "primary_metric": entry.primary_metric_name,
        "sample_count": entry.sample_count,
        "requirements": requirements_view(entry),
        "settings": settings_view(resolved.setting),
        "dataset": BenchmarkDatasetRef(id=dataset.id, status=dataset.status, sample_count=dataset.sample_count)
        if dataset
        else None,
        "can_enable": not enable_blockers(entry, resolved.setting),
        "enable_blockers": enable_blockers(entry, resolved.setting),
    }


def management_item(resolved: ResolvedBenchmark) -> BenchmarkManagementItem:
    return BenchmarkManagementItem(**_item_fields(resolved))


def management_detail(resolved: ResolvedBenchmark) -> BenchmarkManagementDetail:
    entry = resolved.entry
    return BenchmarkManagementDetail(
        **_item_fields(resolved),
        description=entry.description,
        subset_list=entry.subset_list,
        default_subsets=entry.default_subsets,
        effective_subsets=effective_subsets(entry, resolved.setting),
        default_subset=entry.default_subset,
        prompt_template=entry.prompt_template,
        system_prompt=entry.system_prompt,
        metric_list=entry.metric_list,
        aggregation=entry.aggregation,
        evaluation_version=entry.evaluation_version,
        extra_params_spec=entry.extra_params,
        sandbox_config=entry.sandbox_config,
        readme_zh=entry.readme_zh,
        sample_example=entry.sample_example,
    )


def profile_ids_in_use(session: Session, judge_profile_id: uuid.UUID | None, sandbox_profile_id: uuid.UUID | None):
    return session
