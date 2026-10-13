import sqlalchemy as sa
from alembic import op

revision = "0006_score_tasks"
down_revision = "0005_benchmark_subsets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "score_tasks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("model_id", sa.Text(), nullable=False),
        sa.Column("average_score", sa.Numeric(7, 2)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_score_tasks_model_id", "score_tasks", ["model_id"])
    op.create_table(
        "score_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("score_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), sa.ForeignKey("datasets.id"), nullable=False),
        sa.Column("score", sa.Numeric(7, 2), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_score_entries_dataset", "score_entries", ["dataset_id"])


def downgrade() -> None:
    op.drop_index("ix_score_entries_dataset", table_name="score_entries")
    op.drop_table("score_entries")
    op.drop_index("ix_score_tasks_model_id", table_name="score_tasks")
    op.drop_table("score_tasks")
