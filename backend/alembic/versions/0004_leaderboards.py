import sqlalchemy as sa
from alembic import op

revision = "0004_leaderboards"
down_revision = "0003_benchmark_management"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "leaderboards",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("normalized_name", sa.Text(), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "leaderboard_datasets",
        sa.Column("leaderboard_id", sa.Uuid(), sa.ForeignKey("leaderboards.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("dataset_id", sa.Uuid(), sa.ForeignKey("datasets.id"), primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
    )
    op.create_index("ix_leaderboard_datasets_dataset", "leaderboard_datasets", ["dataset_id"])


def downgrade() -> None:
    op.drop_index("ix_leaderboard_datasets_dataset", table_name="leaderboard_datasets")
    op.drop_table("leaderboard_datasets")
    op.drop_table("leaderboards")
