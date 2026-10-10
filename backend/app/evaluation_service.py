import json
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app import catalog_service
from app.catalog import BenchmarkCatalog
from app.errors import ApiError
from app.evaluation_schemas import (
    AttemptCompletionEvent,
    AttemptEvent,
    AttemptLogEvent,
    AttemptProgressEvent,
    DatasetSelection,
    EvaluationTaskCreateRequest,
    RetryRequest,
    SampleResultIn,
    headers_to_dict,
)
from app.import_service import hash_token
from app.kubernetes_jobs import JobManager, job_name_for_attempt
from app.management_schemas import JudgePolicy
from app.management_service import validate_judge_policy
from app.models import (
    ATTEMPT_ACTIVE_STATUSES,
    RUN_ACTIVE_STATUSES,
    BenchmarkSetting,
    Dataset,
    EvaluationAttempt,
    EvaluationAttemptLog,
    EvaluationRun,
    EvaluationSampleResult,
    EvaluationTask,
    JudgeProfile,
    SandboxProfile,
    utcnow,
)
from app.secrets_store import (
    TASK_API_KEY_ENV,
    TASK_EXTRA_HEADERS_ENV,
    TASK_SECRET_LABEL,
    SecretManager,
    secret_name_for_task,
)
from app.settings import Settings

JOB_MISSING_GRACE = timedelta(seconds=60)


def attempt_storage_prefix(task_id: uuid.UUID, run_id: uuid.UUID, attempt_id: uuid.UUID) -> str:
    return f"evaluations/{task_id}/{run_id}/{attempt_id}/"


def _new_attempt(run: EvaluationRun, resume_from: EvaluationAttempt | None) -> tuple[EvaluationAttempt, str]:
    token = secrets.token_urlsafe(32)
    attempt_id = uuid.uuid4()
    attempt = EvaluationAttempt(
        id=attempt_id,
        run_id=run.id,
        attempt_number=run.attempt_count + 1,
        status="queued",
        callback_token_hash=hash_token(token),
        last_sequence=0,
        resume_from_attempt_id=resume_from.id if resume_from else None,
        storage_prefix=attempt_storage_prefix(run.task_id, run.id, attempt_id),
        artifacts_uploaded=False,
    )
    run.attempts.append(attempt)
    run.attempt_count += 1
    run.current_attempt_id = attempt_id
    run.status = "queued"
    run.started_at = None
    run.completed_at = None
    # 样本进度与失败数属于上一次 attempt，新 attempt 开始前清零；得分保留到新结果出来
    run.sample_processed = 0
    run.sample_errored = 0
    return attempt, token


def _active_run_conflict(session: Session, model_id: str, dataset_ids: list[uuid.UUID]) -> EvaluationRun | None:
    return session.scalar(
        select(EvaluationRun)
        .join(EvaluationTask)
        .where(
            EvaluationTask.model_id == model_id,
            EvaluationRun.dataset_id.in_(dataset_ids),
            EvaluationRun.status.in_(RUN_ACTIVE_STATUSES),
        )
        .order_by(EvaluationRun.created_at)
    )


def _task_secret_data(api_key: str | None, extra_headers: dict[str, str]) -> dict[str, str]:
    return {
        TASK_API_KEY_ENV: api_key or "EMPTY",
        TASK_EXTRA_HEADERS_ENV: json.dumps(extra_headers, ensure_ascii=False),
    }


