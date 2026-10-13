import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import leaderboard_service
from app.database import get_session
from app.leaderboard_schemas import (
    LeaderboardDetail,
    LeaderboardPage,
    LeaderboardSort,
    LeaderboardWriteRequest,
    RankingsResponse,
)
from app.models import utcnow
from app.pagination import decode_offset

router = APIRouter(tags=["leaderboards"])


@router.get("/leaderboards", response_model=LeaderboardPage)
def list_leaderboards(
    query: str | None = Query(default=None, max_length=200),
    sort: LeaderboardSort = "activity",
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> LeaderboardPage:
    items = leaderboard_service.list_leaderboards(session, query, sort)
    offset = decode_offset(cursor)
    page = items[offset : offset + limit]
    has_more = offset + limit < len(items)
    return LeaderboardPage(
        items=page,
        next_cursor=str(offset + limit) if has_more else None,
        has_more=has_more,
        total_items=len(items),
    )


@router.post("/leaderboards", response_model=LeaderboardDetail, status_code=201)
def create_leaderboard(payload: LeaderboardWriteRequest, session: Session = Depends(get_session)) -> LeaderboardDetail:
    leaderboard = leaderboard_service.create_leaderboard(session, payload)
    return leaderboard_service.leaderboard_detail(session, leaderboard)


@router.get("/leaderboards/{leaderboard_id}", response_model=LeaderboardDetail)
def get_leaderboard(leaderboard_id: uuid.UUID, session: Session = Depends(get_session)) -> LeaderboardDetail:
    leaderboard = leaderboard_service.get_leaderboard(session, leaderboard_id)
    return leaderboard_service.leaderboard_detail(session, leaderboard)


@router.put("/leaderboards/{leaderboard_id}", response_model=LeaderboardDetail)
def update_leaderboard(
    leaderboard_id: uuid.UUID, payload: LeaderboardWriteRequest, session: Session = Depends(get_session)
) -> LeaderboardDetail:
    leaderboard = leaderboard_service.update_leaderboard(session, leaderboard_id, payload)
    return leaderboard_service.leaderboard_detail(session, leaderboard)


@router.delete("/leaderboards/{leaderboard_id}", status_code=204)
def delete_leaderboard(leaderboard_id: uuid.UUID, session: Session = Depends(get_session)) -> None:
    leaderboard_service.delete_leaderboard(session, leaderboard_id)


@router.get("/leaderboards/{leaderboard_id}/rankings", response_model=RankingsResponse)
def get_rankings(
    leaderboard_id: uuid.UUID,
    query: str | None = Query(default=None, max_length=200),
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_session),
) -> RankingsResponse:
    leaderboard = leaderboard_service.get_leaderboard(session, leaderboard_id)
    ranking = leaderboard_service.leaderboard_ranking(session, leaderboard)
    items = ranking.items
    if query:
        needle = query.strip().casefold()
        items = [item for item in items if needle in item.model_id.casefold()]
    offset = decode_offset(cursor)
    page = items[offset : offset + limit]
    has_more = offset + limit < len(items)
    return RankingsResponse(
        leaderboard_id=leaderboard.id,
        dataset_columns=[leaderboard_service.dataset_ref(link.dataset) for link in leaderboard.datasets],
        items=page,
        next_cursor=str(offset + limit) if has_more else None,
        has_more=has_more,
        total_models=len(items),
        calculated_at=utcnow(),
    )
