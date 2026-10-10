import math
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app import evaluation_service
from app.api.deps import get_catalog, get_jobs, get_secrets, get_settings, get_storage
from app.catalog import BenchmarkCatalog
from app.connection_test import test_model_connection
from app.database import get_session
from app.errors import ApiError
from app.evaluation_schemas import (
    AttemptLogItem,
    AttemptLogsResponse,
    ConnectionTestRequest,
    ConnectionTestResponse,
    EvaluationRunItem,
    EvaluationTaskCreateRequest,
    EvaluationTaskDetail,
    EvaluationTaskPage,
    EvaluationTasksSummary,
    RetryRequest,
    RunDownloadRequest,
    RunDownloadResponse,
    SampleCounts,
    SampleResultPage,
)
from app.evaluation_serializers import USABLE_SAMPLE_STATUSES, run_item, sample_item, task_detail, task_item
from app.kubernetes_jobs import JobManager
from app.models import (
    ATTEMPT_ACTIVE_STATUSES,
    TASK_STATUSES,
    EvaluationAttempt,
    EvaluationAttemptLog,
    EvaluationRun,
    EvaluationSampleResult,
    EvaluationTask,
)
from app.object_storage import ObjectStorage
from app.pagination import decode_cursor, encode_cursor
from app.secrets_store import SecretManager
from app.settings import Settings

router = APIRouter(tags=["evaluations"])

TASK_LOAD_OPTIONS = [
    selectinload(EvaluationTask.runs).selectinload(EvaluationRun.attempts),
    selectinload(EvaluationTask.runs).selectinload(EvaluationRun.dataset),
    selectinload(EvaluationTask.runs).selectinload(EvaluationRun.judge_profile),
    selectinload(EvaluationTask.runs).selectinload(EvaluationRun.sandbox_profile),
]


@router.post("/evaluation-connections/test", response_model=ConnectionTestResponse)
def test_connection(
    payload: ConnectionTestRequest, settings: Settings = Depends(get_settings)
) -> ConnectionTestResponse:
    return test_model_connection(payload, settings.evaluation_connection_test_timeout_seconds)


@router.post("/evaluation-tasks", response_model=EvaluationTaskDetail, status_code=202)
def create_evaluation_task(
    payload: EvaluationTaskCreateRequest,
    session: Session = Depends(get_session),
    secrets_manager: SecretManager = Depends(get_secrets),
    settings: Settings = Depends(get_settings),
    catalog: BenchmarkCatalog = Depends(get_catalog),
) -> EvaluationTaskDetail:
    task = evaluation_service.create_task(session, secrets_manager, catalog, payload)
    return task_detail(evaluation_service.get_task(session, task.id), settings)


@router.get("/evaluation-tasks/summary", response_model=EvaluationTasksSummary)
def evaluation_tasks_summary(
    session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
) -> EvaluationTasksSummary:
    zone = ZoneInfo(settings.site_timezone)
    local_now = datetime.now(zone)
    day_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    day_end = day_start + timedelta(days=1)
    running = session.scalar(select(func.count()).select_from(EvaluationTask).where(EvaluationTask.status == "running"))
    queued = session.scalar(select(func.count()).select_from(EvaluationTask).where(EvaluationTask.status == "queued"))
    today = session.execute(
        select(
            func.count(case((EvaluationTask.status == "succeeded", 1))),
            func.count(case((EvaluationTask.status == "partial", 1))),
        ).where(EvaluationTask.completed_at >= day_start, EvaluationTask.completed_at < day_end)
    ).one()
    return EvaluationTasksSummary(
        running=int(running or 0),
        queued=int(queued or 0),
        succeeded_today=int(today[0] or 0),
        partial_today=int(today[1] or 0),
    )