def resolve_run_requirements(
    session: Session,
    catalog: BenchmarkCatalog,
    dataset: Dataset,
    selection: DatasetSelection,
    setting: BenchmarkSetting | None,
) -> dict:
    # 按 benchmark 的要求解析裁判模型、裁判策略、沙箱服务与 extra_params；请求覆盖优先于评估集默认设置
    entry = catalog.get(dataset.benchmark_name)
    if selection.judge_policy is not None:
        policy = selection.judge_policy
    elif setting is not None and setting.judge_policy is not None:
        policy = JudgePolicy(**setting.judge_policy)
    else:
        policy = JudgePolicy()
    validate_judge_policy(entry, policy)
    judge_profile_id = selection.judge_profile_id
    if judge_profile_id is None and setting is not None:
        judge_profile_id = setting.judge_profile_id
    uses_judge = (
        entry.judge_required
        or (entry.judge_by_default and policy.strategy != "rule")
        or policy.strategy in ("llm", "llm_recall")
    )
    if uses_judge and judge_profile_id is None:
        raise ApiError(
            422,
            "judge_profile_required",
            f"评估集 {dataset.pretty_name} 需要裁判模型，请在评估集管理中设置默认裁判模型或在发起评估时选择",
            {"dataset_id": str(dataset.id)},
        )
    if judge_profile_id is not None and session.get(JudgeProfile, judge_profile_id) is None:
        raise ApiError(404, "judge_profile_not_found", "裁判模型配置不存在")
    sandbox_profile_id = None
    if entry.sandbox_mode != "none":
        sandbox_profile_id = selection.sandbox_profile_id
        if sandbox_profile_id is None and setting is not None:
            sandbox_profile_id = setting.sandbox_profile_id
        if entry.sandbox_mode == "required" and sandbox_profile_id is None:
            raise ApiError(
                422,
                "sandbox_profile_required",
                f"评估集 {dataset.pretty_name} 需要沙箱服务，请在评估集管理中设置默认沙箱服务",
                {"dataset_id": str(dataset.id)},
            )
        if sandbox_profile_id is not None and session.get(SandboxProfile, sandbox_profile_id) is None:
            raise ApiError(404, "sandbox_profile_not_found", "沙箱服务配置不存在")
    return {
        "judge_profile_id": judge_profile_id if uses_judge else None,
        "judge_policy": policy.model_dump() if uses_judge else None,
        "sandbox_profile_id": sandbox_profile_id,
        "extra_params": dict(setting.extra_params) if setting is not None else {},
    }


def create_task(
    session: Session,
    secrets_manager: SecretManager,
    catalog: BenchmarkCatalog,
    payload: EvaluationTaskCreateRequest,
) -> EvaluationTask:
    dataset_ids = [item.dataset_id for item in payload.datasets]
    datasets = {
        dataset.id: dataset for dataset in session.scalars(select(Dataset).where(Dataset.id.in_(dataset_ids))).all()
    }
    missing = [str(dataset_id) for dataset_id in dataset_ids if dataset_id not in datasets]
    if missing:
        raise ApiError(404, "dataset_not_found", "评估集不存在", {"dataset_ids": missing})
    not_ready = [dataset.pretty_name for dataset in datasets.values() if dataset.status != "ready"]
    if not_ready:
        raise ApiError(422, "dataset_not_ready", "评估集尚未成功引入", {"datasets": not_ready})
    conflict = _active_run_conflict(session, payload.model_id, dataset_ids)
    if conflict is not None:
        raise ApiError(
            409,
            "evaluation_already_active",
            f"模型 {payload.model_id} 在评估集 {datasets[conflict.dataset_id].pretty_name} 上已有进行中的评估",
            {"task_id": str(conflict.task_id), "run_id": str(conflict.id)},
        )

    settings_map = catalog_service.load_settings(session)
    # 评估集管理里未允许发起评估的评估集不能加入任务
    not_enabled = [
        dataset.pretty_name
        for dataset in datasets.values()
        if not (settings_map.get(dataset.benchmark_name) and settings_map[dataset.benchmark_name].enabled)
    ]
    if not_enabled:
        raise ApiError(422, "benchmark_not_enabled", "评估集尚未在评估集管理中允许发起评估", {"datasets": not_enabled})
    requirements = {
        selection.dataset_id: resolve_run_requirements(
            session,
            catalog,
            datasets[selection.dataset_id],
            selection,
            settings_map.get(datasets[selection.dataset_id].benchmark_name),
        )
        for selection in payload.datasets
    }
    sandbox_runs = [item for item in requirements.values() if item["sandbox_profile_id"] is not None]
    if len(sandbox_runs) > 1:
        raise ApiError(422, "multiple_sandbox_runs", "一个评估任务里最多只能包含一个需要沙箱的评估集")

    task_id = uuid.uuid4()
    secret_name = secret_name_for_task(task_id)
    extra_headers = headers_to_dict(payload.extra_headers)
    secrets_manager.write(secret_name, _task_secret_data(payload.api_key, extra_headers), TASK_SECRET_LABEL)

    task = EvaluationTask(
        id=task_id,
        name=payload.name,
        model_id=payload.model_id,
        base_url=payload.base_url,
        secret_name=secret_name,
        api_key_configured=payload.api_key is not None,
        extra_header_names=list(extra_headers.keys()),
        generation_config=payload.generation_config.to_dict(),
        eval_batch_size=payload.eval_batch_size,
        status="queued",
        run_count=len(payload.datasets),
        succeeded_run_count=0,
        sample_total=0,
        sample_processed=0,
        sample_errored=0,
    )
    session.add(task)
    for selection in payload.datasets:
        dataset = datasets[selection.dataset_id]
        assert dataset.storage_prefix is not None
        run = EvaluationRun(
            id=uuid.uuid4(),
            task_id=task_id,
            dataset_id=dataset.id,
            benchmark_name=dataset.benchmark_name,
            dataset_storage_prefix=dataset.storage_prefix,
            overrides=selection.overrides.to_dict() if selection.overrides else {},
            **requirements[selection.dataset_id],
            status="queued",
            attempt_count=0,
            sample_total=dataset.sample_count or 0,
            sample_processed=0,
            sample_errored=0,
        )
        session.add(run)
        attempt, _ = _new_attempt(run, None)
        session.add(attempt)
    session.flush()
    refresh_task(task)
    session.commit()
    return task


