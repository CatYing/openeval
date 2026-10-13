import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


DATASET_STATUSES = ("importing", "ready", "failed")
IMPORT_STATUSES = ("queued", "running", "succeeded", "failed", "cancelled")
IMPORT_ACTIVE_STATUSES = ("queued", "running")
IMPORT_STAGES = ("resolving_source", "downloading", "validating", "uploading", "publishing")
LOG_LEVELS = ("debug", "info", "warning", "error")


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (Index("ix_datasets_status_updated_at", "status", "updated_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    benchmark_name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    pretty_name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    source_dataset_id: Mapped[str] = mapped_column(Text, nullable=False)
    dataset_hub: Mapped[str] = mapped_column(Text, nullable=False)
    eval_split: Mapped[str | None] = mapped_column(Text)
    train_split: Mapped[str | None] = mapped_column(Text)
    subset_list: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    metric_list: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    primary_metric: Mapped[str | None] = mapped_column(Text)
    few_shot_num: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prompt_template: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    storage_prefix: Mapped[str | None] = mapped_column(Text)
    sample_count: Mapped[int | None] = mapped_column(Integer)
    split_counts: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    columns: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    sample_preview: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    total_size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    content_sha256: Mapped[str | None] = mapped_column(Text)
    evalscope_version: Mapped[str | None] = mapped_column(Text)
    latest_import_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    imports: Mapped[list["DatasetImport"]] = relationship(back_populates="dataset")


class DatasetImport(Base):
    __tablename__ = "dataset_imports"
    __table_args__ = (
        Index("ix_dataset_imports_dataset_created", "dataset_id", "created_at"),
        Index("ix_dataset_imports_status", "status"),
        Index(
            "ux_dataset_imports_active_dataset",
            "dataset_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("datasets.id"), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    stage: Mapped[str | None] = mapped_column(Text)
    progress_processed: Mapped[int | None] = mapped_column(Integer)
    progress_total: Mapped[int | None] = mapped_column(Integer)
    progress_unit: Mapped[str | None] = mapped_column(Text)
    job_name: Mapped[str] = mapped_column(Text, nullable=False)
    callback_token_hash: Mapped[str] = mapped_column(Text, nullable=False)
    last_sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    retry_of_import_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    dataset: Mapped[Dataset] = relationship(back_populates="imports")
    logs: Mapped[list["DatasetImportLog"]] = relationship(back_populates="dataset_import")


class DatasetImportLog(Base):
    __tablename__ = "dataset_import_logs"
    __table_args__ = (UniqueConstraint("import_id", "sequence", name="ux_dataset_import_logs_sequence"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    import_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("dataset_imports.id"), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    level: Mapped[str] = mapped_column(Text, nullable=False)
    stage: Mapped[str | None] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    dataset_import: Mapped[DatasetImport] = relationship(back_populates="logs")


JUDGE_STRATEGIES = ("auto", "rule", "llm", "llm_recall")
JUDGE_AGGREGATIONS = ("mean", "median", "majority_vote")
POSITION_SWAPS = ("auto", "on", "off")
SANDBOX_ENGINES = ("docker", "volcengine")


class JudgeProfile(Base):
    __tablename__ = "judge_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    model_id: Mapped[str] = mapped_column(Text, nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    eval_type: Mapped[str] = mapped_column(Text, nullable=False, default="openai_api")
    secret_name: Mapped[str] = mapped_column(Text, nullable=False)
    api_key_configured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    generation_config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    model_args: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean)
    last_test_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class SandboxProfile(Base):
    __tablename__ = "sandbox_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    engine: Mapped[str] = mapped_column(Text, nullable=False, default="docker")
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    check_url: Mapped[str | None] = mapped_column(Text)
    secret_name: Mapped[str] = mapped_column(Text, nullable=False)
    api_key_configured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    request_timeout: Mapped[int] = mapped_column(Integer, nullable=False, default=600)
    default_config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    pool_size: Mapped[int | None] = mapped_column(Integer)
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_check_ok: Mapped[bool | None] = mapped_column(Boolean)
    last_check_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class BenchmarkSetting(Base):
    __tablename__ = "benchmark_settings"

    benchmark_name: Mapped[str] = mapped_column(Text, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    judge_profile_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("judge_profiles.id"))
    judge_policy: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    sandbox_profile_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("sandbox_profiles.id"))
    extra_params: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    # 引入与评估使用的 subset；为空时取目录里的默认值
    subset_list: Mapped[list[str] | None] = mapped_column(JSONB)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    judge_profile: Mapped[JudgeProfile | None] = relationship()
    sandbox_profile: Mapped[SandboxProfile | None] = relationship()


TASK_STATUSES = ("queued", "running", "succeeded", "partial", "failed", "cancelled")
RUN_STATUSES = ("queued", "running", "succeeded", "failed", "cancelled")
RUN_ACTIVE_STATUSES = ("queued", "running")
ATTEMPT_STATUSES = ("queued", "running", "succeeded", "failed", "cancelled")
ATTEMPT_ACTIVE_STATUSES = ("queued", "running")
EVALUATION_STAGES = ("preparing", "evaluating", "uploading", "publishing")
ARTIFACT_KINDS = ("report", "predictions", "reviews", "log", "config")


class EvaluationTask(Base):
    __tablename__ = "evaluation_tasks"
    __table_args__ = (
        Index("ix_evaluation_tasks_status_created", "status", "created_at"),
        Index("ix_evaluation_tasks_model_id", "model_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    model_id: Mapped[str] = mapped_column(Text, nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    secret_name: Mapped[str] = mapped_column(Text, nullable=False)
    api_key_configured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    extra_header_names: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    generation_config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    eval_batch_size: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    average_score: Mapped[float | None] = mapped_column(Numeric(7, 2))
    run_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    succeeded_run_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sample_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sample_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sample_errored: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    runs: Mapped[list["EvaluationRun"]] = relationship(back_populates="task", order_by="EvaluationRun.created_at")


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"
    __table_args__ = (
        Index("ix_evaluation_runs_task", "task_id"),
        Index("ix_evaluation_runs_dataset_status", "dataset_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("evaluation_tasks.id"), nullable=False)
    dataset_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("datasets.id"), nullable=False)
    benchmark_name: Mapped[str] = mapped_column(Text, nullable=False)
    dataset_storage_prefix: Mapped[str] = mapped_column(Text, nullable=False)
    overrides: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    judge_profile_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("judge_profiles.id"))
    judge_policy: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    sandbox_profile_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("sandbox_profiles.id"))
    extra_params: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_attempt_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    sample_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sample_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sample_errored: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    score: Mapped[float | None] = mapped_column(Numeric(7, 2))
    primary_metric: Mapped[str | None] = mapped_column(Text)
    metrics: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    execution_summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    perf_summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    artifacts: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    evalscope_version: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    task: Mapped[EvaluationTask] = relationship(back_populates="runs")
    dataset: Mapped[Dataset] = relationship()
    judge_profile: Mapped[JudgeProfile | None] = relationship()
    sandbox_profile: Mapped[SandboxProfile | None] = relationship()
    attempts: Mapped[list["EvaluationAttempt"]] = relationship(
        back_populates="run", order_by="EvaluationAttempt.attempt_number"
    )


class EvaluationAttempt(Base):
    __tablename__ = "evaluation_attempts"
    __table_args__ = (
        UniqueConstraint("run_id", "attempt_number", name="ux_evaluation_attempts_number"),
        Index(
            "ux_evaluation_attempts_active_run",
            "run_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        Index("ix_evaluation_attempts_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("evaluation_runs.id"), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    job_name: Mapped[str | None] = mapped_column(Text)
    callback_token_hash: Mapped[str] = mapped_column(Text, nullable=False)
    last_sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stage: Mapped[str | None] = mapped_column(Text)
    progress_processed: Mapped[int | None] = mapped_column(Integer)
    progress_total: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    resume_from_attempt_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    storage_prefix: Mapped[str] = mapped_column(Text, nullable=False)
    artifacts_uploaded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    run: Mapped[EvaluationRun] = relationship(back_populates="attempts")


class EvaluationAttemptLog(Base):
    __tablename__ = "evaluation_attempt_logs"
    __table_args__ = (UniqueConstraint("attempt_id", "sequence", name="ux_evaluation_attempt_logs_sequence"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    attempt_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("evaluation_attempts.id"), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    level: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    stage: Mapped[str | None] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text, nullable=False)


class EvaluationSampleResult(Base):
    __tablename__ = "evaluation_sample_results"
    __table_args__ = (
        UniqueConstraint("run_id", "subset", "sample_index", name="ux_evaluation_sample_results_sample"),
        Index("ix_evaluation_sample_results_run_status", "run_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("evaluation_runs.id"), nullable=False)
    attempt_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    subset: Mapped[str] = mapped_column(Text, nullable=False)
    sample_index: Mapped[int] = mapped_column(Integer, nullable=False)
    input_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    target: Mapped[str | None] = mapped_column(Text)
    prediction: Mapped[str | None] = mapped_column(Text)
    extracted_prediction: Mapped[str | None] = mapped_column(Text)
    score: Mapped[float | None] = mapped_column(Numeric(9, 6))
    metric_values: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_seconds: Mapped[float | None] = mapped_column(Numeric(10, 3))


class ScoreTask(Base):
    __tablename__ = "score_tasks"
    __table_args__ = (Index("ix_score_tasks_model_id", "model_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    model_id: Mapped[str] = mapped_column(Text, nullable=False)
    average_score: Mapped[float | None] = mapped_column(Numeric(7, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    entries: Mapped[list["ScoreEntry"]] = relationship(
        back_populates="task", order_by="ScoreEntry.created_at", cascade="all, delete-orphan"
    )


class ScoreEntry(Base):
    __tablename__ = "score_entries"
    __table_args__ = (Index("ix_score_entries_dataset", "dataset_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("score_tasks.id", ondelete="CASCADE"), nullable=False)
    dataset_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("datasets.id"), nullable=False)
    score: Mapped[float] = mapped_column(Numeric(7, 2), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    task: Mapped[ScoreTask] = relationship(back_populates="entries")
    dataset: Mapped[Dataset] = relationship()


class Leaderboard(Base):
    __tablename__ = "leaderboards"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    normalized_name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    datasets: Mapped[list["LeaderboardDataset"]] = relationship(
        back_populates="leaderboard", order_by="LeaderboardDataset.position", cascade="all, delete-orphan"
    )


class LeaderboardDataset(Base):
    __tablename__ = "leaderboard_datasets"
    __table_args__ = (Index("ix_leaderboard_datasets_dataset", "dataset_id"),)

    leaderboard_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("leaderboards.id", ondelete="CASCADE"), primary_key=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("datasets.id"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    leaderboard: Mapped[Leaderboard] = relationship(back_populates="datasets")
    dataset: Mapped[Dataset] = relationship()
