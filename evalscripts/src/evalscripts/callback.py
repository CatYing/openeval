from datetime import UTC, datetime
from typing import Any

import httpx


class CallbackClient:
    # 与后端内部回调接口通信，事件序号在本进程内单调递增
    def __init__(self, base_url: str, resource_path: str, token: str) -> None:
        self._resource_path = resource_path.rstrip("/")
        self._client = httpx.Client(
            base_url=base_url,
            headers={"X-Runner-Callback-Token": token},
            timeout=httpx.Timeout(120.0),
        )
        self._sequence = 0

    def fetch_input(self) -> dict[str, Any]:
        response = self._client.get(f"{self._resource_path}/input")
        response.raise_for_status()
        return response.json()

    def _next_sequence(self) -> int:
        self._sequence += 1
        return self._sequence

    def post_events(self, events: list[dict[str, Any]]) -> None:
        if not events:
            return
        for event in events:
            event["sequence"] = self._next_sequence()
            event.setdefault("occurred_at", datetime.now(UTC).isoformat())
        response = self._client.post(f"{self._resource_path}/events", json={"events": events})
        response.raise_for_status()
        accepted = response.json()["accepted_through_sequence"]
        if accepted < events[-1]["sequence"]:
            raise RuntimeError(f"后端接受的序号 {accepted} 小于发送的序号 {events[-1]['sequence']}")

    def _post(self, event: dict[str, Any]) -> None:
        self.post_events([event])

    def progress(
        self,
        stage: str,
        processed: int,
        total: int | None = None,
        unit: str | None = None,
        artifacts_uploaded: bool = False,
    ) -> None:
        event: dict[str, Any] = {"type": "progress", "stage": stage, "processed": processed, "total": total}
        if unit is not None:
            event["unit"] = unit
        if artifacts_uploaded:
            event["artifacts_uploaded"] = True
        self._post(event)

    def log(self, level: str, message: str, stage: str | None = None, source: str | None = None) -> None:
        self._post(log_event(level, message, stage, source))

    def completion_succeeded(self, summary: dict[str, Any]) -> None:
        self._post({"type": "completion", "status": "succeeded", "summary": summary, "error": None})

    def completion_failed(self, code: str, message: str, artifacts_uploaded: bool = False) -> None:
        self._post(
            {
                "type": "completion",
                "status": "failed",
                "summary": None,
                "error": {"code": code, "message": message},
                "artifacts_uploaded": artifacts_uploaded,
            }
        )

    def post_samples(self, items: list[dict[str, Any]]) -> int:
        response = self._client.post(f"{self._resource_path}/samples", json={"items": items})
        response.raise_for_status()
        return int(response.json()["accepted"])

    def close(self) -> None:
        self._client.close()


def log_event(level: str, message: str, stage: str | None = None, source: str | None = None) -> dict[str, Any]:
    event: dict[str, Any] = {"type": "log", "level": level, "stage": stage, "message": message[:8000]}
    if source is not None:
        event["source"] = source
    return event
