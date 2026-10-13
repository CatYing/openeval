import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Select, delete, func, or_, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from app.api.deps import get_settings, get_storage
from app.database import get_session
from app.errors import ApiError
from app.models import (
    DATASET_STATUSES,
    IMPORT_ACTIVE_STATUSES,
    BenchmarkSetting,
    Dataset,
    DatasetImport,
    DatasetImportLog,
    EvaluationRun,
    LeaderboardDataset,
    ScoreEntry,
)
from app.object_storage import ObjectStorage
from app.pagination import decode_dataset_cursor, encode_dataset_cursor
from app.schemas import (
    DatasetDetail,
    DatasetPage,
    DatasetTagsResponse,
    DatasetUpdateRequest,
    DownloadRequest,
    DownloadResponse,
)
from app.serializers import dataset_detail, dataset_summary
from app.settings import Settings

router = APIRouter(tags=["datasets"])


def _latest_imports(session: Session, datasets: list[Dataset]) -> dict[uuid.UUID, DatasetImport]:
    import_ids = [dataset.latest_import_id for dataset in datasets if dataset.latest_import_id is not None]
    if not import_ids:
        return {}
    rows = session.scalars(select(DatasetImport).where(DatasetImport.id.in_(import_ids))).all()
    return {row.id: row for row in rows}


def _apply_filters(statement: Select, query: str | None, tag: str | None, status: str | None) -> Select:
    if query:
        pattern = f"%{query.strip()}%"
        statement = statement.where(
            or_(
                Dataset.pretty_name.ilike(pattern),
                Dataset.benchmark_name.ilike(pattern),
                Dataset.description.ilike(pattern),
            )
        )
    if tag:
        statement = statement.where(Dataset.tags.cast(JSONB).contains([tag]))
    if status:
        if status not in DATASET_STATUSES:
            raise ApiError(422, "invalid_status", f"status 只能是 {', '.join(DATASET_STATUSES)}")
        statement = statement.where(Dataset.status == status)
    return statement


def _evaluation_enabled(session: Session, benchmark_name: str) -> bool:
    setting = session.get(BenchmarkSetting, benchmark_name)
    return bool(setting and setting.enabled)


