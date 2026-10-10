from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003_benchmark_management"
down_revision = "0002_evaluations"
branch_labels = None
depends_on = None

INITIAL_ENABLED = ("aime26", "hmmt26", "ifbench", "ifeval", "gpqa_diamond")


def upgrade() -> None:
    op.create_table(
        "judge_profiles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("model_id", sa.Text(), nullable=False),
        sa.Column("base_url", sa.Text(), nullable=False),
        sa.Column("eval_type", sa.Text(), nullable=False),
        sa.Column("secret_name", sa.Text(), nullable=False),
        sa.Column("api_key_configured", sa.Boolean(), nullable=False),
        sa.Column("generation_config", JSONB(), nullable=False),
        sa.Column("model_args", JSONB(), nullable=False),
        sa.Column("last_test_at", sa.DateTime(timezone=True)),
        sa.Column("last_test_ok", sa.Boolean()),
        sa.Column("last_test_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "sandbox_profiles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("engine", sa.Text(), nullable=False),
        sa.Column("base_url", sa.Text(), nullable=False),
        sa.Column("check_url", sa.Text()),
        sa.Column("secret_name", sa.Text(), nullable=False),
        sa.Column("api_key_configured", sa.Boolean(), nullable=False),
        sa.Column("request_timeout", sa.Integer(), nullable=False),
        sa.Column("default_config", JSONB(), nullable=False),
        sa.Column("pool_size", sa.Integer()),
        sa.Column("last_check_at", sa.DateTime(timezone=True)),
        sa.Column("last_check_ok", sa.Boolean()),
        sa.Column("last_check_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "benchmark_settings",
        sa.Column("benchmark_name", sa.Text(), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("judge_profile_id", sa.Uuid(), sa.ForeignKey("judge_profiles.id")),
        sa.Column("judge_policy", JSONB()),
        sa.Column("sandbox_profile_id", sa.Uuid(), sa.ForeignKey("sandbox_profiles.id")),
        sa.Column("extra_params", JSONB(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column("evaluation_runs", sa.Column("judge_profile_id", sa.Uuid(), sa.ForeignKey("judge_profiles.id")))
    op.add_column("evaluation_runs", sa.Column("judge_policy", JSONB()))
    op.add_column(
        "evaluation_runs", sa.Column("sandbox_profile_id", sa.Uuid(), sa.ForeignKey("sandbox_profiles.id"))
    )
    op.add_column(
        "evaluation_runs", sa.Column("extra_params", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb"))
    )

    settings = sa.table(
        "benchmark_settings",
        sa.column("benchmark_name", sa.Text()),
        sa.column("enabled", sa.Boolean()),
        sa.column("extra_params", JSONB()),
        sa.column("notes", sa.Text()),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(UTC)
    op.bulk_insert(
        settings,
        [
            {"benchmark_name": name, "enabled": True, "extra_params": {}, "notes": "", "updated_at": now}
            for name in INITIAL_ENABLED
        ],
    )


def downgrade() -> None:
    op.drop_column("evaluation_runs", "extra_params")
    op.drop_column("evaluation_runs", "sandbox_profile_id")
    op.drop_column("evaluation_runs", "judge_policy")
    op.drop_column("evaluation_runs", "judge_profile_id")
    op.drop_table("benchmark_settings")
    op.drop_table("sandbox_profiles")
    op.drop_table("judge_profiles")