def get_task(session: Session, task_id: uuid.UUID, lock: bool = False) -> EvaluationTask:
    task = session.get(
        EvaluationTask,
        task_id,
        with_for_update=lock,
        options=[selectinload(EvaluationTask.runs).selectinload(EvaluationRun.attempts)],
    )
    if task is None:
        raise ApiError(404, "evaluation_task_not_found", "评估任务不存在")
    return task


def get_run(session: Session, run_id: uuid.UUID, lock: bool = False) -> EvaluationRun:
    run = session.get(EvaluationRun, run_id, with_for_update=lock)
    if run is None:
        raise ApiError(404, "evaluation_run_not_found", "评估子任务不存在")
    return run


def current_attempt(run: EvaluationRun) -> EvaluationAttempt | None:
    if run.current_attempt_id is None:
        return None
    for attempt in run.attempts:
        if attempt.id == run.current_attempt_id:
            return attempt
    return None


def _cancel_attempt(jobs: JobManager, attempt: EvaluationAttempt) -> None:
    if attempt.job_name:
        jobs.delete_job(attempt.job_name)
    attempt.status = "cancelled"
    attempt.completed_at = utcnow()
    attempt.error_code = "cancelled"
    attempt.error_message = "用户取消了评估"


def _cancel_run(jobs: JobManager, run: EvaluationRun) -> bool:
    if run.status not in RUN_ACTIVE_STATUSES:
        return False
    for attempt in run.attempts:
        if attempt.status in ATTEMPT_ACTIVE_STATUSES:
            _cancel_attempt(jobs, attempt)
    run.status = "cancelled"
    run.completed_at = utcnow()
    return True


def cancel_task(session: Session, jobs: JobManager, task_id: uuid.UUID) -> EvaluationTask:
    task = get_task(session, task_id, lock=True)
    if task.status not in ("queued", "running"):
        raise ApiError(409, "evaluation_not_cancellable", f"状态为 {task.status} 的评估任务不能取消")
    for run in task.runs:
        _cancel_run(jobs, run)
    refresh_task(task)
    session.commit()
    return task


def cancel_run(session: Session, jobs: JobManager, run_id: uuid.UUID) -> EvaluationRun:
    run = get_run(session, run_id, lock=True)
    if not _cancel_run(jobs, run):
        raise ApiError(409, "evaluation_run_not_cancellable", f"状态为 {run.status} 的子任务不能取消")
    refresh_task(run.task)
    session.commit()
    return run


def _latest_uploaded_attempt(run: EvaluationRun) -> EvaluationAttempt | None:
    uploaded = [attempt for attempt in run.attempts if attempt.artifacts_uploaded]
    if not uploaded:
        return None
    return max(uploaded, key=lambda attempt: attempt.attempt_number)


