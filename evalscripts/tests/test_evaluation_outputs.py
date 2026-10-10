import os
import shutil
from pathlib import Path

import pytest

from evalscripts.evaluation_config import build_task_config, should_rerun_review
from evalscripts.evaluation_outputs import (
    INPUT_TEXT_LIMIT,
    drop_broken_jsonl_lines,
    iter_sample_results,
    load_report,
    locate_artifacts,
    summarize_report,
    truncate_text,
)
from tests.credentials import load_model_credentials

ARTIFACTS = Path(__file__).resolve().parent.parent / ".artifacts" / "test_evaluation_outputs"


def test_drop_broken_jsonl_lines_keeps_complete_records() -> None:
    # 检查点上传可能截到写了一半的行，续跑前要把它丢掉，完整的行原样保留
    work_dir = ARTIFACTS / "broken-cache"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    predictions = work_dir / "predictions" / "model" / "aime26_default.jsonl"
    reviews = work_dir / "reviews" / "model" / "aime26_default.jsonl"
    predictions.parent.mkdir(parents=True)
    reviews.parent.mkdir(parents=True)
    predictions.write_text('{"index": 0, "ok": true}\n{"index": 1, "ok": tr', encoding="utf-8")
    reviews.write_text('{"index": 0}\n\n{"index": 1}\n', encoding="utf-8")
    assert drop_broken_jsonl_lines(work_dir) == 1
    assert predictions.read_text(encoding="utf-8") == '{"index": 0, "ok": true}\n'
    assert reviews.read_text(encoding="utf-8") == '{"index": 0}\n\n{"index": 1}\n'
    assert drop_broken_jsonl_lines(work_dir) == 0


def test_truncate_text_keeps_within_backend_limit() -> None:
    # 后端 input_text 上限 4000 字符，截断后连同提示一起不能超过该长度（ARC-AGI-2 的题面曾因此上报失败）
    assert truncate_text("短文本") == "短文本"
    exact = "x" * INPUT_TEXT_LIMIT
    assert truncate_text(exact) == exact
    longer = truncate_text("y" * (INPUT_TEXT_LIMIT + 500))
    assert len(longer) == INPUT_TEXT_LIMIT
    assert longer.endswith("…（已截断）")


def test_real_evaluation_outputs_are_parsed() -> None:
    # 用 to_test 里的真实模型接口对 aime26 的两条样本做评估，再解析 evalscope 的输出
    credentials = load_model_credentials()
    os.environ["MODELSCOPE_CACHE"] = str(ARTIFACTS / "modelscope")
    # 本机终端的 SOCKS 代理变量会让 openai 客户端报错，Job 内没有这些变量
    for name in ("all_proxy", "http_proxy", "https_proxy", "ALL_PROXY", "HTTP_PROXY", "HTTPS_PROXY"):
        os.environ.pop(name, None)
    from evalscope.api.dataset import download_dataset_snapshot

    snapshot_dir = Path(
        download_dataset_snapshot("evalscope/aime26", data_source="modelscope", cache_dir=str(ARTIFACTS / "snapshot"))
    )
    run_dir = ARTIFACTS / "run"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    task_input = {
        "task": {
            "model_id": credentials.model_id,
            "base_url": credentials.base_url,
            "generation_config": {"temperature": 0.0, "max_tokens": 2048, "timeout": 600},
            "eval_batch_size": 2,
        },
        "run": {"benchmark_name": "aime26", "eval_split": "test", "overrides": {}},
    }
    task_config = build_task_config(task_input, credentials.api_key, {}, snapshot_dir, run_dir, resume=False)
    task_config.limit = 2
    from evalscope.run import run_task

    results = run_task(task_config)
    assert "aime26" in results

    artifacts = locate_artifacts(run_dir, "aime26")
    assert {"report", "predictions", "reviews", "log", "config"} <= set(artifacts)
    assert (run_dir / "progress.json").is_file()

    report = load_report(artifacts["report"])
    summary = summarize_report(report)
    assert summary["primary_metric"] == "accuracy"
    assert summary["sample_total"] == 2
    assert summary["execution_summary"]["requested"] == 2
    assert summary["score"] is None or 0 <= summary["score"] <= 100
    assert summary["report"]["schema_version"] == 2
    assert summary["metrics"]

    samples = list(iter_sample_results(run_dir, "aime26"))
    assert len(samples) == summary["execution_summary"]["succeeded"]
    for sample in samples:
        assert sample["subset"] == "default"
        assert sample["input_text"]
        assert sample["status"]
        assert isinstance(sample["metric_values"], dict)
        assert sample["input_tokens"] is None or sample["input_tokens"] > 0

    # 换一个并发数续跑：evalscope 会拒绝复用缓存，按它的规定改用 rerun_review 后复用预测、重新判分
    task_input["task"]["eval_batch_size"] = 1
    resumed = build_task_config(task_input, credentials.api_key, {}, snapshot_dir, run_dir, resume=True)
    resumed.limit = 2
    predictions_before = artifacts["predictions"].read_text(encoding="utf-8")
    with pytest.raises(ValueError) as failure:
        run_task(resumed)
    assert should_rerun_review(failure.value, True, resumed) is True
    assert should_rerun_review(failure.value, False, resumed) is False
    resumed.rerun_review = True
    assert should_rerun_review(failure.value, True, resumed) is False
    results = run_task(resumed)
    assert "aime26" in results
    assert artifacts["predictions"].read_text(encoding="utf-8") == predictions_before
    assert summarize_report(load_report(artifacts["report"]))["execution_summary"]["requested"] == 2
