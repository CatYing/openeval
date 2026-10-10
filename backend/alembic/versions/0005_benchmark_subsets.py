import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_benchmark_subsets"
down_revision = "0004_leaderboards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("benchmark_settings", sa.Column("subset_list", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("benchmark_settings", "subset_list")
