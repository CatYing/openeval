import time

import httpx

from app.evaluation_schemas import ConnectionTestRequest, ConnectionTestResponse, headers_to_dict


def test_model_connection(payload: ConnectionTestRequest, timeout_seconds: float) -> ConnectionTestResponse:
    # 向模型接口发送一次最小的 chat completion 请求，返回真实结果
    headers = {"Content-Type": "application/json", **headers_to_dict(payload.extra_headers)}
    if payload.api_key:
        headers["Authorization"] = f"Bearer {payload.api_key}"
    body = {
        "model": payload.model_id,
        "messages": [{"role": "user", "content": "Reply with the single word: pong"}],
        "max_tokens": 8,
        "temperature": 0,
    }
    started = time.monotonic()
    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            response = client.post(f"{payload.base_url}/chat/completions", headers=headers, json=body)
    except httpx.HTTPError as exc:
        latency_ms = int((time.monotonic() - started) * 1000)
        return ConnectionTestResponse(
            ok=False, latency_ms=latency_ms, reply_preview=None, error=f"{type(exc).__name__}: {exc}"
        )
    latency_ms = int((time.monotonic() - started) * 1000)
    if response.status_code >= 400:
        return ConnectionTestResponse(
            ok=False,
            latency_ms=latency_ms,
            reply_preview=None,
            error=f"HTTP {response.status_code}: {response.text[:500]}",
        )
    data = response.json()
    choices = data.get("choices") or []
    if not choices:
        return ConnectionTestResponse(
            ok=False, latency_ms=latency_ms, reply_preview=None, error=f"响应中没有 choices: {response.text[:500]}"
        )
    message = choices[0].get("message") or {}
    content = message.get("content") or message.get("reasoning_content") or ""
    return ConnectionTestResponse(ok=True, latency_ms=latency_ms, reply_preview=str(content)[:200], error=None)
