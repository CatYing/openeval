import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.errors import ApiError
from app.models import Dataset, ScoreEntry, ScoreTask, utcnow
from app.pagination import decode_offset
from app.score_task_schemas import (
    ScoreEntryInput,
    ScoreEntryItem,
    ScoreTaskCreateRequest,
    ScoreTaskItem,
    ScoreTaskUpdateRequest,
)

TASK_LOAD_OPTIONS = [selectinload(ScoreTask.entries).selectinload(ScoreEntry.dataset)]


def get_task(session: Session, task_id: uuid.UUID) -> ScoreTask:
    task = session.get(ScoreTask, task_id, options=TASK_LOAD_OPTIONS)
    if task is None:
        raise ApiError(404, "score_task_not_found", "成绩任务不存在")
    return task


def task_item(task: ScoreTask) -> ScoreTaskItem:
    return ScoreTaskItem(
        id=task.id,
        name=task.name,
        model_id=task.model_id,
        entry_count=len(task.entries),
        average_score=float(task.average_score) if task.average_score is not None else None,
        entries=[
            ScoreEntryItem(
                id=entry.id,
                dataset_id=entry.dataset_id,
                benchmark_name=entry.dataset.benchmark_name,
                pretty_name=entry.dataset.pretty_name,
                score=float(entry.score),
                source_url=entry.source_url,
                created_at=entry.created_at,
                updated_at=entry.updated_at,
            )
            for entry in task.entries
        ],
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _load_datasets(session: Session, items: list[ScoreEntryInput]) -> None:
    # 校验请求里的成绩条目：任务内评估集不重复，评估集存在且不在引入中；
    # 引入失败的不需要跑数据，可以录入成绩
    seen: set[uuid.UUID] = set()
    for item in items:
        if item.dataset_id in seen:
            raise ApiError(422, "score_entry_dataset_duplicate", "同一个任务里每个评估集只能有一条成绩")
        seen.add(item.dataset_id)
    rows = {row.id: row for row in session.scalars(select(Dataset).where(Dataset.id.in_(seen))).all()}
    missing = [str(dataset_id) for dataset_id in seen if dataset_id not in rows]
    if missing:
        raise ApiError(404, "dataset_not_found", "评估集不存在", {"dataset_ids": missing})
    importing = [row.pretty_name for row in rows.values() if row.status == "importing"]
    if importing:
        raise ApiError(422, "dataset_importing", "评估集正在引入，引入结束后才能录入成绩", {"datasets": importing})


def _refresh_average(task: ScoreTask) -> None:
    scores = [float(entry.score) for entry in task.entries]
    task.average_score = round(sum(scores) / len(scores), 2) if scores else None


def create_task(session: Session, payload: ScoreTaskCreateRequest) -> ScoreTask:
    _load_datasets(session, payload.entries)
    task = ScoreTask(name=payload.name, model_id=payload.model_id)
    task.entries = [
        ScoreEntry(dataset_id=item.dataset_id, score=item.score, source_url=item.source_url) for item in payload.entries
    ]
    _refresh_average(task)
    session.add(task)
    session.commit()
    return get_task(session, task.id)


def update_task(session: Session, task_id: uuid.UUID, payload: ScoreTaskUpdateRequest) -> ScoreTask:
    task = get_task(session, task_id)
    _load_datasets(session, payload.entries)
    existing = {entry.dataset_id: entry for entry in task.entries}
    incoming_ids = {item.dataset_id for item in payload.entries}
    changed = False
    if task.name != payload.name:
        task.name = payload.name
        changed = True
    for item in payload.entries:
        entry = existing.get(item.dataset_id)
        if entry is None:
            task.entries.append(ScoreEntry(dataset_id=item.dataset_id, score=item.score, source_url=item.source_url))
            changed = True
        elif float(entry.score) != item.score or entry.source_url != item.source_url:
            # 变化的条目刷新 updated_at，榜单把它当作该模型该评估集的最新成绩
            entry.score = item.score
            entry.source_url = item.source_url
            entry.updated_at = utcnow()
            changed = True
    for entry in list(task.entries):
        if entry.dataset_id not in incoming_ids:
            # 从集合移除，delete-orphan 级联删除数据库记录
            task.entries.remove(entry)
            changed = True
    if changed:
        task.updated_at = utcnow()
        _refresh_average(task)
        session.commit()
    return get_task(session, task_id)


def delete_task(session: Session, task_id: uuid.UUID) -> None:
    task = get_task(session, task_id)
    session.delete(task)
    session.commit()


def list_tasks(
    session: Session, query: str | None, dataset_id: uuid.UUID | None, limit: int, cursor: str | None
) -> tuple[list[ScoreTask], int, str | None, bool]:
    statement = select(ScoreTask).options(*TASK_LOAD_OPTIONS)
    if query:
        pattern = f"%{query.strip()}%"
        statement = statement.where(or_(ScoreTask.name.ilike(pattern), ScoreTask.model_id.ilike(pattern)))
    if dataset_id is not None:
        statement = statement.where(
            ScoreTask.id.in_(select(ScoreEntry.task_id).where(ScoreEntry.dataset_id == dataset_id))
        )
    total = int(session.scalar(select(func.count()).select_from(statement.subquery())) or 0)
    offset = decode_offset(cursor)
    rows = session.scalars(
        statement.order_by(ScoreTask.created_at.desc(), ScoreTask.id.desc()).offset(offset).limit(limit + 1)
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = str(offset + limit) if has_more else None
    return rows, total, next_cursor, has_more
