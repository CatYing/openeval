import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.urls import validate_base_url

JudgeStrategy = Literal["auto", "rule", "llm", "llm_recall"]
JudgeAggregation = Literal["mean", "median", "majority_vote"]
PositionSwap = Literal["auto", "on", "off"]
SandboxEngine = Literal["docker", "volcengine"]


class JudgePolicy(BaseModel):
    strategy: JudgeStrategy = "auto"
    repeats: int = Field(default=1, ge=1, le=10)
    position_swap: PositionSwap = "auto"
    aggregation: JudgeAggregation = "mean"
    min_valid_judges: int = Field(default=1, ge=1, le=1)


class ProfileRef(BaseModel):
    id: uuid.UUID
    name: str


class JudgeProfileCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    model_id: str = Field(min_length=1, max_length=200)
    base_url: str = Field(min_length=1, max_length=2000)
    api_key: str | None = Field(default=None, max_length=4000)
    eval_type: Literal["openai_api", "openai_responses_api", "anthropic_api", "litellm"] = "openai_api"
    generation_config: dict[str, Any] = Field(default_factory=dict)
    model_args: dict[str, Any] = Field(default_factory=dict)

    @field_validator("base_url")
    @classmethod
    def _base_url(cls, value: str) -> str:
        return validate_base_url(value)

    @field_validator("api_key")
    @classmethod
    def _api_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class JudgeProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    model_id: str | None = Field(default=None, min_length=1, max_length=200)
    base_url: str | None = Field(default=None, min_length=1, max_length=2000)
    api_key: str | None = Field(default=None, max_length=4000)
    eval_type: Literal["openai_api", "openai_responses_api", "anthropic_api", "litellm"] | None = None
    generation_config: dict[str, Any] | None = None
    model_args: dict[str, Any] | None = None

    @field_validator("base_url")
    @classmethod
    def _base_url(cls, value: str | None) -> str | None:
        return validate_base_url(value) if value is not None else None

    @field_validator("api_key")
    @classmethod
    def _api_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class JudgeProfileItem(BaseModel):
    id: uuid.UUID
    name: str
    model_id: str
    base_url: str
    eval_type: str
    api_key_configured: bool
    generation_config: dict[str, Any]
    model_args: dict[str, Any]
    last_test_at: datetime | None
    last_test_ok: bool | None
    last_test_message: str | None
    created_at: datetime
    updated_at: datetime


class SandboxProfileCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    engine: SandboxEngine = "docker"
    base_url: str = Field(min_length=1, max_length=2000)
    check_url: str | None = Field(default=None, max_length=2000)
    api_key: str | None = Field(default=None, max_length=4000)
    request_timeout: int = Field(default=600, ge=1, le=86400)
    default_config: dict[str, Any] = Field(default_factory=dict)
    pool_size: int | None = Field(default=None, ge=1, le=64)

    @field_validator("base_url")
    @classmethod
    def _base_url(cls, value: str) -> str:
        return validate_base_url(value)

    @field_validator("check_url")
    @classmethod
    def _check_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return validate_base_url(value)

    @field_validator("api_key")
    @classmethod
    def _api_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class SandboxProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    engine: SandboxEngine | None = None
    base_url: str | None = Field(default=None, min_length=1, max_length=2000)
    check_url: str | None = Field(default=None, max_length=2000)
    clear_check_url: bool = False
    api_key: str | None = Field(default=None, max_length=4000)
    request_timeout: int | None = Field(default=None, ge=1, le=86400)
    default_config: dict[str, Any] | None = None
    pool_size: int | None = Field(default=None, ge=1, le=64)
    clear_pool_size: bool = False

    @field_validator("base_url")
    @classmethod
    def _base_url(cls, value: str | None) -> str | None:
        return validate_base_url(value) if value is not None else None

    @field_validator("check_url")
    @classmethod
    def _check_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return validate_base_url(value)

    @field_validator("api_key")
    @classmethod
    def _api_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class SandboxProfileItem(BaseModel):
    id: uuid.UUID
    name: str
    engine: str
    base_url: str
    check_url: str | None
    api_key_configured: bool
    request_timeout: int
    default_config: dict[str, Any]
    pool_size: int | None
    last_check_at: datetime | None
    last_check_ok: bool | None
    last_check_message: str | None
    created_at: datetime
    updated_at: datetime


class CheckResult(BaseModel):
    ok: bool
    latency_ms: int
    message: str


class BenchmarkSettingsInput(BaseModel):
    enabled: bool | None = None
    judge_profile_id: uuid.UUID | None = None
    clear_judge_profile: bool = False
    judge_policy: JudgePolicy | None = None
    sandbox_profile_id: uuid.UUID | None = None
    clear_sandbox_profile: bool = False
    extra_params: dict[str, Any] | None = None
    subset_list: list[str] | None = Field(default=None, max_length=200)
    clear_subset_list: bool = False
    notes: str | None = Field(default=None, max_length=4000)


class BenchmarkSettingsView(BaseModel):
    enabled: bool
    judge_profile: ProfileRef | None
    judge_policy: JudgePolicy | None
    sandbox_profile: ProfileRef | None
    extra_params: dict[str, Any]
    subset_list: list[str] | None
    notes: str
    updated_at: datetime | None


class BenchmarkRequirements(BaseModel):
    scoring_policy: str
    judge_required: bool
    judge_by_default: bool
    has_judge_definition: bool
    supports_position_swap: bool
    sandbox_mode: str
    sandbox_image: str | None
    review_timeout: float | None
    pip_requirements: list[str]
    import_modules: list[str]
    nltk_resources: list[str]
    custom_loader: list[str]
    split_as_subset: bool
    reformat_subset: bool
    snapshot_compatible: bool
    limitation: str | None


class BenchmarkDatasetRef(BaseModel):
    id: uuid.UUID
    status: str
    sample_count: int | None


class BenchmarkManagementItem(BaseModel):
    name: str
    pretty_name: str
    tags: list[str]
    dataset_id: str
    subset_count: int
    eval_split: str | None
    train_split: str | None
    few_shot_num: int
    metric_names: list[str]
    primary_metric: str | None
    sample_count: int | None
    requirements: BenchmarkRequirements
    settings: BenchmarkSettingsView
    dataset: BenchmarkDatasetRef | None
    can_enable: bool
    enable_blockers: list[str]


class BenchmarkManagementDetail(BenchmarkManagementItem):
    description: str
    subset_list: list[str]
    default_subsets: list[str]
    effective_subsets: list[str]
    default_subset: str
    prompt_template: str | None
    system_prompt: str | None
    metric_list: list[Any]
    aggregation: str
    evaluation_version: str
    extra_params_spec: dict[str, Any]
    sandbox_config: dict[str, Any]
    readme_zh: str
    sample_example: dict[str, Any] | None


class BenchmarkManagementPage(BaseModel):
    evalscope_version: str
    items: list[BenchmarkManagementItem]
