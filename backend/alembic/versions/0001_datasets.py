import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001_datasets"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "datasets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("benchmark_name", sa.Text(), nullable=False, unique=True),
        sa.Column("pretty_name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("tags", JSONB(), nullable=False),
        sa.Column("source_dataset_id", sa.Text(), nullable=False),
        sa.Column("dataset_hub", sa.Text(), nullable=False),
        sa.Column("eval_split", sa.Text()),
        sa.Column("train_split", sa.Text()),
        sa.Column("subset_list", JSONB(), nullable=False),
        sa.Column("metric_list", JSONB(), nullable=False),
        sa.Column("primary_metric", sa.Text()),
        sa.Column("few_shot_num", sa.Integer(), nullable=False),
        sa.Column("prompt_template", sa.Text()),
        sa.Column("category", sa.Text()),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("storage_prefix", sa.Text()),
        sa.Column("sample_count", sa.Integer()),
        sa.Column("split_counts", JSONB()),
        sa.Column("columns", JSONB()),
        sa.Column("sample_preview", JSONB()),
        sa.Column("total_size_bytes", sa.BigInteger()),
        sa.Column("content_sha256", sa.Text()),
        sa.Column("evalscope_version", sa.Text()),
        sa.Column("latest_import_id", sa.Uuid()),
        sa.Column("imported_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_datasets_status_updated_at", "datasets", ["status", "updated_at"])

    op.create_table(
        "dataset_imports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("dataset_id", sa.Uuid(), sa.ForeignKey("datasets.id"), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("stage", sa.Text()),
        sa.Column("progress_processed", sa.Integer()),
        sa.Column("progress_total", sa.Integer()),
        sa.Column("progress_unit", sa.Text()),
        sa.Column("job_name", sa.Text(), nullable=False),
        sa.Column("callback_token_hash", sa.Text(), nullable=False),
        sa.Column("last_sequence", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.Text()),
        sa.Column("error_message", sa.Text()),
        sa.Column("retry_of_import_id", sa.Uuid()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_dataset_imports_dataset_created", "dataset_imports", ["dataset_id", "created_at"])
    op.create_index("ix_dataset_imports_status", "dataset_imports", ["status"])
    op.create_index(
        "ux_dataset_imports_active_dataset",
        "dataset_imports",
        ["dataset_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )

    op.create_table(
        "dataset_import_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("import_id", sa.Uuid(), sa.ForeignKey("dataset_imports.id"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("level", sa.Text(), nullable=False),
        sa.Column("stage", sa.Text()),
        sa.Column("message", sa.Text(), nullable=False),
        sa.UniqueConstraint("import_id", "sequence", name="ux_dataset_import_logs_sequence"),
    )


def downgrade() -> None:
    op.drop_table("dataset_import_logs")
    op.drop_index("ux_dataset_imports_active_dataset", table_name="dataset_imports")
    op.drop_index("ix_dataset_imports_status", table_name="dataset_imports")
    op.drop_index("ix_dataset_imports_dataset_created", table_name="dataset_imports")
    op.drop_table("dataset_imports")
    op.drop_index("ix_datasets_status_updated_at", table_name="datasets")
    op.drop_table("datasets")
