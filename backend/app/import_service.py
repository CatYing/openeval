import hashlib
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import catalog_service
from app.catalog import BenchmarkCatalog, BenchmarkCatalogEntry
from app.errors import ApiError
from app.kubernetes_jobs import JobManager, job_name_for_import
from app.models import IMPORT_ACTIVE_STATUSES, Dataset, DatasetImport, DatasetImportLog, utcnow
from app.schemas import CompletionEvent, LogEvent, ProgressEvent, RunnerEvent
from app.settings import Settings

JOB_MISSING_GRACE = timedelta(seconds=60)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def storage_prefix_for(dataset_id: uuid.UUID, import_id: uuid.UUID) -> str:
    return f"datasets/{dataset_id}/imports/{import_id}/"


def _dataset_from_entry(entry: BenchmarkCatalogEntry, settings: Settings) -> Dataset:
    return Dataset(
        id=uuid.uuid4(),
        benchmark_name=entry.benchmark_name,
        pretty_name=entry.pretty_name,
        description=entry.description,
        tags=list(entry.tags),
        source_dataset_id=entry.dataset_id,
        dataset_hub=settings.evalscope_dataset_hub,
        eval_split=entry.eval_split,
        train_split=entry.train_split,
        subset_list=list(entry.subset_list),
        metric_list=list(entry.metric_list),
        primary_metric=entry.primary_metric_name,
        few_shot_num=entry.few_shot_num,
        prompt_template=entry.prompt_template,
        category=entry.category,
        status="importing",
    )


def _settle_dataset_after_import(dataset: Dataset) -> None:
    # 引入未成功时，已有快照的数据集恢复为 ready，否则记为 failed
    dataset.status = "ready" if dataset.storage_prefix else "failed"


def _finish_import(dataset_import: DatasetImport, status: str, code: str | None, message: str | None) -> None:
    dataset_import.status = status
    dataset_import.completed_at = utcnow()
    dataset_import.error_code = code
    dataset_import.error_message = message


def create_import(
    session: Session,
    catalog: BenchmarkCatalog,
    jobs: JobManager,
    settings: Settings,
    benchmark_name: str,
    description: str | None,
    tags: list[str] | None,
    retry_of_import_id: uuid.UUID | None = None,
) -> DatasetImport:
    if not catalog.has(benchmark_name):
        raise ApiError(404, "benchmark_not_found", f"目录中没有名为 {benchmark_name} 的 LLM benchmark")
    entry = catalog.get(benchmark_name)
    # 能否引入只取决于快照兼容；是否允许发起评估由评估集管理单独控制
    if not entry.snapshot_compatible:
        raise ApiError(
            422, "benchmark_not_importable", f"benchmark {benchmark_name} 无法用快照方式引入：{entry.limitation}"
        )

    subset_list = catalog_service.effective_subsets(entry, catalog_service.get_setting(session, benchmark_name))
    dataset = session.scalar(select(Dataset).where(Dataset.benchmark_name == benchmark_name).with_for_update())
    if dataset is None:
        dataset = _dataset_from_entry(entry, settings)
        dataset.subset_list = subset_list
        session.add(dataset)
        session.flush()
    else:
        active = session.scalar(
            select(DatasetImport).where(
                DatasetImport.dataset_id == dataset.id, DatasetImport.status.in_(IMPORT_ACTIVE_STATUSES)
            )
        )
        if active is not None:
            raise ApiError(
                409,
                "import_already_active",
                f"数据集 {dataset.pretty_name} 已有进行中的引入任务",
                {"import_id": str(active.id)},
            )
    if description is not None:
        dataset.description = description
    if tags is not None:
        dataset.tags = tags
    # 再次引入时按当前设置的 subset 重新下载与统计
    dataset.subset_list = subset_list

    token = secrets.token_urlsafe(32)
    import_id = uuid.uuid4()
    dataset_import = DatasetImport(
        id=import_id,
        dataset_id=dataset.id,
        status="queued",
        job_name=job_name_for_import(import_id),
        callback_token_hash=hash_token(token),
        last_sequence=0,
        retry_of_import_id=retry_of_import_id,
    )
    session.add(dataset_import)
    dataset.status = "importing"
    dataset.latest_import_id = import_id
    session.commit()

    jobs.create_import_job(import_id, dataset_import.job_name, token)
    return dataset_import


def get_import(session: Session, import_id: uuid.UUID, lock: bool = False) -> DatasetImport:
    dataset_import = session.get(DatasetImport, import_id, with_for_update=lock)
    if dataset_import is None:
        raise ApiError(404, "import_not_found", "引入任务不存在")
    return dataset_import


def cancel_import(session: Session, jobs: JobManager, import_id: uuid.UUID) -> DatasetImport:
    dataset_import = get_import(session, import_id, lock=True)
    if dataset_import.status not in IMPORT_ACTIVE_STATUSES:
        raise ApiError(409, "import_not_cancellable", f"状态为 {dataset_import.status} 的引入任务不能取消")
    jobs.delete_job(dataset_import.job_name)
    _finish_import(dataset_import, "cancelled", "cancelled", "用户取消了引入任务")
    _settle_dataset_after_import(dataset_import.dataset)
    session.commit()
    return dataset_import