def _replace_credentials(secrets_manager: SecretManager, task: EvaluationTask, payload: RetryRequest) -> None:
    if not payload.replaces_credentials:
        return
    current = secrets_manager.read(task.secret_name)
    if payload.api_key is not None:
        api_key: str | None = payload.api_key
    else:
        stored = current.get(TASK_API_KEY_ENV)
        api_key = None if stored in (None, "EMPTY") else stored
    if payload.extra_headers is not None:
        extra_headers = headers_to_dict(payload.extra_headers)
    else:
        extra_headers = json.loads(current.get(TASK_EXTRA_HEADERS_ENV) or "{}")
    secrets_manager.write(task.secret_name, _task_secret_data(api_key, extra_headers), TASK_SECRET_LABEL)
    task.api_key_configured = api_key is not None
    task.extra_header_names = list(extra_headers.keys())


def run_incomplete(run: EvaluationRun) -> bool:
    # 成功但有样本请求失败的子任务可以断点续评：只重跑缺少结果的样本
    return run.status == "succeeded" and run.sample_errored > 0


def _retry_run(run: EvaluationRun, session: Session, eval_batch_size: int | None = None) -> EvaluationAttempt:
    if eval_batch_size is not None:
        run.overrides = {**run.overrides, "eval_batch_size": eval_batch_size}
    attempt, _ = _new_attempt(run, _latest_uploaded_attempt(run))
    session.add(attempt)
    return attempt


def retry_task(
    session: Session, secrets_manager: SecretManager, task_id: uuid.UUID, payload: RetryRequest
) -> EvaluationTask:
    task = get_task(session, task_id, lock=True)
    targets = [run for run in task.runs if run.status in ("failed", "cancelled")]
    if not targets:
        raise ApiError(409, "evaluation_not_retryable", "没有失败或已取消的子任务可以重试")
    _replace_credentials(secrets_manager, task, payload)
    for run in targets:
        _retry_run(run, session, payload.eval_batch_size)
    task.completed_at = None
    refresh_task(task)
    session.commit()
    return task


def retry_run(
    session: Session, secrets_manager: SecretManager, run_id: uuid.UUID, payload: RetryRequest
) -> EvaluationRun:
    run = get_run(session, run_id, lock=True)
    if run.status not in ("failed", "cancelled") and not run_incomplete(run):
        raise ApiError(409, "evaluation_run_not_retryable", f"状态为 {run.status} 且没有失败样本的子任务不能重试或续评")
    task = run.task
    _replace_credentials(secrets_manager, task, payload)
    _retry_run(run, session, payload.eval_batch_size)
    task.completed_at = None
    refresh_task(task)
    session.commit()
    return run


def refresh_task(task: EvaluationTask) -> None:
    # 由子任务推导父任务状态、平均分与汇总计数
    runs = task.runs
    statuses = [run.status for run in runs]
    task.run_count = len(runs)
    task.succeeded_run_count = sum(1 for status in statuses if status == "succeeded")
    task.sample_total = sum(run.sample_total for run in runs)
    task.sample_processed = sum(run.sample_processed for run in runs)
    task.sample_errored = sum(run.sample_errored for run in runs)
    if any(status == "running" for status in statuses):
        task.status = "running"
    elif any(status == "queued" for status in statuses):
        task.status = "running" if any(status not in ("queued",) for status in statuses) else "queued"
    elif all(status == "succeeded" for status in statuses):
        task.status = "succeeded"
    elif all(status == "cancelled" for status in statuses):
        task.status = "cancelled"
    elif task.succeeded_run_count > 0:
        task.status = "partial"
    else:
        task.status = "failed"
    if task.status == "succeeded":
        scores = [float(run.score) for run in runs if run.score is not None]
        task.average_score = round(sum(scores) / len(scores), 2) if scores else None
    else:
        task.average_score = None
    if task.status in ("succeeded", "partial", "failed", "cancelled"):
        if task.completed_at is None:
            task.completed_at = utcnow()
    else:
        task.completed_at = None


def run_secret_names(run: EvaluationRun) -> list[str]:
    # Job 需要挂载的 Secret：评估任务凭据、裁判模型凭据、沙箱服务凭据
    names = [run.task.secret_name]
    if run.judge_profile is not None:
        names.append(run.judge_profile.secret_name)
    if run.sandbox_profile is not None:
        names.append(run.sandbox_profile.secret_name)
    return names


