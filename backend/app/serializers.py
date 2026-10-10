from app.models import IMPORT_ACTIVE_STATUSES, Dataset, DatasetImport
from app.schemas import (
    ColumnInfo,
    DatasetDetail,
    DatasetImportItem,
    DatasetImportRef,
    DatasetSummary,
    ImportDatasetRef,
    ImportErrorInfo,
    ImportProgress,
    SplitCount,
)


def import_progress(dataset_import: DatasetImport) -> ImportProgress | None:
    if dataset_import.progress_processed is None:
        return None
    return ImportProgress(
        processed=dataset_import.progress_processed,
        total=dataset_import.progress_total,
        unit=dataset_import.progress_unit,
    )


def import_error(dataset_import: DatasetImport) -> ImportErrorInfo | None:
    if dataset_import.error_code is None:
        return None
    return ImportErrorInfo(code=dataset_import.error_code, message=dataset_import.error_message or "")


def import_ref(dataset_import: DatasetImport | None) -> DatasetImportRef | None:
    if dataset_import is None:
        return None
    return DatasetImportRef(
        id=dataset_import.id,
        status=dataset_import.status,
        stage=dataset_import.stage,
        progress=import_progress(dataset_import),
        error=import_error(dataset_import),
    )


def _summary_fields(dataset: Dataset, latest_import: DatasetImport | None, evaluation_enabled: bool) -> dict:
    return {
        "evaluation_enabled": evaluation_enabled,
        "id": dataset.id,
        "benchmark_name": dataset.benchmark_name,
        "pretty_name": dataset.pretty_name,
        "description": dataset.description,
        "tags": dataset.tags,
        "source_dataset_id": dataset.source_dataset_id,
        "dataset_hub": dataset.dataset_hub,
        "eval_split": dataset.eval_split,
        "metric_list": dataset.metric_list,
        "primary_metric": dataset.primary_metric,
        "category": dataset.category,
        "status": dataset.status,
        "sample_count": dataset.sample_count,
        "total_size_bytes": dataset.total_size_bytes,
        "imported_at": dataset.imported_at,
        "latest_import": import_ref(latest_import),
        "created_at": dataset.created_at,
        "updated_at": dataset.updated_at,
    }


def dataset_summary(dataset: Dataset, latest_import: DatasetImport | None, evaluation_enabled: bool) -> DatasetSummary:
    return DatasetSummary(**_summary_fields(dataset, latest_import, evaluation_enabled))


def dataset_detail(dataset: Dataset, latest_import: DatasetImport | None, evaluation_enabled: bool) -> DatasetDetail:
    return DatasetDetail(
        **_summary_fields(dataset, latest_import, evaluation_enabled),
        train_split=dataset.train_split,
        subset_list=dataset.subset_list,
        few_shot_num=dataset.few_shot_num,
        prompt_template=dataset.prompt_template,
        split_counts=[SplitCount(**item) for item in (dataset.split_counts or [])],
        columns=[ColumnInfo(**item) for item in (dataset.columns or [])],
        sample_preview=dataset.sample_preview or [],
        content_sha256=dataset.content_sha256,
        evalscope_version=dataset.evalscope_version,
        storage_prefix=dataset.storage_prefix,
        download_available=dataset.storage_prefix is not None,
    )


def import_item(dataset_import: DatasetImport) -> DatasetImportItem:
    dataset = dataset_import.dataset
    return DatasetImportItem(
        id=dataset_import.id,
        dataset=ImportDatasetRef(
            id=dataset.id,
            benchmark_name=dataset.benchmark_name,
            pretty_name=dataset.pretty_name,
            source_dataset_id=dataset.source_dataset_id,
            dataset_hub=dataset.dataset_hub,
        ),
        status=dataset_import.status,
        stage=dataset_import.stage,
        progress=import_progress(dataset_import),
        job_name=dataset_import.job_name,
        error=import_error(dataset_import),
        retry_of_import_id=dataset_import.retry_of_import_id,
        can_cancel=dataset_import.status in IMPORT_ACTIVE_STATUSES,
        can_retry=dataset_import.status in ("failed", "cancelled"),
        created_at=dataset_import.created_at,
        started_at=dataset_import.started_at,
        completed_at=dataset_import.completed_at,
        updated_at=dataset_import.updated_at,
    )