def retry_import(
    session: Session,
    catalog: BenchmarkCatalog,
    jobs: JobManager,
    settings: Settings,
    import_id: uuid.UUID,
) -> DatasetImport:
    previous = get_import(session, import_id)
    if previous.status not in ("failed", "cancelled"):
        raise ApiError(409, "import_not_retryable", f"状态为 {previous.status} 的引入任务不能重试")
    benchmark_name = previous.dataset.benchmark_name
    return create_import(session, catalog, jobs, settings, benchmark_name, None, None, retry_of_import_id=previous.id)


def authenticate_runner(session: Session, import_id: uuid.UUID, token: str, lock: bool) -> DatasetImport:
    dataset_import = session.get(DatasetImport, import_id, with_for_update=lock)
    if dataset_import is None or not secrets.compare_digest(dataset_import.callback_token_hash, hash_token(token)):
        raise ApiError(401, "invalid_callback_token", "回调令牌无效")
    return dataset_import


def apply_runner_events(
    session: Session,
    import_id: uuid.UUID,
    token: str,
    events: list[RunnerEvent],
) -> tuple[DatasetImport, str | None]:
    # 返回更新后的引入任务以及需要清理的旧存储前缀
    dataset_import = authenticate_runner(session, import_id, token, lock=True)
    if dataset_import.status not in IMPORT_ACTIVE_STATUSES:
        raise ApiError(409, "import_finished", f"引入任务已处于终态 {dataset_import.status}")
    dataset = session.get(Dataset, dataset_import.dataset_id, with_for_update=True)
    old_prefix: str | None = None

    for event in events:
        if event.sequence <= dataset_import.last_sequence:
            continue
        if dataset_import.status not in IMPORT_ACTIVE_STATUSES:
            raise ApiError(409, "import_finished", "completion 之后不再接受事件", {"sequence": event.sequence})
        if isinstance(event, ProgressEvent):
            _apply_progress(dataset_import, event)
        elif isinstance(event, LogEvent):
            session.add(
                DatasetImportLog(
                    import_id=dataset_import.id,
                    sequence=event.sequence,
                    occurred_at=event.occurred_at,
                    level=event.level,
                    stage=event.stage,
                    message=event.message,
                )
            )
        elif isinstance(event, CompletionEvent):
            old_prefix = _apply_completion(dataset_import, dataset, event)
        dataset_import.last_sequence = event.sequence

    session.commit()
    return dataset_import, old_prefix


def _apply_progress(dataset_import: DatasetImport, event: ProgressEvent) -> None:
    if dataset_import.status == "queued":
        dataset_import.status = "running"
        dataset_import.started_at = event.occurred_at
    dataset_import.stage = event.stage
    dataset_import.progress_processed = event.processed
    dataset_import.progress_total = event.total
    dataset_import.progress_unit = event.unit


def _apply_completion(dataset_import: DatasetImport, dataset: Dataset, event: CompletionEvent) -> str | None:
    if event.status == "failed":
        assert event.error is not None
        _finish_import(dataset_import, "failed", event.error.code, event.error.message)
        _settle_dataset_after_import(dataset)
        return None

    assert event.summary is not None
    summary = event.summary
    old_prefix = dataset.storage_prefix
    new_prefix = storage_prefix_for(dataset.id, dataset_import.id)
    _finish_import(dataset_import, "succeeded", None, None)
    dataset_import.stage = "publishing"
    dataset.status = "ready"
    dataset.storage_prefix = new_prefix
    dataset.sample_count = summary.sample_count
    dataset.split_counts = [item.model_dump() for item in summary.split_counts]
    dataset.columns = [item.model_dump() for item in summary.columns]
    dataset.sample_preview = summary.sample_preview
    dataset.total_size_bytes = summary.total_size_bytes
    dataset.content_sha256 = summary.content_sha256
    dataset.evalscope_version = summary.evalscope_version
    dataset.imported_at = event.occurred_at
    if old_prefix and old_prefix != new_prefix:
        return old_prefix
    return None


def reconcile_active_imports(session: Session, jobs: JobManager, now: datetime) -> list[uuid.UUID]:
    # 巡检：Job 失败或消失时把引入任务标记为 failed
    failed_ids: list[uuid.UUID] = []
    active = session.scalars(
        select(DatasetImport).where(DatasetImport.status.in_(IMPORT_ACTIVE_STATUSES)).with_for_update(skip_locked=True)
    ).all()
    for dataset_import in active:
        state = jobs.job_state(dataset_import.job_name)
        if state == "failed":
            code, message = "job_failed", "Kubernetes Job 执行失败，未收到 runner 的完成回调"
        elif state == "missing" and now - dataset_import.created_at > JOB_MISSING_GRACE:
            code, message = "job_missing", "Kubernetes Job 不存在，引入任务无法继续"
        elif state == "succeeded":
            code, message = "job_finished_without_completion", "Kubernetes Job 已结束但没有收到完成回调"
        else:
            continue
        _finish_import(dataset_import, "failed", code, message)
        _settle_dataset_after_import(dataset_import.dataset)
        failed_ids.append(dataset_import.id)
    session.commit()
    return failed_ids
