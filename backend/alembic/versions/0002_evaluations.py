import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_evaluations"
down_revision = "0001_datasets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evaluation_tasks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("model_id", sa.Text(), nullable=False),
        sa.Column("base_url", sa.Text(), nullable=False),
        sa.Column("secret_name", sa.Text(), nullable=False),
        sa.Column("api_key_configured", sa.Boolean(), nullable=False),
        sa.Column("extra_header_names", JSONB(), nullable=False),
        sa.Column("generation_config", JSONB(), nullable=False),
        sa.Column("eval_batch_size", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("average_score", sa.Numeric(7, 2)),
        sa.Column("run_count", sa.Integer(), nullable=False),
        sa.Column("succeeded_run_count", sa.Integer(), nullable=False),
        sa.Column("sample_total", sa.Integer(), nullable=False),
        sa.Column("sample_processed", sa.Integer(), nullable=False),
        sa.Column("sample_errored", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_evaluation_tasks_status_created", "evaluation_tasks", ["status", "created_at"])
    op.create_index("ix_evaluation_tasks_model_id", "evaluation_tasks", ["model_id"])

    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("evaluation_tasks.id"), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), sa.ForeignKey("datasets.id"), nullable=False),
        sa.Column("benchmark_name", sa.Text(), nullable=False),
        sa.Column("dataset_storage_prefix", sa.Text(), nullable=False),
        sa.Column("overrides", JSONB(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("current_attempt_id", sa.Uuid()),
        sa.Column("sample_total", sa.Integer(), nullable=False),
        sa.Column("sample_processed", sa.Integer(), nullable=False),
        sa.Column("sample_errored", sa.Integer(), nullable=False),
        sa.Column("score", sa.Numeric(7, 2)),
        sa.Column("primary_metric", sa.Text()),
        sa.Column("metrics", JSONB()),
        sa.Column("report", JSONB()),
        sa.Column("execution_summary", JSONB()),
        sa.Column("perf_summary", JSONB()),
        sa.Column("artifacts", JSONB()),
        sa.Column("evalscope_version", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_evaluation_runs_task", "evaluation_runs", ["task_id"])
    op.create_index("ix_evaluation_runs_dataset_status", "evaluation_runs", ["dataset_id", "status"])

    op.create_table(
        "evaluation_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("evaluation_runs.id"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("job_name", sa.Text()),
        sa.Column("callback_token_hash", sa.Text(), nullable=False),
        sa.Column("last_sequence", sa.Integer(), nullable=False),
        sa.Column("stage", sa.Text()),
        sa.Column("progress_processed", sa.Integer()),
        sa.Column("progress_total", sa.Integer()),
        sa.Column("error_code", sa.Text()),
        sa.Column("error_message", sa.Text()),
        sa.Column("resume_from_attempt_id", sa.Uuid()),
        sa.Column("storage_prefix", sa.Text(), nullable=False),
        sa.Column("artifacts_uploaded", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("run_id", "attempt_number", name="ux_evaluation_attempts_number"),
    )
    op.create_index(
        "ux_evaluation_attempts_active_run",
        "evaluation_attempts",
        ["run_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.create_index("ix_evaluation_attempts_status", "evaluation_attempts", ["status"])

    op.create_table(
        "evaluation_attempt_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("attempt_id", sa.Uuid(), sa.ForeignKey("evaluation_attempts.id"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("level", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("stage", sa.Text()),
        sa.Column("message", sa.Text(), nullable=False),
        sa.UniqueConstraint("attempt_id", "sequence", name="ux_evaluation_attempt_logs_sequence"),
    )

    op.create_table(
        "evaluation_sample_results",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("evaluation_runs.id"), nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("subset", sa.Text(), nullable=False),
        sa.Column("sample_index", sa.Integer(), nullable=False),
        sa.Column("input_text", sa.Text(), nullable=False),
        sa.Column("target", sa.Text()),
        sa.Column("prediction", sa.Text()),
        sa.Column("extracted_prediction", sa.Text()),
        sa.Column("score", sa.Numeric(9, 6)),
        sa.Column("metric_values", JSONB(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
        sa.Column("latency_seconds", sa.Numeric(10, 3)),
        sa.UniqueConstraint("run_id", "subset", "sample_index", name="ux_evaluation_sample_results_sample"),
    )
    op.create_index(
        "ix_evaluation_sample_results_run_status", "evaluation_sample_results", ["run_id", "status"]
    )


def downgrade() -> None:
    op.drop_table("evaluation_sample_results")
    op.drop_table("evaluation_attempt_logs")
    op.drop_index("ix_evaluation_attempts_status", table_name="evaluation_attempts")
    op.drop_index("ux_evaluation_attempts_active_run", table_name="evaluation_attempts")
    op.drop_table("evaluation_attempts")
    op.drop_index("ix_evaluation_runs_dataset_status", table_name="evaluation_runs")
    op.drop_index("ix_evaluation_runs_task", table_name="evaluation_runs")
    op.drop_table("evaluation_runs")
    op.drop_index("ix_evaluation_tasks_model_id", table_name="evaluation_tasks")
    op.drop_index("ix_evaluation_tasks_status_created", table_name="evaluation_tasks")
    op.drop_table("evaluation_tasks")