@router.get("/evaluation-tasks", response_model=EvaluationTaskPage)
def list_evaluation_tasks(
    status: str | None = None,
    dataset_id: uuid.UUID | None = None,
    query: str | None = Query(default=None, max_length=200),
    sort: str = Query(default="-created_at", pattern="^-(created_at|updated_at)$"),
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> EvaluationTaskPage:
    statement = select(EvaluationTask).options(*TASK_LOAD_OPTIONS)
    if status:
        if status not in TASK_STATUSES:
            raise ApiError(422, "invalid_status", f"status 只能是 {', '.join(TASK_STATUSES)}")
        statement = statement.where(EvaluationTask.status == status)
    if dataset_id is not None:
        statement = statement.where(
            EvaluationTask.id.in_(select(EvaluationRun.task_id).where(EvaluationRun.dataset_id == dataset_id))
        )
    if query:
        pattern = f"%{query.strip()}%"
        statement = statement.where(
            or_(
                EvaluationTask.name.ilike(pattern),
                EvaluationTask.model_id.ilike(pattern),
                func.cast(EvaluationTask.id, EvaluationTask.__table__.c.name.type).ilike(pattern),
            )
        )
    order_column = EvaluationTask.updated_at if sort == "-updated_at" else EvaluationTask.created_at
    if cursor:
        marker, row_id = decode_cursor(cursor)
        statement = statement.where(or_(order_column < marker, (order_column == marker) & (EvaluationTask.id < row_id)))
    statement = statement.order_by(order_column.desc(), EvaluationTask.id.desc()).limit(limit + 1)
    rows = session.scalars(statement).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = None
    if has_more:
        last = rows[-1]
        next_cursor = encode_cursor(last.updated_at if sort == "-updated_at" else last.created_at, last.id)
    return EvaluationTaskPage(items=[task_item(row) for row in rows], next_cursor=next_cursor, has_more=has_more)


def _load_task(session: Session, task_id: uuid.UUID) -> EvaluationTask:
    task = session.scalar(select(EvaluationTask).where(EvaluationTask.id == task_id).options(*TASK_LOAD_OPTIONS))
    if task is None:
        raise ApiError(404, "evaluation_task_not_found", "评估任务不存在")
    return task


@router.get("/evaluation-tasks/{task_id}", response_model=EvaluationTaskDetail)
def get_evaluation_task(
    task_id: uuid.UUID, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
) -> EvaluationTaskDetail:
    return task_detail(_load_task(session, task_id), settings)


@router.post("/evaluation-tasks/{task_id}/cancel", response_model=EvaluationTaskDetail, status_code=202)
def cancel_evaluation_task(
    task_id: uuid.UUID,
    session: Session = Depends(get_session),
    jobs: JobManager = Depends(get_jobs),
    settings: Settings = Depends(get_settings),
) -> EvaluationTaskDetail:
    evaluation_service.cancel_task(session, jobs, task_id)
    return task_detail(_load_task(session, task_id), settings)


@router.post("/evaluation-tasks/{task_id}/retry", response_model=EvaluationTaskDetail, status_code=202)
def retry_evaluation_task(
    task_id: uuid.UUID,
    payload: RetryRequest | None = None,
    session: Session = Depends(get_session),
    secrets_manager: SecretManager = Depends(get_secrets),
    settings: Settings = Depends(get_settings),
) -> EvaluationTaskDetail:
    evaluation_service.retry_task(session, secrets_manager, task_id, payload or RetryRequest())
    return task_detail(_load_task(session, task_id), settings)


def _load_run(session: Session, run_id: uuid.UUID) -> EvaluationRun:
    run = session.scalar(
        select(EvaluationRun)
        .where(EvaluationRun.id == run_id)
        .options(selectinload(EvaluationRun.attempts), selectinload(EvaluationRun.dataset))
    )
    if run is None:
        raise ApiError(404, "evaluation_run_not_found", "评估子任务不存在")
    return run


@router.get("/evaluation-runs/{run_id}", response_model=EvaluationRunItem)
def get_evaluation_run(run_id: uuid.UUID, session: Session = Depends(get_session)) -> EvaluationRunItem:
    return run_item(_load_run(session, run_id))


@router.post("/evaluation-runs/{run_id}/cancel", response_model=EvaluationRunItem, status_code=202)
def cancel_evaluation_run(
    run_id: uuid.UUID, session: Session = Depends(get_session), jobs: JobManager = Depends(get_jobs)
) -> EvaluationRunItem:
    evaluation_service.cancel_run(session, jobs, run_id)
    return run_item(_load_run(session, run_id))


@router.post("/evaluation-runs/{run_id}/retry", response_model=EvaluationRunItem, status_code=202)
def retry_evaluation_run(
    run_id: uuid.UUID,
    payload: RetryRequest | None = None,
    session: Session = Depends(get_session),
    secrets_manager: SecretManager = Depends(get_secrets),
) -> EvaluationRunItem:
    evaluation_service.retry_run(session, secrets_manager, run_id, payload or RetryRequest())
    return run_item(_load_run(session, run_id))


@router.get("/evaluation-runs/{run_id}/attempts/{attempt_id}/logs", response_model=AttemptLogsResponse)
def list_attempt_logs(
    run_id: uuid.UUID,
    attempt_id: uuid.UUID,
    after_sequence: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=5000),
    session: Session = Depends(get_session),
) -> AttemptLogsResponse:
    attempt = session.get(EvaluationAttempt, attempt_id)
    if attempt is None or attempt.run_id != run_id:
        raise ApiError(404, "attempt_not_found", "attempt 不存在")
    rows = session.scalars(
        select(EvaluationAttemptLog)
        .where(EvaluationAttemptLog.attempt_id == attempt_id, EvaluationAttemptLog.sequence > after_sequence)
        .order_by(EvaluationAttemptLog.sequence)
        .limit(limit + 1)
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    items = [
        AttemptLogItem(
            sequence=row.sequence,
            occurred_at=row.occurred_at,
            level=row.level,
            source=row.source,
            stage=row.stage,
            message=row.message,
        )
        for row in rows
    ]
    return AttemptLogsResponse(items=items, has_more=has_more)


def _sample_kind_expression():
    usable = EvaluationSampleResult.status.in_(USABLE_SAMPLE_STATUSES) & EvaluationSampleResult.score.is_not(None)
    return case(
        (usable & (EvaluationSampleResult.score >= 1.0), "passed"),
        (usable, "partial"),
        else_="failed",
    )


@router.get("/evaluation-runs/{run_id}/samples", response_model=SampleResultPage)
def list_run_samples(
    run_id: uuid.UUID,
    status: str | None = Query(default=None, pattern="^(passed|partial|failed)$"),
    query: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    session: Session = Depends(get_session),
) -> SampleResultPage:
    evaluation_service.get_run(session, run_id)
    kind = _sample_kind_expression()
    base = select(EvaluationSampleResult).where(EvaluationSampleResult.run_id == run_id)
    if query:
        pattern = f"%{query.strip()}%"
        base = base.where(
            or_(
                EvaluationSampleResult.input_text.ilike(pattern),
                EvaluationSampleResult.prediction.ilike(pattern),
                EvaluationSampleResult.target.ilike(pattern),
            )
        )
    counts = session.execute(
        select(
            func.count(case((kind == "passed", 1))),
            func.count(case((kind == "partial", 1))),
            func.count(case((kind == "failed", 1))),
        ).where(EvaluationSampleResult.run_id == run_id)
    ).one()
    if status:
        base = base.where(kind == status)
    total_items = int(session.scalar(select(func.count()).select_from(base.subquery())) or 0)
    rows = session.scalars(
        base.order_by(EvaluationSampleResult.subset, EvaluationSampleResult.sample_index)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return SampleResultPage(
        items=[sample_item(row) for row in rows],
        page=page,
        page_size=page_size,
        total_items=total_items,
        total_pages=max(1, math.ceil(total_items / page_size)),
        counts=SampleCounts(passed=int(counts[0]), partial=int(counts[1]), failed=int(counts[2])),
    )


@router.post("/evaluation-runs/{run_id}/downloads", response_model=RunDownloadResponse)
def create_run_download(
    run_id: uuid.UUID,
    payload: RunDownloadRequest,
    session: Session = Depends(get_session),
    storage: ObjectStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> RunDownloadResponse:
    run = evaluation_service.get_run(session, run_id)
    artifacts = {item["kind"]: item for item in (run.artifacts or [])}
    if payload.file not in artifacts:
        raise ApiError(409, "artifact_not_available", f"子任务没有可下载的 {payload.file} 文件")
    url = storage.presigned_get_url(artifacts[payload.file]["key"])
    expires_at = datetime.now(UTC) + timedelta(seconds=settings.s3_presign_expiry_seconds)
    return RunDownloadResponse(url=url, expires_at=expires_at)


def attempt_is_active(attempt: EvaluationAttempt) -> bool:
    return attempt.status in ATTEMPT_ACTIVE_STATUSES
