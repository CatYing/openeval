import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.errors import ApiError
from app.leaderboard_schemas import (
    DatasetScore,
    LeaderboardDatasetRef,
    LeaderboardDetail,
    LeaderboardItem,
    LeaderboardSort,
    LeaderboardWriteRequest,
    RankingItem,
)
from app.models import (
    Dataset,
    EvaluationRun,
    EvaluationTask,
    Leaderboard,
    LeaderboardDataset,
    ScoreEntry,
    ScoreTask,
    utcnow,
)

PREVIEW_COUNT = 2


@dataclass(frozen=True)
class ResultRow:
    run_id: uuid.UUID | None
    task_id: uuid.UUID | None
    dataset_id: uuid.UUID
    model_id: str
    score: float
    completed_at: datetime
    source: str = "evaluation"
    score_task_id: uuid.UUID | None = None


@dataclass
class RankingResult:
    items: list[RankingItem]
    ranked_model_count: int
    partial_model_count: int
    latest_result_at: datetime | None


def normalize_name(name: str) -> str:
    return " ".join(name.split()).casefold()


def get_leaderboard(session: Session, leaderboard_id: uuid.UUID) -> Leaderboard:
    leaderboard = session.get(Leaderboard, leaderboard_id, options=[selectinload(Leaderboard.datasets)])
    if leaderboard is None:
        raise ApiError(404, "leaderboard_not_found", "榜单不存在")
    return leaderboard


def _selectable_datasets(session: Session, dataset_ids: list[uuid.UUID]) -> list[Dataset]:
    # 按请求顺序去重；引入中的评估集状态还会变化，等引入结束后再加入，
    # 引入失败的不需要跑数据，可以靠录入成绩参与榜单
    ordered: list[uuid.UUID] = []
    for dataset_id in dataset_ids:
        if dataset_id not in ordered:
            ordered.append(dataset_id)
    rows = {row.id: row for row in session.scalars(select(Dataset).where(Dataset.id.in_(ordered))).all()}
    datasets: list[Dataset] = []
    for dataset_id in ordered:
        dataset = rows.get(dataset_id)
        if dataset is None:
            raise ApiError(404, "dataset_not_found", f"评估集 {dataset_id} 不存在")
        if dataset.status == "importing":
            raise ApiError(422, "dataset_importing", f"评估集 {dataset.pretty_name} 正在引入，引入结束后才能加入榜单")
        datasets.append(dataset)
    return datasets


def _assert_name_available(session: Session, name: str, exclude_id: uuid.UUID | None) -> None:
    statement = select(Leaderboard.id).where(Leaderboard.normalized_name == normalize_name(name))
    if exclude_id is not None:
        statement = statement.where(Leaderboard.id != exclude_id)
    if session.scalar(statement) is not None:
        raise ApiError(409, "leaderboard_name_conflict", f"榜单名称 {name} 已经存在")


def create_leaderboard(session: Session, payload: LeaderboardWriteRequest) -> Leaderboard:
    _assert_name_available(session, payload.name, None)
    datasets = _selectable_datasets(session, payload.dataset_ids)
    leaderboard = Leaderboard(
        name=payload.name, normalized_name=normalize_name(payload.name), description=payload.description
    )
    leaderboard.datasets = [
        LeaderboardDataset(dataset_id=dataset.id, position=position) for position, dataset in enumerate(datasets)
    ]
    session.add(leaderboard)
    session.commit()
    return get_leaderboard(session, leaderboard.id)


def update_leaderboard(session: Session, leaderboard_id: uuid.UUID, payload: LeaderboardWriteRequest) -> Leaderboard:
    leaderboard = get_leaderboard(session, leaderboard_id)
    _assert_name_available(session, payload.name, leaderboard.id)
    datasets = _selectable_datasets(session, payload.dataset_ids)
    leaderboard.name = payload.name
    leaderboard.normalized_name = normalize_name(payload.name)
    leaderboard.description = payload.description
    leaderboard.datasets = [
        LeaderboardDataset(dataset_id=dataset.id, position=position) for position, dataset in enumerate(datasets)
    ]
    leaderboard.updated_at = utcnow()
    session.commit()
    session.expire_all()
    return get_leaderboard(session, leaderboard.id)


def delete_leaderboard(session: Session, leaderboard_id: uuid.UUID) -> None:
    leaderboard = get_leaderboard(session, leaderboard_id)
    session.delete(leaderboard)
    session.commit()


