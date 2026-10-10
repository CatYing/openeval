import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app import import_service
from app.api.deps import get_catalog, get_jobs, get_settings
from app.catalog import BenchmarkCatalog
from app.database import get_session
from app.errors import ApiError
from app.kubernetes_jobs import JobManager
from app.models import IMPORT_STATUSES, Dataset, DatasetImport, DatasetImportLog
from app.pagination import decode_cursor, encode_cursor
from app.schemas import (
    DatasetImportCreateRequest,
    DatasetImportItem,
    DatasetImportLogItem,
    DatasetImportLogsResponse,
    DatasetImportPage,
)
from app.serializers import import_item
from app.settings import Settings

router = APIRouter(prefix="/dataset-imports", tags=["dataset-imports"])


@router.post("", response_model=DatasetImportItem, status_code=202)
def create_dataset_import(
    payload: DatasetImportCreateRequest,
    session: Session = Depends(get_session),
    catalog: BenchmarkCatalog = Depends(get_catalog),
    jobs: JobManager = Depends(get_jobs),
    settings: Settings = Depends(get_settings),
) -> DatasetImportItem:
    dataset_import = import_service.create_import(
        session, catalog, jobs, settings, payload.benchmark_name, payload.description, payload.tags
    )
    return import_item(dataset_import)


@router.get("", response_model=DatasetImportPage)
def list_dataset_imports(
    status: str | None = None,
    query: str | None = Query(default=None, max_length=200),
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> DatasetImportPage:
    statement = select(DatasetImport).options(selectinload(DatasetImport.dataset))
    if status:
        if status not in IMPORT_STATUSES:
            raise ApiError(422, "invalid_status", f"status 只能是 {', '.join(IMPORT_STATUSES)}")
        statement = statement.where(DatasetImport.status == status)
    if query:
        pattern = f"%{query.strip()}%"
        statement = statement.join(Dataset).where(
            or_(Dataset.pretty_name.ilike(pattern), Dataset.benchmark_name.ilike(pattern))
        )
    if cursor:
        created_at, row_id = decode_cursor(cursor)
        statement = statement.where(
            or_(
                DatasetImport.created_at < created_at,
                (DatasetImport.created_at == created_at) & (DatasetImport.id < row_id),
            )
        )
    statement = statement.order_by(DatasetImport.created_at.desc(), DatasetImport.id.desc()).limit(limit + 1)
    rows = session.scalars(statement).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = encode_cursor(rows[-1].created_at, rows[-1].id) if has_more else None
    return DatasetImportPage(items=[import_item(row) for row in rows], next_cursor=next_cursor, has_more=has_more)


@router.get("/{import_id}", response_model=DatasetImportItem)
def get_dataset_import(import_id: uuid.UUID, session: Session = Depends(get_session)) -> DatasetImportItem:
    return import_item(import_service.get_import(session, import_id))


@router.get("/{import_id}/logs", response_model=DatasetImportLogsResponse)
def list_dataset_import_logs(
    import_id: uuid.UUID,
    after_sequence: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=5000),
    session: Session = Depends(get_session),
) -> DatasetImportLogsResponse:
    import_service.get_import(session, import_id)
    rows = session.scalars(
        select(DatasetImportLog)
        .where(DatasetImportLog.import_id == import_id, DatasetImportLog.sequence > after_sequence)
        .order_by(DatasetImportLog.sequence)
        .limit(limit + 1)
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    items = [
        DatasetImportLogItem(
            sequence=row.sequence, occurred_at=row.occurred_at, level=row.level, stage=row.stage, message=row.message
        )
        for row in rows
    ]
    return DatasetImportLogsResponse(items=items, has_more=has_more)


@router.post("/{import_id}/cancel", response_model=DatasetImportItem, status_code=202)
def cancel_dataset_import(
    import_id: uuid.UUID,
    session: Session = Depends(get_session),
    jobs: JobManager = Depends(get_jobs),
) -> DatasetImportItem:
    return import_item(import_service.cancel_import(session, jobs, import_id))


@router.post("/{import_id}/retry", response_model=DatasetImportItem, status_code=202)
def retry_dataset_import(
    import_id: uuid.UUID,
    session: Session = Depends(get_session),
    catalog: BenchmarkCatalog = Depends(get_catalog),
    jobs: JobManager = Depends(get_jobs),
    settings: Settings = Depends(get_settings),
) -> DatasetImportItem:
    return import_item(import_service.retry_import(session, catalog, jobs, settings, import_id))