def dispatch_queued_attempts(session: Session, jobs: JobManager, settings: Settings) -> list[uuid.UUID]:
    # 按并发上限为排队中的 attempt 创建 Job
    active_count = session.scalar(
        select(func.count())
        .select_from(EvaluationAttempt)
        .where(EvaluationAttempt.job_name.is_not(None), EvaluationAttempt.status.in_(ATTEMPT_ACTIVE_STATUSES))
    )
    capacity = settings.evaluation_max_active_runs - int(active_count or 0)
    if capacity <= 0:
        return []
    # 远程沙箱服务的沙箱池是全局的，同一个沙箱服务同时只让一个子任务使用，其余排队
    busy_sandboxes = set(
        session.scalars(
            select(EvaluationRun.sandbox_profile_id)
            .join(EvaluationAttempt, EvaluationAttempt.run_id == EvaluationRun.id)
            .where(
                EvaluationRun.sandbox_profile_id.is_not(None),
                EvaluationAttempt.job_name.is_not(None),
                EvaluationAttempt.status.in_(ATTEMPT_ACTIVE_STATUSES),
            )
        ).all()
    )
    queued = session.scalars(
        select(EvaluationAttempt)
        .where(EvaluationAttempt.job_name.is_(None), EvaluationAttempt.status == "queued")
        .order_by(EvaluationAttempt.created_at)
        .with_for_update(skip_locked=True)
    ).all()
    dispatched: list[uuid.UUID] = []
    for attempt in queued:
        if len(dispatched) >= capacity:
            break
        sandbox_id = attempt.run.sandbox_profile_id
        if sandbox_id is not None:
            if sandbox_id in busy_sandboxes:
                continue
            busy_sandboxes.add(sandbox_id)
        token = secrets.token_urlsafe(32)
        attempt.callback_token_hash = hash_token(token)
        attempt.job_name = job_name_for_attempt(attempt.id)
        attempt.dispatched_at = utcnow()
        session.commit()
        jobs.create_evaluation_job(attempt.id, attempt.job_name, token, run_secret_names(attempt.run))
        dispatched.append(attempt.id)
    return dispatched


def authenticate_attempt(session: Session, attempt_id: uuid.UUID, token: str, lock: bool) -> EvaluationAttempt:
    attempt = session.get(EvaluationAttempt, attempt_id, with_for_update=lock)
    if attempt is None or not secrets.compare_digest(attempt.callback_token_hash, hash_token(token)):
        raise ApiError(401, "invalid_callback_token", "回调令牌无效")
    return attempt


def _finish_attempt(attempt: EvaluationAttempt, status: str, code: str | None, message: str | None) -> None:
    attempt.status = status
    attempt.completed_at = utcnow()
    attempt.error_code = code
    attempt.error_message = message


def apply_attempt_events(
    session: Session, attempt_id: uuid.UUID, token: str, events: list[AttemptEvent]
) -> EvaluationAttempt:
    attempt = authenticate_attempt(session, attempt_id, token, lock=True)
    if attempt.status not in ATTEMPT_ACTIVE_STATUSES:
        raise ApiError(409, "attempt_finished", f"attempt 已处于终态 {attempt.status}")
    run = session.get(EvaluationRun, attempt.run_id, with_for_update=True)
    task = get_task(session, run.task_id, lock=True)

    for event in events:
        if event.sequence <= attempt.last_sequence:
            continue
        if attempt.status not in ATTEMPT_ACTIVE_STATUSES:
            raise ApiError(409, "attempt_finished", "completion 之后不再接受事件", {"sequence": event.sequence})
        if isinstance(event, AttemptProgressEvent):
            _apply_progress(attempt, run, event)
        elif isinstance(event, AttemptLogEvent):
            session.add(
                EvaluationAttemptLog(
                    attempt_id=attempt.id,
                    sequence=event.sequence,
                    occurred_at=event.occurred_at,
                    level=event.level,
                    source=event.source,
                    stage=event.stage,
                    message=event.message,
                )
            )
        elif isinstance(event, AttemptCompletionEvent):
            _apply_completion(attempt, run, event)
        attempt.last_sequence = event.sequence

    refresh_task(task)
    session.commit()
    return attempt


