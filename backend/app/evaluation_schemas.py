import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.management_schemas import JudgePolicy, ProfileRef
from app.urls import validate_base_url

RESERVED_HEADER_NAMES = {"host", "content-length", "connection", "authorization"}
SampleStatusFilter = Literal["passed", "partial", "failed"]


class ExtraHeader(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=4000)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        name = value.strip()
        if name.lower() in RESERVED_HEADER_NAMES:
            raise ValueError(f"Header {name} 由系统管理，不能自定义")
        if any(ch.isspace() for ch in name):
            raise ValueError("Header 名称不能包含空白字符")
        return name


def headers_to_dict(headers: list[ExtraHeader]) -> dict[str, str]:
    result: dict[str, str] = {}
    seen: set[str] = set()
    for header in headers:
        key = header.name.lower()
        if key in seen:
            raise ValueError(f"Header {header.name} 重复")
        seen.add(key)
        result[header.name] = header.value
    return result


class GenerationConfigInput(BaseModel):
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1)
    top_p: float | None = Field(default=None, ge=0, le=1)
    seed: int | None = None
    timeout: float | None = Field(default=None, gt=0)
    reasoning_effort: Literal["low", "medium", "high"] | None = None
    extra_body: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {key: value for key, value in self.model_dump().items() if value is not None}


class RunOverridesInput(BaseModel):
    generation: GenerationConfigInput | None = None
    eval_batch_size: int | None = Field(default=None, ge=1, le=64)
    few_shot_num: int | None = Field(default=None, ge=0)
    system_prompt: str | None = Field(default=None, max_length=20000)
    prompt_template: str | None = Field(default=None, max_length=20000)

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {}
        if self.generation is not None and self.generation.to_dict():
            result["generation"] = self.generation.to_dict()
        for key in ("eval_batch_size", "few_shot_num", "system_prompt", "prompt_template"):
            value = getattr(self, key)
            if value is not None:
                result[key] = value
        return result


class DatasetSelection(BaseModel):
    dataset_id: uuid.UUID
    overrides: RunOverridesInput | None = None
    judge_profile_id: uuid.UUID | None = None
    judge_policy: JudgePolicy | None = None
    sandbox_profile_id: uuid.UUID | None = None


class EvaluationTaskCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    model_id: str = Field(min_length=1, max_length=200)
    base_url: str = Field(min_length=1, max_length=2000)
    api_key: str | None = Field(default=None, max_length=4000)
    extra_headers: list[ExtraHeader] = Field(default_factory=list, max_length=20)
    generation_config: GenerationConfigInput = Field(default_factory=GenerationConfigInput)
    eval_batch_size: int = Field(default=8, ge=1, le=64)
    datasets: list[DatasetSelection] = Field(min_length=1, max_length=50)

    @field_validator("base_url")
    @classmethod
    def _base_url(cls, value: str) -> str:
        return validate_base_url(value)

    @field_validator("api_key")
    @classmethod
    def _api_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def _check(self) -> "EvaluationTaskCreateRequest":
        headers_to_dict(self.extra_headers)
        ids = [item.dataset_id for item in self.datasets]
        if len(set(ids)) != len(ids):
            raise ValueError("同一个评估集只能选择一次")
        return self


class ConnectionTestRequest(BaseModel):
    model_id: str = Field(min_length=1, max_length=200)
    base_url: str = Field(min_length=1, max_length=2000)
    api_key: str | None = Field(default=None, max_length=4000)
    extra_headers: list[ExtraHeader] = Field(default_factory=list, max_length=20)

    @field_validator("base_url")
    @classmethod
    def _base_url(cls, value: str) -> str:
        return validate_base_url(value)

    @model_validator(mode="after")
    def _check(self) -> "ConnectionTestRequest":
        headers_to_dict(self.extra_headers)
        return self


class ConnectionTestResponse(BaseModel):
    ok: bool
    latency_ms: int
    reply_preview: str | None
    error: str | None


class RetryRequest(BaseModel):
    api_key: str | None = Field(default=None, max_length=4000)
    extra_headers: list[ExtraHeader] | None = None
    # 续评时可以调小并发数，避开接口限流；写入子任务覆盖值，后续 attempt 沿用
    eval_batch_size: int | None = Field(default=None, ge=1, le=64)

    @model_validator(mode="after")
    def _check(self) -> "RetryRequest":
        if self.extra_headers is not None:
            headers_to_dict(self.extra_headers)
        if self.api_key is not None:
            self.api_key = self.api_key.strip() or None
        return self

    @property
    def replaces_credentials(self) -> bool:
        return self.api_key is not None or self.extra_headers is not None


