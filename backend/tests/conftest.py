import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from urllib.parse import urlsplit, urlunsplit

import pytest
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from alembic import command
from app.evaluation_service import attempt_storage_prefix
from app.import_service import hash_token, job_name_for_import
from app.local_setup import ensure_bucket, ensure_database
from app.main import create_app
from app.models import (
    BenchmarkSetting,
    Dataset,
    DatasetImport,
    EvaluationAttempt,
    EvaluationRun,
    EvaluationTask,
    ScoreEntry,
    ScoreTask,
)
from app.secrets_store import (
    JUDGE_SECRET_LABEL,
    SANDBOX_SECRET_LABEL,
    TASK_SECRET_LABEL,
    secret_name_for_task,
)
from app.settings import BACKEND_DIR, Settings

TRUNCATE_ALL = (
    "TRUNCATE leaderboard_datasets, leaderboards, score_entries, score_tasks, evaluation_sample_results, "
    "evaluation_attempt_logs, evaluation_attempts, evaluation_runs, evaluation_tasks, dataset_import_logs, "
    "dataset_imports, datasets, benchmark_settings, judge_profiles, sandbox_profiles"
)
ENABLED_BENCHMARKS = ("aime26", "hmmt26", "ifbench", "ifeval", "gpqa_diamond")


def _test_settings() -> Settings:
    # 测试库与测试 bucket 由 .env 中的名称加后缀得到；测试服务器使用 .env 端口加 1，避开开发后端
    base = Settings()
    test_url = f"{base.database_url}_test"
    ensure_database(test_url)
    test_port = base.app_port + 1
    callback = urlsplit(base.runner_callback_base_url)
    callback_url = urlunsplit(callback._replace(netloc=f"{callback.hostname}:{test_port}"))
    return base.model_copy(
        update={
            "database_url": test_url,
            "s3_bucket": f"{base.s3_bucket}-test",
            "app_port": test_port,
            "runner_callback_base_url": callback_url,
        }
    )


@pytest.fixture(scope="session")
def settings() -> Settings:
    settings = _test_settings()
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(config, "head")
    return settings


@pytest.fixture(scope="session")
def application(settings: Settings) -> Iterator[FastAPI]:
    app = create_app(settings, start_watcher=False)
    ensure_bucket(app.state.storage)
    yield app
    app.state.engine.dispose()


def seed_enabled_benchmarks(engine, names: tuple[str, ...] = ENABLED_BENCHMARKS) -> None:
    # 与迁移相同：五个已用 benchmark 默认开放
    with engine.begin() as connection:
        for name in names:
            connection.execute(
                text(
                    "INSERT INTO benchmark_settings (benchmark_name, enabled, extra_params, notes, updated_at) "
                    "VALUES (:name, true, '{}'::jsonb, '', now())"
                ),
                {"name": name},
            )


@pytest.fixture
def client(application: FastAPI) -> Iterator[TestClient]:
    with application.state.engine.begin() as connection:
        connection.execute(text(TRUNCATE_ALL))
    seed_enabled_benchmarks(application.state.engine)
    with TestClient(application) as test_client:
        yield test_client


@pytest.fixture
def session(application: FastAPI) -> Iterator[Session]:
    with application.state.session_factory() as db_session:
        yield db_session


def make_dataset(session: Session, benchmark_name: str = "aime26", **overrides) -> Dataset:
    values = {
        "id": uuid.uuid4(),
        "benchmark_name": benchmark_name,
        "pretty_name": benchmark_name.upper(),
        "description": f"{benchmark_name} 的简介",
        "tags": ["Math", "Reasoning"],
        "source_dataset_id": f"evalscope/{benchmark_name}",
        "dataset_hub": "modelscope",
        "eval_split": "test",
        "train_split": None,
        "subset_list": ["default"],
        "metric_list": [{"accuracy": {"numeric": True}}],
        "primary_metric": None,
        "few_shot_num": 0,
        "prompt_template": None,
        "category": "llm",
        "status": "importing",
    }
    values.update(overrides)
    dataset = Dataset(**values)
    session.add(dataset)
    session.commit()
    return dataset


def make_import(session: Session, dataset: Dataset, token: str = "token-1", **overrides) -> DatasetImport:
    import_id = uuid.uuid4()
    values = {
        "id": import_id,
        "dataset_id": dataset.id,
        "status": "queued",
        "job_name": job_name_for_import(import_id),
        "callback_token_hash": hash_token(token),
        "last_sequence": 0,
        "created_at": datetime.now(UTC),
    }
    values.update(overrides)
    dataset_import = DatasetImport(**values)
    session.add(dataset_import)
    dataset.latest_import_id = import_id
    session.commit()
    return dataset_import


