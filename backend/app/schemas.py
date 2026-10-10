import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

MAX_TAG_COUNT = 20
MAX_TAG_LENGTH = 32


def normalize_tags(tags: list[str]) -> list[str]:
    # 去除首尾空白、忽略大小写去重、限制数量与长度
    seen: set[str] = set()
    result: list[str] = []
    for raw in tags:
        tag = raw.strip()
        if not tag:
            continue
        if len(tag) > MAX_TAG_LENGTH:
            raise ValueError(f"tag 长度超过 {MAX_TAG_LENGTH} 个字符: {tag}")
        key = tag.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(tag)
    if len(result) > MAX_TAG_COUNT:
        raise ValueError(f"tag 数量超过 {MAX_TAG_COUNT} 个")
    return result


class DatasetRef(BaseModel):
    id: uuid.UUID
    status: str


class BenchmarkCatalogItem(BaseModel):
    benchmark_name: str
    pretty_name: str
    category: str
    tags: list[str]
    dataset_id: str
    eval_split: str | None
    metric_list: list[Any]
    primary_metric: str | None
    sample_count: int | None
    enabled: bool
    dataset: DatasetRef | None
    scoring_policy: str
    sandbox_mode: str
    snapshot_compatible: bool
    pip_requirements: list[str]
    disabled_reason: str | None


class BenchmarkCatalogDetail(BenchmarkCatalogItem):
    train_split: str | None
    subset_list: list[str]
    # 引入时实际使用的 subset（评估集管理的选择或目录默认值）
    import_subsets: list[str]
    few_shot_num: int
    prompt_template: str | None
    description: str
    readme_zh: str
    readme_en: str
    sample_example: dict[str, Any] | None


class BenchmarkCatalogResponse(BaseModel):
    items: list[BenchmarkCatalogItem]


class ImportProgress(BaseModel):
    processed: int
    total: int | None
    unit: str | None


class ImportErrorInfo(BaseModel):
    code: str
    message: str


class DatasetImportRef(BaseModel):
    id: uuid.UUID
    status: str
    stage: str | None
    progress: ImportProgress | None
    error: ImportErrorInfo | None


class DatasetSummary(BaseModel):
    id: uuid.UUID
    benchmark_name: str
    pretty_name: str
    description: str
    tags: list[str]
    source_dataset_id: str
    dataset_hub: str
    eval_split: str | None
    metric_list: list[Any]
    primary_metric: str | None
    category: str | None
    status: str
    sample_count: int | None
    total_size_bytes: int | None
    imported_at: datetime | None
    latest_import: DatasetImportRef | None
    evaluation_enabled: bool
    created_at: datetime
    updated_at: datetime


class SplitCount(BaseModel):
    split: str
    sample_count: int


class ColumnInfo(BaseModel):
    name: str
    data_type: str


class DatasetDetail(DatasetSummary):
    train_split: str | None
    subset_list: list[str]
    few_shot_num: int
    prompt_template: str | None
    split_counts: list[SplitCount]
    columns: list[ColumnInfo]
    sample_preview: list[dict[str, Any]]
    content_sha256: str | None
    evalscope_version: str | None
    storage_prefix: str | None
    download_available: bool


class DatasetPage(BaseModel):
    items: list[DatasetSummary]
    next_cursor: str | None
    has_more: bool


class DatasetTagsResponse(BaseModel):
    tags: list[str]


class DatasetUpdateRequest(BaseModel):
    # evalscope 的中文说明最长约 1.6 万字符
    description: str | None = Field(default=None, max_length=20000)
    tags: list[str] | None = None

    @field_validator("tags")
    @classmethod
    def _normalize(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_tags(value)


class DownloadRequest(BaseModel):
    file: Literal["manifest"]


class DownloadResponse(BaseModel):
    url: str
    expires_at: datetime


class DatasetImportCreateRequest(BaseModel):
    benchmark_name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=20000)
    tags: list[str] | None = None

    @field_validator("tags")
    @classmethod
    def _normalize(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_tags(value)


class ImportDatasetRef(BaseModel):
    id: uuid.UUID
    benchmark_name: str
    pretty_name: str
    source_dataset_id: str
    dataset_hub: str


class DatasetImportItem(BaseModel):
    id: uuid.UUID
    dataset: ImportDatasetRef
    status: str
    stage: str | None
    progress: ImportProgress | None
    job_name: str
    error: ImportErrorInfo | None
    retry_of_import_id: uuid.UUID | None
    can_cancel: bool
    can_retry: bool
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    updated_at: datetime


class DatasetImportPage(BaseModel):
    items: list[DatasetImportItem]
    next_cursor: str | None
    has_more: bool


class DatasetImportLogItem(BaseModel):
    sequence: int
    occurred_at: datetime
    level: str
    stage: str | None
    message: str


class DatasetImportLogsResponse(BaseModel):
    items: list[DatasetImportLogItem]
    has_more: bool


class RunnerOutput(BaseModel):
    bucket: str
    storage_prefix: str


class RunnerInput(BaseModel):
    import_id: uuid.UUID
    benchmark_name: str
    source_dataset_id: str
    dataset_hub: str
    eval_split: str | None
    subset_list: list[str]
    extra_params: dict[str, Any] = Field(default_factory=dict)
    output: RunnerOutput


class ImportSummary(BaseModel):
    sample_count: int
    split_counts: list[SplitCount]
    columns: list[ColumnInfo]
    sample_preview: list[dict[str, Any]]
    total_size_bytes: int
    file_count: int
    content_sha256: str
    evalscope_version: str
    manifest_key: str


class ProgressEvent(BaseModel):
    type: Literal["progress"]
    sequence: int = Field(ge=1)
    occurred_at: datetime
    stage: Literal["resolving_source", "downloading", "validating", "uploading", "publishing"]
    processed: int = Field(ge=0)
    total: int | None = Field(default=None, ge=0)
    unit: str | None = None


class LogEvent(BaseModel):
    type: Literal["log"]
    sequence: int = Field(ge=1)
    occurred_at: datetime
    level: Literal["debug", "info", "warning", "error"]
    stage: str | None = None
    message: str = Field(max_length=8000)


class CompletionEvent(BaseModel):
    type: Literal["completion"]
    sequence: int = Field(ge=1)
    occurred_at: datetime
    status: Literal["succeeded", "failed"]
    summary: ImportSummary | None = None
    error: ImportErrorInfo | None = None

    @model_validator(mode="after")
    def _check_payload(self) -> "CompletionEvent":
        if self.status == "succeeded" and self.summary is None:
            raise ValueError("succeeded 的 completion 必须带 summary")
        if self.status == "failed" and self.error is None:
            raise ValueError("failed 的 completion 必须带 error")
        return self


RunnerEvent = Annotated[ProgressEvent | LogEvent | CompletionEvent, Field(discriminator="type")]


class RunnerEventsRequest(BaseModel):
    events: list[RunnerEvent] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _check_sequence(self) -> "RunnerEventsRequest":
        sequences = [event.sequence for event in self.events]
        if any(later <= earlier for earlier, later in zip(sequences, sequences[1:], strict=False)):
            raise ValueError("events 的 sequence 必须严格递增")
        return self


class RunnerEventsResponse(BaseModel):
    accepted_through_sequence: int
    import_status: str
