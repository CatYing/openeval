import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import score_task_service
from app.database import get_session
from app.score_task_schemas import (
    ScoreTaskCreateRequest,
    ScoreTaskItem,
    ScoreTaskPage,
    ScoreTaskUpdateRequest,
)

router = APIRouter(tags=["score-tasks"])


@router.get("/score-tasks", response_model=ScoreTaskPage)
def list_score_tasks(
    query: str | None = Query(default=None, max_length=200),
    dataset_id: uuid.UUID | None = None,
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> ScoreTaskPage:
    rows, total, next_cursor, has_more = score_task_service.list_tasks(session, query, dataset_id, limit, cursor)
    return ScoreTaskPage(
        items=[score_task_service.task_item(row) for row in rows],
        next_cursor=next_cursor,
        has_more=has_more,
        total_items=total,
    )


@router.post("/score-tasks", response_model=ScoreTaskItem, status_code=201)
def create_score_task(payload: ScoreTaskCreateRequest, session: Session = Depends(get_session)) -> ScoreTaskItem:
    return score_task_service.task_item(score_task_service.create_task(session, payload))


@router.get("/score-tasks/{task_id}", response_model=ScoreTaskItem)
def get_score_task(task_id: uuid.UUID, session: Session = Depends(get_session)) -> ScoreTaskItem:
    return score_task_service.task_item(score_task_service.get_task(session, task_id))


@router.put("/score-tasks/{task_id}", response_model=ScoreTaskItem)
def update_score_task(
    task_id: uuid.UUID, payload: ScoreTaskUpdateRequest, session: Session = Depends(get_session)
) -> ScoreTaskItem:
    return score_task_service.task_item(score_task_service.update_task(session, task_id, payload))


@router.delete("/score-tasks/{task_id}", status_code=204)
def delete_score_task(task_id: uuid.UUID, session: Session = Depends(get_session)) -> None:
    score_task_service.delete_task(session, task_id)
