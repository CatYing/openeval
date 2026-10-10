import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

# 与后端 SampleResultIn.input_text 的上限一致，截断提示计入长度
INPUT_TEXT_LIMIT = 4000
TRUNCATED_SUFFIX = "…（已截断）"


def locate_artifacts(work_dir: Path, benchmark_name: str) -> dict[str, Path]:
    # 在 evalscope 输出目录中定位各类产物；model_id 目录名经过 safe_filename，用 glob 匹配
    artifacts: dict[str, Path] = {}
    reports = sorted(work_dir.glob(f"reports/*/{benchmark_name}.json"))
    if not reports:
        raise FileNotFoundError(f"没有找到 {benchmark_name} 的报告文件: {work_dir / 'reports'}")
    artifacts["report"] = reports[0]
    predictions = sorted(work_dir.glob(f"predictions/*/{benchmark_name}_*.jsonl"))
    if predictions:
        artifacts["predictions"] = predictions[0]
    reviews = sorted(work_dir.glob(f"reviews/*/{benchmark_name}_*.jsonl"))
    if reviews:
        artifacts["reviews"] = reviews[0]
    log_file = work_dir / "logs" / "eval_log.log"
    if log_file.is_file():
        artifacts["log"] = log_file
    config_file = work_dir / "configs" / "task_config.yaml"
    if config_file.is_file():
        artifacts["config"] = config_file
    return artifacts


def load_report(path: Path):
    from evalscope.report import Report

    return Report.from_json(str(path))


def summarize_report(report: Any) -> dict[str, Any]:
    primary = report.primary_metric
    if primary is None and report.metrics:
        primary = report.metrics[0]
    metrics = {metric.identity.name: metric.score for metric in report.metrics if metric.score is not None}
    execution = report.execution_summary
    if execution is None:
        execution_summary = {"requested": report.num, "succeeded": report.num, "errored": 0, "incomplete": False}
    else:
        execution_summary = {
            "requested": execution.requested,
            "succeeded": execution.succeeded,
            "errored": execution.errored,
            "incomplete": execution.incomplete,
        }
    score = report.score
    return {
        "score": round(score * 100, 4) if score is not None else None,
        "primary_metric": primary.identity.name if primary is not None else None,
        "metrics": metrics,
        "sample_total": max(report.num, execution_summary["requested"]),
        "execution_summary": execution_summary,
        "report": report.to_dict(),
        "perf_summary": report.perf_metrics,
    }


def _message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts)
    return json.dumps(content, ensure_ascii=False)


def _last_user_text(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            return _message_text(message.get("content"))
    return ""


def drop_broken_jsonl_lines(work_dir: Path) -> int:
    # 检查点可能在 evalscope 写入某行的中途上传，续跑前丢弃预测与评审文件里无法解析的行
    dropped = 0
    for folder in ("predictions", "reviews"):
        for path in (work_dir / folder).rglob("*.jsonl"):
            kept: list[str] = []
            broken = 0
            with path.open(encoding="utf-8") as handle:
                for line in handle:
                    stripped = line.strip()
                    if not stripped:
                        continue
                    try:
                        json.loads(stripped)
                    except json.JSONDecodeError:
                        broken += 1
                        continue
                    kept.append(stripped)
            if broken:
                path.write_text("".join(f"{line}\n" for line in kept), encoding="utf-8")
                dropped += broken
    return dropped


def truncate_text(text: str) -> str:
    if len(text) > INPUT_TEXT_LIMIT:
        return text[: INPUT_TEXT_LIMIT - len(TRUNCATED_SUFFIX)] + TRUNCATED_SUFFIX
    return text


def _subset_from_name(path: Path, benchmark_name: str) -> str:
    return path.stem[len(benchmark_name) + 1 :]


def _load_predictions(path: Path) -> dict[int, dict[str, Any]]:
    result: dict[int, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            output = record.get("model_output") or {}
            usage = output.get("usage") or {}
            perf = output.get("perf_metrics") or {}
            latency = perf.get("latency")
            if latency is None:
                latency = output.get("time")
            result[int(record["index"])] = {
                "input_tokens": usage.get("input_tokens"),
                "output_tokens": usage.get("output_tokens"),
                "latency_seconds": float(latency) if latency is not None else None,
            }
    return result


def iter_sample_results(work_dir: Path, benchmark_name: str) -> Iterator[dict[str, Any]]:
    # 逐条读取 reviews，并用 predictions 补充 token 与耗时信息
    for review_path in sorted(work_dir.glob(f"reviews/*/{benchmark_name}_*.jsonl")):
        subset = _subset_from_name(review_path, benchmark_name)
        prediction_path = review_path.parent.parent.parent / "predictions" / review_path.parent.name / review_path.name
        predictions = _load_predictions(prediction_path) if prediction_path.is_file() else {}
        with review_path.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                sample_score = record.get("sample_score") or {}
                score = sample_score.get("score") or {}
                values = score.get("value") or {}
                main_name = score.get("main_score_name")
                main_value = values.get(main_name) if main_name else None
                if main_value is None and values:
                    main_value = next(iter(values.values()))
                index = int(record["index"])
                extra = predictions.get(index, {})
                yield {
                    "subset": subset or "default",
                    "sample_index": index,
                    "input_text": truncate_text(_last_user_text(record.get("messages") or [])),
                    "target": record.get("target"),
                    "prediction": score.get("prediction"),
                    "extracted_prediction": score.get("extracted_prediction"),
                    "score": float(main_value) if main_value is not None else None,
                    "metric_values": {key: value for key, value in values.items() if isinstance(value, int | float)},
                    "status": str(score.get("status") or "success"),
                    "input_tokens": extra.get("input_tokens"),
                    "output_tokens": extra.get("output_tokens"),
                    "latency_seconds": extra.get("latency_seconds"),
                }