def _apply_progress(attempt: EvaluationAttempt, run: EvaluationRun, event: AttemptProgressEvent) -> None:
    if attempt.status == "queued":
        attempt.status = "running"
        attempt.started_at = event.occurred_at
        run.status = "running"
        run.started_at = event.occurred_at
    attempt.stage = event.stage
    attempt.progress_processed = event.processed
    attempt.progress_total = event.total
    if event.artifacts_uploaded:
        attempt.artifacts_uploaded = True
    if event.stage == "evaluating":
        run.sample_processed = event.processed
        if event.total:
            run.sample_total = event.total


def _apply_completion(attempt: EvaluationAttempt, run: EvaluationRun, event: AttemptCompletionEvent) -> None:
    attempt.artifacts_uploaded = event.artifacts_uploaded
    if event.status == "failed":
        assert event.error is not None
        _finish_attempt(attempt, "failed", event.error.code, event.error.message)
        run.status = "failed"
        run.completed_at = event.occurred_at
        return
    assert event.summary is not None
    summary = event.summary
    _finish_attempt(attempt, "succeeded", None, None)
    attempt.stage = "publishing"
    attempt.artifacts_uploaded = True
    run.status = "succeeded"
    run.completed_at = event.occurred_at
    run.score = round(summary.score, 2) if summary.score is not None else None
    run.primary_metric = summary.primary_metric
    run.metrics = summary.metrics
    run.report = summary.report
    run.execution_summary = summary.execution_summary.model_dump()
    run.perf_summary = summary.perf_summary
    run.artifacts = [item.model_dump() for item in summary.artifacts]
    run.evalscope_version = summary.evalscope_version
    run.sample_total = summary.sample_total
    run.sample_processed = summary.execution_summary.succeeded
    run.sample_errored = summary.execution_summary.errored


def replace_sample_results(session: Session, attempt_id: uuid.UUID, token: str, items: list[SampleResultIn]) -> int:
    attempt = authenticate_attempt(session, attempt_id, token, lock=False)
    if attempt.status not in ATTEMPT_ACTIVE_STATUSES:
        raise ApiError(409, "attempt_finished", f"attempt 已处于终态 {attempt.status}")
    rows = [
        {
            "run_id": attempt.run_id,
            "attempt_id": attempt.id,
            **item.model_dump(),
        }
        for item in items
    ]
    statement = insert(EvaluationSampleResult).values(rows)
    update_columns = {
        column.name: getattr(statement.excluded, column.name)
        for column in EvaluationSampleResult.__table__.columns
        if column.name not in ("id", "run_id", "subset", "sample_index")
    }
    statement = statement.on_conflict_do_update(constraint="ux_evaluation_sample_results_sample", set_=update_columns)
    session.execute(statement)
    session.commit()
    return len(rows)


def reconcile_active_attempts(session: Session, jobs: JobManager, now: datetime) -> list[uuid.UUID]:
    # 已创建 Job 的活动 attempt：Job 失败或消失时标记 failed
    failed_ids: list[uuid.UUID] = []
    active = session.scalars(
        select(EvaluationAttempt)
        .where(EvaluationAttempt.job_name.is_not(None), EvaluationAttempt.status.in_(ATTEMPT_ACTIVE_STATUSES))
        .with_for_update(skip_locked=True)
    ).all()
    for attempt in active:
        state = jobs.job_state(attempt.job_name)
        dispatched_at = attempt.dispatched_at or attempt.created_at
        if state == "failed":
            code, message = "job_failed", "Kubernetes Job 执行失败，未收到 runner 的完成回调"
        elif state == "missing" and now - dispatched_at > JOB_MISSING_GRACE:
            code, message = "job_missing", "Kubernetes Job 不存在，评估无法继续"
        elif state == "succeeded":
            code, message = "job_finished_without_completion", "Kubernetes Job 已结束但没有收到完成回调"
        else:
            continue
        _finish_attempt(attempt, "failed", code, message)
        run = attempt.run
        run.status = "failed"
        run.completed_at = utcnow()
        refresh_task(get_task(session, run.task_id, lock=True))
        failed_ids.append(attempt.id)
    session.commit()
    return failed_ids
