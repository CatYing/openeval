import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

LeaderboardSort = Literal["activity", "models", "datasets", "name"]


class LeaderboardDatasetRef(BaseModel):
    id: uuid.UUID
    benchmark_name: str
    pretty_name: str
    sample_count: int | None
    primary_metric: str | None


class LeaderboardWriteRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=4000)
    dataset_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)

    @field_validator("name", "description")
    @classmethod
    def _strip(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("不能为空白")
        return stripped


class LeaderboardItem(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    dataset_count: int
    ranked_model_count: int
    partial_model_count: int
    dataset_preview: list[LeaderboardDatasetRef]
    remaining_dataset_count: int
    ranking_activity_at: datetime
    created_at: datetime
    updated_at: datetime


class LeaderboardDetail(LeaderboardItem):
    datasets: list[LeaderboardDatasetRef]


class LeaderboardPage(BaseModel):
    items: list[LeaderboardItem]
    next_cursor: str | None
    has_more: bool
    total_items: int


class DatasetScore(BaseModel):
    dataset_id: uuid.UUID
    score: float | None
    run_id: uuid.UUID | None
    task_id: uuid.UUID | None
    source: str | None = None
    score_task_id: uuid.UUID | None = None
    completed_at: datetime | None


class RankingItem(BaseModel):
    model_id: str
    rank: int | None
    average_score: float | None
    result_count: int
    required_result_count: int
    complete: bool
    dataset_scores: list[DatasetScore]
    latest_result_at: datetime | None


class RankingsResponse(BaseModel):
    leaderboard_id: uuid.UUID
    dataset_columns: list[LeaderboardDatasetRef]
    items: list[RankingItem]
    next_cursor: str | None
    has_more: bool
    total_models: int
    calculated_at: datetime
