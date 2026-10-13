import uuid
from datetime import datetime
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator


class ScoreEntryInput(BaseModel):
    dataset_id: uuid.UUID
    score: float = Field(ge=0, le=100)
    source_url: str = Field(min_length=1, max_length=2000)

    @field_validator("source_url")
    @classmethod
    def _validate_source_url(cls, value: str) -> str:
        stripped = value.strip()
        parts = urlsplit(stripped)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("信息来源必须是有效的 http 或 https 地址")
        return stripped


class ScoreTaskCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    model_id: str = Field(min_length=1, max_length=200)
    entries: list[ScoreEntryInput] = Field(min_length=1, max_length=50)

    @field_validator("name", "model_id")
    @classmethod
    def _strip(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("不能为空白")
        return stripped


class ScoreTaskUpdateRequest(BaseModel):
    # 模型 ID 创建后锁定，编辑只允许改任务名称与成绩条目
    name: str = Field(min_length=1, max_length=200)
    entries: list[ScoreEntryInput] = Field(min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("不能为空白")
        return stripped


class ScoreEntryItem(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    benchmark_name: str
    pretty_name: str
    score: float
    source_url: str
    created_at: datetime
    updated_at: datetime


class ScoreTaskItem(BaseModel):
    id: uuid.UUID
    name: str
    model_id: str
    entry_count: int
    average_score: float | None
    entries: list[ScoreEntryItem]
    created_at: datetime
    updated_at: datetime


class ScoreTaskPage(BaseModel):
    items: list[ScoreTaskItem]
    next_cursor: str | None
    has_more: bool
    total_items: int
