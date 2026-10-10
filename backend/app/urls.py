from urllib.parse import urlsplit


def validate_base_url(value: str) -> str:
    value = value.strip()
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https"):
        raise ValueError("Base URL 必须以 http:// 或 https:// 开头")
    if not parts.hostname:
        raise ValueError("Base URL 缺少主机名")
    if parts.username or parts.password:
        raise ValueError("Base URL 不能包含用户名或密码")
    if parts.query or parts.fragment:
        raise ValueError("Base URL 不能包含查询参数或 fragment")
    return value.rstrip("/")