def evaluation_results(session: Session, dataset_ids: list[uuid.UUID]) -> list[ResultRow]:
    # 每个模型在每个评估集上取 completed_at 最新的成功子任务，时间相同时取 id 较大者
    statement = (
        select(
            EvaluationRun.id,
            EvaluationRun.task_id,
            EvaluationRun.dataset_id,
            EvaluationTask.model_id,
            EvaluationRun.score,
            EvaluationRun.completed_at,
        )
        .join(EvaluationTask, EvaluationTask.id == EvaluationRun.task_id)
        .where(
            EvaluationRun.status == "succeeded",
            EvaluationRun.score.is_not(None),
            EvaluationRun.completed_at.is_not(None),
            EvaluationRun.dataset_id.in_(dataset_ids),
        )
        .distinct(EvaluationTask.model_id, EvaluationRun.dataset_id)
        .order_by(
            EvaluationTask.model_id,
            EvaluationRun.dataset_id,
            EvaluationRun.completed_at.desc(),
            EvaluationRun.id.desc(),
        )
    )
    return [
        ResultRow(
            run_id=row.id,
            task_id=row.task_id,
            dataset_id=row.dataset_id,
            model_id=row.model_id,
            score=float(row.score),
            completed_at=row.completed_at,
        )
        for row in session.execute(statement).all()
    ]


def manual_results(session: Session, dataset_ids: list[uuid.UUID]) -> list[ResultRow]:
    # 每个模型在每个评估集上取 updated_at 最新的录入成绩，时间相同时取 id 较大者
    statement = (
        select(
            ScoreEntry.task_id,
            ScoreEntry.dataset_id,
            ScoreEntry.score,
            ScoreEntry.updated_at,
            ScoreTask.model_id,
        )
        .join(ScoreTask, ScoreTask.id == ScoreEntry.task_id)
        .where(ScoreEntry.dataset_id.in_(dataset_ids))
        .distinct(ScoreTask.model_id, ScoreEntry.dataset_id)
        .order_by(
            ScoreTask.model_id,
            ScoreEntry.dataset_id,
            ScoreEntry.updated_at.desc(),
            ScoreEntry.id.desc(),
        )
    )
    return [
        ResultRow(
            run_id=None,
            task_id=None,
            dataset_id=row.dataset_id,
            model_id=row.model_id,
            score=float(row.score),
            completed_at=row.updated_at,
            source="manual",
            score_task_id=row.task_id,
        )
        for row in session.execute(statement).all()
    ]


def latest_results(session: Session, dataset_ids: list[uuid.UUID]) -> list[ResultRow]:
    # 自动评估成功子任务与录入成绩合并：同一模型同一评估集取时间最新的一条，时间相同时保留自动评估结果
    if not dataset_ids:
        return []
    merged: dict[tuple[str, uuid.UUID], ResultRow] = {}
    for row in [*evaluation_results(session, dataset_ids), *manual_results(session, dataset_ids)]:
        key = (row.model_id, row.dataset_id)
        current = merged.get(key)
        if current is None or row.completed_at > current.completed_at:
            merged[key] = row
    return list(merged.values())


def compute_rankings(dataset_ids: list[uuid.UUID], results: list[ResultRow]) -> RankingResult:
    # 完整结果的模型按平均分倒序、同分并列名次；缺少结果的模型排在后面，按已有结果数与已有平均分倒序
    by_model: dict[str, dict[uuid.UUID, ResultRow]] = defaultdict(dict)
    for row in results:
        if row.dataset_id in dataset_ids:
            by_model[row.model_id][row.dataset_id] = row
    required = len(dataset_ids)
    complete: list[tuple[float, str, RankingItem]] = []
    partial: list[tuple[int, float, str, RankingItem]] = []
    latest_result_at: datetime | None = None
    for model_id, rows in by_model.items():
        scores = [
            DatasetScore(
                dataset_id=dataset_id,
                score=rows[dataset_id].score if dataset_id in rows else None,
                run_id=rows[dataset_id].run_id if dataset_id in rows else None,
                task_id=rows[dataset_id].task_id if dataset_id in rows else None,
                source=rows[dataset_id].source if dataset_id in rows else None,
                score_task_id=rows[dataset_id].score_task_id if dataset_id in rows else None,
                completed_at=rows[dataset_id].completed_at if dataset_id in rows else None,
            )
            for dataset_id in dataset_ids
        ]
        values = [row.score for row in rows.values()]
        average = round(sum(values) / len(values), 2)
        model_latest = max(row.completed_at for row in rows.values())
        if latest_result_at is None or model_latest > latest_result_at:
            latest_result_at = model_latest
        item = RankingItem(
            model_id=model_id,
            rank=None,
            average_score=average if len(rows) == required else None,
            result_count=len(rows),
            required_result_count=required,
            complete=len(rows) == required,
            dataset_scores=scores,
            latest_result_at=model_latest,
        )
        if item.complete:
            complete.append((-average, model_id, item))
        else:
            partial.append((-len(rows), -average, model_id, item))
    complete.sort(key=lambda entry: (entry[0], entry[1]))
    partial.sort(key=lambda entry: (entry[0], entry[1], entry[2]))
    items: list[RankingItem] = []
    for index, (_, _, item) in enumerate(complete):
        if index > 0 and item.average_score == items[-1].average_score:
            item.rank = items[-1].rank
        else:
            item.rank = index + 1
        items.append(item)
    items.extend(item for _, _, _, item in partial)
    return RankingResult(
        items=items,
        ranked_model_count=len(complete),
        partial_model_count=len(partial),
        latest_result_at=latest_result_at,
    )


