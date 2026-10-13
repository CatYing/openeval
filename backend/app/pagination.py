import base64
import json
import uuid
from datetime import datetime

from app.errors import ApiError


def encode_cursor(created_at: datetime, row_id: uuid.UUID) -> str:
    payload = json.dumps({"t": created_at.isoformat(), "id": str(row_id)})
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        payload = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
        return datetime.fromisoformat(payload["t"]), uuid.UUID(payload["id"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ApiError(400, "invalid_cursor", "cursor 无法解析") from exc


def encode_dataset_cursor(evaluation_enabled: bool, created_at: datetime, row_id: uuid.UUID) -> str:
    # 评估集列表先按是否允许评估分组，再按创建时间倒序，cursor 要记住分组
    payload = json.dumps({"e": evaluation_enabled, "t": created_at.isoformat(), "id": str(row_id)})
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")


def decode_dataset_cursor(cursor: str) -> tuple[bool, datetime, uuid.UUID]:
    try:
        payload = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
        return bool(payload["e"]), datetime.fromisoformat(payload["t"]), uuid.UUID(payload["id"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ApiError(400, "invalid_cursor", "cursor 无法解析") from exc


def decode_offset(cursor: str | None) -> int:
    if cursor is None:
        return 0
    if not cursor.isdigit():
        raise ApiError(400, "invalid_cursor", "cursor 无法解析")
    return int(cursor)