def make_ready_dataset(session: Session, benchmark_name: str = "aime26", sample_count: int = 30) -> Dataset:
    return make_dataset(
        session,
        benchmark_name,
        status="ready",
        storage_prefix=f"datasets/{uuid.uuid4()}/imports/{uuid.uuid4()}/",
        sample_count=sample_count,
    )


def make_task(session: Session, model_id: str = "test-model", **overrides) -> EvaluationTask:
    task_id = uuid.uuid4()
    values = {
        "id": task_id,
        "name": f"任务 {task_id.hex[:6]}",
        "model_id": model_id,
        "base_url": "https://example.com/v1",
        "secret_name": secret_name_for_task(task_id),
        "api_key_configured": True,
        "extra_header_names": [],
        "generation_config": {"temperature": 0.0},
        "eval_batch_size": 8,
        "status": "queued",
        "run_count": 0,
        "succeeded_run_count": 0,
        "sample_total": 0,
        "sample_processed": 0,
        "sample_errored": 0,
    }
    values.update(overrides)
    task = EvaluationTask(**values)
    session.add(task)
    session.commit()
    return task


def make_run(session: Session, task: EvaluationTask, dataset: Dataset, **overrides) -> EvaluationRun:
    values = {
        "id": uuid.uuid4(),
        "task_id": task.id,
        "dataset_id": dataset.id,
        "benchmark_name": dataset.benchmark_name,
        "dataset_storage_prefix": dataset.storage_prefix or "datasets/x/imports/y/",
        "overrides": {},
        "status": "queued",
        "attempt_count": 0,
        "sample_total": dataset.sample_count or 0,
        "sample_processed": 0,
        "sample_errored": 0,
    }
    values.update(overrides)
    run = EvaluationRun(**values)
    session.add(run)
    task.run_count += 1
    session.commit()
    return run


def make_attempt(session: Session, run: EvaluationRun, token: str = "token-1", **overrides) -> EvaluationAttempt:
    attempt_id = uuid.uuid4()
    values = {
        "id": attempt_id,
        "run_id": run.id,
        "attempt_number": run.attempt_count + 1,
        "status": "queued",
        "job_name": None,
        "callback_token_hash": hash_token(token),
        "last_sequence": 0,
        "storage_prefix": attempt_storage_prefix(run.task_id, run.id, attempt_id),
        "artifacts_uploaded": False,
        "created_at": datetime.now(UTC),
    }
    values.update(overrides)
    attempt = EvaluationAttempt(**values)
    session.add(attempt)
    run.attempt_count += 1
    run.current_attempt_id = attempt_id
    session.commit()
    return attempt


def make_score_task(session: Session, model_id: str = "test-model", **overrides) -> ScoreTask:
    values = {
        "id": uuid.uuid4(),
        "name": f"成绩任务 {uuid.uuid4().hex[:6]}",
        "model_id": model_id,
        "average_score": None,
        "created_at": datetime.now(UTC),
    }
    values.update(overrides)
    task = ScoreTask(**values)
    session.add(task)
    session.commit()
    return task


def make_score_entry(
    session: Session,
    task: ScoreTask,
    dataset: Dataset,
    score: float = 80.0,
    source_url: str = "https://example.com/report",
    **overrides,
) -> ScoreEntry:
    now = datetime.now(UTC)
    values = {
        "id": uuid.uuid4(),
        "task_id": task.id,
        "dataset_id": dataset.id,
        "score": score,
        "source_url": source_url,
        "created_at": now,
        "updated_at": now,
    }
    values.update(overrides)
    entry = ScoreEntry(**values)
    session.add(entry)
    session.commit()
    return entry


def delete_task_secrets(application: FastAPI) -> None:
    # 删除测试创建的评估任务、裁判模型、沙箱服务 Secret
    manager = application.state.secrets
    for label in (TASK_SECRET_LABEL, JUDGE_SECRET_LABEL, SANDBOX_SECRET_LABEL):
        manager.delete_by_label(label)


def set_benchmark_setting(session: Session, benchmark_name: str, **values) -> BenchmarkSetting:
    setting = session.get(BenchmarkSetting, benchmark_name)
    if setting is None:
        setting = BenchmarkSetting(benchmark_name=benchmark_name, enabled=False, extra_params={}, notes="")
        session.add(setting)
    for key, value in values.items():
        setattr(setting, key, value)
    session.commit()
    return setting