def dataset_ref(dataset: Dataset) -> LeaderboardDatasetRef:
    return LeaderboardDatasetRef(
        id=dataset.id,
        benchmark_name=dataset.benchmark_name,
        pretty_name=dataset.pretty_name,
        sample_count=dataset.sample_count,
        primary_metric=dataset.primary_metric,
    )


def _activity_at(leaderboard: Leaderboard, ranking: RankingResult) -> datetime:
    if ranking.latest_result_at is None or ranking.latest_result_at < leaderboard.updated_at:
        return leaderboard.updated_at
    return ranking.latest_result_at


def _item_fields(leaderboard: Leaderboard, ranking: RankingResult) -> dict:
    datasets = [link.dataset for link in leaderboard.datasets]
    return {
        "id": leaderboard.id,
        "name": leaderboard.name,
        "description": leaderboard.description,
        "dataset_count": len(datasets),
        "ranked_model_count": ranking.ranked_model_count,
        "partial_model_count": ranking.partial_model_count,
        "dataset_preview": [dataset_ref(dataset) for dataset in datasets[:PREVIEW_COUNT]],
        "remaining_dataset_count": max(0, len(datasets) - PREVIEW_COUNT),
        "ranking_activity_at": _activity_at(leaderboard, ranking),
        "created_at": leaderboard.created_at,
        "updated_at": leaderboard.updated_at,
    }


def leaderboard_ranking(session: Session, leaderboard: Leaderboard) -> RankingResult:
    dataset_ids = [link.dataset_id for link in leaderboard.datasets]
    return compute_rankings(dataset_ids, latest_results(session, dataset_ids))


def leaderboard_detail(session: Session, leaderboard: Leaderboard) -> LeaderboardDetail:
    ranking = leaderboard_ranking(session, leaderboard)
    return LeaderboardDetail(
        **_item_fields(leaderboard, ranking),
        datasets=[dataset_ref(link.dataset) for link in leaderboard.datasets],
    )


def list_leaderboards(session: Session, query: str | None, sort: LeaderboardSort) -> list[LeaderboardItem]:
    statement = select(Leaderboard).options(selectinload(Leaderboard.datasets).selectinload(LeaderboardDataset.dataset))
    if query:
        pattern = f"%{query.strip()}%"
        statement = statement.where(or_(Leaderboard.name.ilike(pattern), Leaderboard.description.ilike(pattern)))
    leaderboards = session.scalars(statement).all()
    all_dataset_ids = sorted({link.dataset_id for leaderboard in leaderboards for link in leaderboard.datasets})
    results = latest_results(session, all_dataset_ids)
    items = [
        LeaderboardItem(
            **_item_fields(leaderboard, compute_rankings([link.dataset_id for link in leaderboard.datasets], results))
        )
        for leaderboard in leaderboards
    ]
    if sort == "name":
        items.sort(key=lambda item: item.name.casefold())
    elif sort == "models":
        items.sort(key=lambda item: (-item.ranked_model_count, -item.ranking_activity_at.timestamp()))
    elif sort == "datasets":
        items.sort(key=lambda item: (-item.dataset_count, -item.ranking_activity_at.timestamp()))
    else:
        items.sort(key=lambda item: -item.ranking_activity_at.timestamp())
    return items