class AttemptProgress(BaseModel):
    processed: int
    total: int | None


class AttemptError(BaseModel):
    code: str
    message: str


class EvaluationAttemptItem(BaseModel):
    id: uuid.UUID
    attempt_number: int
    status: str
    stage: str | None
    progress: AttemptProgress | None
    job_name: str | None
    error: AttemptError | None
    resume_from_attempt_id: uuid.UUID | None
    artifacts_uploaded: bool
    created_at: datetime
    dispatched_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None


class RunDatasetRef(BaseModel):
    id: uuid.UUID
    benchmark_name: str
    pretty_name: str


class EvaluationRunSummary(BaseModel):
    id: uuid.UUID
    dataset: RunDatasetRef
    status: str
    score: float | None


class EvaluationRunItem(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    dataset: RunDatasetRef
    status: str
    attempt_count: int
    current_attempt: EvaluationAttemptItem | None
    attempts: list[EvaluationAttemptItem]
    overrides: dict[str, Any]
    judge_profile: ProfileRef | None
    judge_policy: JudgePolicy | None
    sandbox_profile: ProfileRef | None
    extra_params: dict[str, Any]
    sample_total: int
    sample_processed: int
    sample_errored: int
    score: float | None
    primary_metric: str | None
    metrics: dict[str, Any] | None
    execution_summary: dict[str, Any] | None
    perf_summary: dict[str, Any] | None
    artifact_kinds: list[str]
    evalscope_version: str | None
    duration_seconds: float | None
    can_cancel: bool
    can_retry: bool
    can_resume: bool
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class EvaluationTaskItem(BaseModel):
    id: uuid.UUID
    name: str
    model_id: str
    status: str
    average_score: float | None
    run_count: int
    succeeded_run_count: int
    sample_total: int
    sample_processed: int
    sample_errored: int
    runs: list[EvaluationRunSummary]
    can_cancel: bool
    can_retry: bool
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class EvaluationTaskDetail(EvaluationTaskItem):
    base_url: str
    api_key_configured: bool
    extra_header_names: list[str]
    generation_config: dict[str, Any]
    eval_batch_size: int
    runner_image: str
    kubernetes_namespace: str
    run_details: list[EvaluationRunItem]


class EvaluationTaskPage(BaseModel):
    items: list[EvaluationTaskItem]
    next_cursor: str | None
    has_more: bool


class EvaluationTasksSummary(BaseModel):
    running: int
    queued: int
    succeeded_today: int
    partial_today: int


class AttemptLogItem(BaseModel):
    sequence: int
    occurred_at: datetime
    level: str
    source: str
    stage: str | None
    message: str


class AttemptLogsResponse(BaseModel):
    items: list[AttemptLogItem]
    has_more: bool


class SampleResultItemOut(BaseModel):
    subset: str
    sample_index: int
    input_text: str
    target: str | None
    prediction: str | None
    extracted_prediction: str | None
    score: float | None
    metric_values: dict[str, Any]
    status: str
    result: SampleStatusFilter
    input_tokens: int | None
    output_tokens: int | None
    latency_seconds: float | None


class SampleCounts(BaseModel):
    passed: int
    partial: int
    failed: int


class SampleResultPage(BaseModel):
    items: list[SampleResultItemOut]
    page: int
    page_size: int
    total_items: int
    total_pages: int
    counts: SampleCounts


class RunDownloadRequest(BaseModel):
    file: Literal["report", "predictions", "reviews", "log", "config"]


class RunDownloadResponse(BaseModel):
    url: str
    expires_at: datetime


# 内部回调


class RunnerTaskInput(BaseModel):
    id: uuid.UUID
    model_id: str
    base_url: str
    generation_config: dict[str, Any]
    eval_batch_size: int


class RunnerRunInput(BaseModel):
    id: uuid.UUID
    benchmark_name: str
    eval_split: str | None
    subset_list: list[str] = Field(default_factory=list)
    overrides: dict[str, Any]
    extra_params: dict[str, Any] = Field(default_factory=dict)
    sample_total: int | None = None


class RunnerJudgeModel(BaseModel):
    judge_id: str
    model_id: str
    api_url: str
    eval_type: str
    generation_config: dict[str, Any]
    model_args: dict[str, Any]
    api_key_env: str


class RunnerJudgeInput(BaseModel):
    strategy: str
    repeats: int
    position_swap: str
    aggregation: str
    min_valid_judges: int
    models: list[RunnerJudgeModel]


class RunnerSandboxManager(BaseModel):
    base_url: str
    timeout: int
    api_key_env: str


class RunnerSandboxInput(BaseModel):
    engine: str
    manager_config: RunnerSandboxManager
    default_config: dict[str, Any]
    pool_size: int | None


class RunnerDatasetInput(BaseModel):
    bucket: str
    snapshot_prefix: str


class RunnerOutputInput(BaseModel):
    bucket: str
    storage_prefix: str


class RunnerResumeInput(BaseModel):
    storage_prefix: str


class AttemptRunnerInput(BaseModel):
    attempt_id: uuid.UUID
    attempt_number: int
    task: RunnerTaskInput
    run: RunnerRunInput
    dataset: RunnerDatasetInput
    output: RunnerOutputInput
    resume_from: RunnerResumeInput | None
    judge: RunnerJudgeInput | None = None
    sandbox: RunnerSandboxInput | None = None


class ArtifactInfo(BaseModel):
    kind: Literal["report", "predictions", "reviews", "log", "config"]
    key: str
    size_bytes: int


class ExecutionSummaryInfo(BaseModel):
    requested: int
    succeeded: int
    errored: int
    incomplete: bool = False


class AttemptSuccessSummary(BaseModel):
    score: float | None
    primary_metric: str | None
    metrics: dict[str, float]
    sample_total: int
    execution_summary: ExecutionSummaryInfo
    report: dict[str, Any]
    perf_summary: dict[str, Any] | None = None
    artifacts: list[ArtifactInfo]
    evalscope_version: str


class AttemptProgressEvent(BaseModel):
    type: Literal["progress"]
    sequence: int = Field(ge=1)
    occurred_at: datetime
    stage: Literal["preparing", "evaluating", "uploading", "publishing"]
    processed: int = Field(ge=0)
    total: int | None = Field(default=None, ge=0)
    # runner 定期把评估输出上传为检查点后置为真，Job 被强杀时也能从检查点续跑
    artifacts_uploaded: bool = False


class AttemptLogEvent(BaseModel):
    type: Literal["log"]
    sequence: int = Field(ge=1)
    occurred_at: datetime
    level: Literal["debug", "info", "warning", "error"]
    source: Literal["runner", "evalscope"]
    stage: str | None = None
    message: str = Field(max_length=8000)


class AttemptCompletionEvent(BaseModel):
    type: Literal["completion"]
    sequence: int = Field(ge=1)
    occurred_at: datetime
    status: Literal["succeeded", "failed"]
    summary: AttemptSuccessSummary | None = None
    error: AttemptError | None = None
    artifacts_uploaded: bool = False

    @model_validator(mode="after")
    def _check_payload(self) -> "AttemptCompletionEvent":
        if self.status == "succeeded" and self.summary is None:
            raise ValueError("succeeded 的 completion 必须带 summary")
        if self.status == "failed" and self.error is None:
            raise ValueError("failed 的 completion 必须带 error")
        return self


AttemptEvent = Annotated[AttemptProgressEvent | AttemptLogEvent | AttemptCompletionEvent, Field(discriminator="type")]


class AttemptEventsRequest(BaseModel):
    events: list[AttemptEvent] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _check_sequence(self) -> "AttemptEventsRequest":
        sequences = [event.sequence for event in self.events]
        if any(later <= earlier for earlier, later in zip(sequences, sequences[1:], strict=False)):
            raise ValueError("events 的 sequence 必须严格递增")
        return self


class AttemptEventsResponse(BaseModel):
    accepted_through_sequence: int
    attempt_status: str


class SampleResultIn(BaseModel):
    subset: str = Field(min_length=1, max_length=200)
    sample_index: int = Field(ge=0)
    input_text: str = Field(max_length=4000)
    target: str | None = None
    prediction: str | None = None
    extracted_prediction: str | None = None
    score: float | None = None
    metric_values: dict[str, Any] = Field(default_factory=dict)
    status: str = Field(min_length=1, max_length=64)
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_seconds: float | None = None


class SampleResultsRequest(BaseModel):
    items: list[SampleResultIn] = Field(min_length=1, max_length=500)


class SampleResultsResponse(BaseModel):
    accepted: int
