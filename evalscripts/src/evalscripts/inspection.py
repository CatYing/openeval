import json
from pathlib import Path
from typing import Any

PREVIEW_ROWS = 20
PREVIEW_MAX_CHARS = 500


def _truncate_value(value: Any) -> Any:
    if isinstance(value, str):
        if len(value) > PREVIEW_MAX_CHARS:
            return value[:PREVIEW_MAX_CHARS] + f"…(截断，共 {len(value)} 字符)"
        return value
    if isinstance(value, bool | int | float) or value is None:
        return value
    encoded = json.dumps(value, ensure_ascii=False, default=str)
    if len(encoded) > PREVIEW_MAX_CHARS:
        return encoded[:PREVIEW_MAX_CHARS] + f"…(截断，共 {len(encoded)} 字符)"
    return json.loads(encoded)


def _message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            text = getattr(item, "text", None)
            if isinstance(text, str):
                parts.append(text)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts)
    return str(content)


def sample_input_text(sample_input: Any) -> str:
    # Sample.input 可能是字符串或 ChatMessage 列表，取全部用户消息的文本
    if isinstance(sample_input, str):
        return sample_input
    texts = []
    for message in sample_input:
        role = getattr(message, "role", None)
        if role in (None, "user"):
            texts.append(_message_text(getattr(message, "content", message)))
    return "\n\n".join(texts)


def _preview_row(subset: str, sample: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "subset": subset,
        "id": sample.id,
        "input": _truncate_value(sample_input_text(sample.input)),
        "target": _truncate_value(sample.target),
    }
    if sample.choices:
        row["choices"] = _truncate_value(list(sample.choices))
    for key, value in (sample.metadata or {}).items():
        if key not in row:
            row[key] = _truncate_value(value)
    return row


def _type_name(value: Any) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def inspect_snapshot(
    benchmark_name: str,
    snapshot_dir: Path,
    cache_dir: Path,
    eval_split: str | None,
    subset_list: list[str],
    extra_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    # 用 evalscope 的 adapter 从本地快照加载，确认数据可用并统计样本数；字段与预览来自加载后的 Sample
    import evalscope  # noqa: F401  # 触发 benchmark 注册
    from evalscope.api.registry import get_benchmark
    from evalscope.config import TaskConfig

    dataset_args: dict[str, Any] = {"local_path": str(snapshot_dir)}
    if subset_list:
        dataset_args["subset_list"] = list(subset_list)
    if extra_params:
        dataset_args["extra_params"] = dict(extra_params)
    config = TaskConfig(
        datasets=[benchmark_name],
        dataset_args={benchmark_name: dataset_args},
        dataset_dir=str(cache_dir),
    )
    adapter = get_benchmark(benchmark_name, config)
    dataset_dict = adapter.load_dataset()
    split_counts = []
    preview_rows: list[dict[str, Any]] = []
    for subset_name, dataset in dataset_dict.items():
        label = eval_split or "default"
        if subset_name != "default":
            label = f"{subset_name}/{label}"
        split_counts.append({"split": label, "sample_count": len(dataset)})
        for sample in dataset:
            if len(preview_rows) >= PREVIEW_ROWS:
                break
            preview_rows.append(_preview_row(subset_name, sample))
    sample_count = sum(item["sample_count"] for item in split_counts)
    if sample_count == 0:
        raise ValueError(f"benchmark {benchmark_name} 从快照加载后没有任何样本")

    columns: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in preview_rows:
        for key, value in row.items():
            if key in seen:
                continue
            seen.add(key)
            columns.append({"name": key, "data_type": _type_name(value)})
    return {
        "sample_count": sample_count,
        "split_counts": split_counts,
        "columns": columns,
        "sample_preview": preview_rows,
    }