@router.get("/datasets", response_model=DatasetPage)
def list_datasets(
    query: str | None = Query(default=None, max_length=200),
    tag: str | None = Query(default=None, max_length=32),
    status: str | None = None,
    evaluation_enabled: bool | None = None,
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> DatasetPage:
    # 允许发起评估的评估集排在前面，各组内按创建时间倒序；cursor 记录分组后按键集翻页
    enabled_expr = func.coalesce(BenchmarkSetting.enabled, False)
    statement = _apply_filters(
        select(Dataset, enabled_expr.label("evaluation_enabled")).outerjoin(
            BenchmarkSetting, BenchmarkSetting.benchmark_name == Dataset.benchmark_name
        ),
        query,
        tag,
        status,
    )
    if evaluation_enabled is not None:
        statement = statement.where(enabled_expr.is_(evaluation_enabled))
    if cursor:
        cursor_enabled, created_at, row_id = decode_dataset_cursor(cursor)
        older = or_(Dataset.created_at < created_at, (Dataset.created_at == created_at) & (Dataset.id < row_id))
        if cursor_enabled:
            statement = statement.where(or_(enabled_expr.is_(False), (enabled_expr.is_(True)) & older))
        else:
            statement = statement.where(enabled_expr.is_(False), older)
    statement = statement.order_by(enabled_expr.desc(), Dataset.created_at.desc(), Dataset.id.desc()).limit(limit + 1)
    rows = session.execute(statement).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    datasets = [row[0] for row in rows]
    latest = _latest_imports(session, datasets)
    items = [dataset_summary(row[0], latest.get(row[0].latest_import_id), bool(row[1])) for row in rows]
    next_cursor = encode_dataset_cursor(bool(rows[-1][1]), rows[-1][0].created_at, rows[-1][0].id) if has_more else None
    return DatasetPage(items=items, next_cursor=next_cursor, has_more=has_more)


@router.get("/dataset-tags", response_model=DatasetTagsResponse)
def list_dataset_tags(session: Session = Depends(get_session)) -> DatasetTagsResponse:
    rows = session.execute(
        text("SELECT DISTINCT tag FROM datasets, jsonb_array_elements_text(tags) AS tag ORDER BY tag")
    ).scalars()
    return DatasetTagsResponse(tags=list(rows))


def _get_dataset(session: Session, dataset_id: uuid.UUID, lock: bool = False) -> Dataset:
    dataset = session.get(Dataset, dataset_id, with_for_update=lock)
    if dataset is None:
        raise ApiError(404, "dataset_not_found", "数据集不存在")
    return dataset


@router.get("/datasets/{dataset_id}", response_model=DatasetDetail)
def get_dataset(dataset_id: uuid.UUID, session: Session = Depends(get_session)) -> DatasetDetail:
    dataset = _get_dataset(session, dataset_id)
    latest = session.get(DatasetImport, dataset.latest_import_id) if dataset.latest_import_id else None
    return dataset_detail(dataset, latest, _evaluation_enabled(session, dataset.benchmark_name))


@router.patch("/datasets/{dataset_id}", response_model=DatasetDetail)
def update_dataset(
    dataset_id: uuid.UUID,
    payload: DatasetUpdateRequest,
    session: Session = Depends(get_session),
) -> DatasetDetail:
    dataset = _get_dataset(session, dataset_id, lock=True)
    if payload.description is not None:
        dataset.description = payload.description
    if payload.tags is not None:
        dataset.tags = payload.tags
    session.commit()
    latest = session.get(DatasetImport, dataset.latest_import_id) if dataset.latest_import_id else None
    return dataset_detail(dataset, latest, _evaluation_enabled(session, dataset.benchmark_name))


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(
    dataset_id: uuid.UUID,
    session: Session = Depends(get_session),
    storage: ObjectStorage = Depends(get_storage),
) -> None:
    # 删除评估集记录、引入任务与对象存储里的快照；有评估结果或被榜单引用的评估集不能删
    dataset = _get_dataset(session, dataset_id, lock=True)
    active = session.scalar(
        select(DatasetImport.id).where(
            DatasetImport.dataset_id == dataset.id, DatasetImport.status.in_(IMPORT_ACTIVE_STATUSES)
        )
    )
    if active is not None:
        raise ApiError(409, "import_already_active", "评估集有进行中的引入任务，请先取消", {"import_id": str(active)})
    runs = session.scalar(select(func.count()).select_from(EvaluationRun).where(EvaluationRun.dataset_id == dataset.id))
    boards = session.scalar(
        select(func.count()).select_from(LeaderboardDataset).where(LeaderboardDataset.dataset_id == dataset.id)
    )
    scores = session.scalar(select(func.count()).select_from(ScoreEntry).where(ScoreEntry.dataset_id == dataset.id))
    if runs or boards or scores:
        raise ApiError(
            409,
            "dataset_in_use",
            "评估集已有评估结果或录入成绩或被榜单引用，不能删除",
            {"evaluation_runs": int(runs or 0), "leaderboards": int(boards or 0), "score_entries": int(scores or 0)},
        )
    import_ids = session.scalars(select(DatasetImport.id).where(DatasetImport.dataset_id == dataset.id)).all()
    if import_ids:
        session.execute(delete(DatasetImportLog).where(DatasetImportLog.import_id.in_(import_ids)))
        session.execute(delete(DatasetImport).where(DatasetImport.id.in_(import_ids)))
    session.delete(dataset)
    session.commit()
    storage.delete_prefix(f"datasets/{dataset_id}/")


@router.post("/datasets/{dataset_id}/downloads", response_model=DownloadResponse)
def create_download(
    dataset_id: uuid.UUID,
    payload: DownloadRequest,
    session: Session = Depends(get_session),
    storage: ObjectStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> DownloadResponse:
    dataset = _get_dataset(session, dataset_id)
    if dataset.storage_prefix is None:
        raise ApiError(409, "dataset_not_ready", "数据集尚未成功引入，没有可下载的文件")
    key = f"{dataset.storage_prefix}{payload.file}.json"
    url = storage.presigned_get_url(key)
    expires_at = datetime.now(UTC) + timedelta(seconds=settings.s3_presign_expiry_seconds)
    return DownloadResponse(url=url, expires_at=expires_at)
