import os
import shutil
import time
from pathlib import Path

from evalscripts.dataset_import_runner import (
    SNAPSHOT_FIXUPS,
    SnapshotDownloadMonitor,
    apply_snapshot_fixup,
    format_size,
    snapshot_file_patterns,
    trim_snapshot_readme,
)
from evalscripts.evaluation_config import build_dataset_args
from evalscripts.inspection import inspect_snapshot

ALL = ["release_latest", "v5", "v6", "v5_v6"]
ARTIFACTS = Path(__file__).resolve().parent.parent / ".artifacts" / "test_import_patterns"

README = """---
license: cc
dataset_info:
- config_name: release_latest
  splits:
  - name: test
    num_examples: 1055
- config_name: v6
  splits:
  - name: test
    num_examples: 175
configs:
- config_name: release_latest
  data_files:
  - split: test
    path: release_latest/test-*
- config_name: v6
  data_files:
  - split: test
    path: v6/test-*
---
# LiveCodeBench

说明正文保持不变。
"""


def test_trim_snapshot_readme_keeps_only_selected_configs() -> None:
    root = ARTIFACTS / "snapshot"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    (root / "README.md").write_text(README, encoding="utf-8")
    assert trim_snapshot_readme(root, ["v6"]) == 2
    trimmed = (root / "README.md").read_text(encoding="utf-8")
    assert "release_latest" not in trimmed
    assert "path: v6/test-*" in trimmed
    assert "num_examples: 175" in trimmed
    assert trimmed.endswith("# LiveCodeBench\n\n说明正文保持不变。\n")
    # 已经只剩选中配置时不再改动；没有 README 或没有 front matter 时直接返回 0
    assert trim_snapshot_readme(root, ["v6"]) == 0
    (root / "README.md").write_text("# 无 front matter\n", encoding="utf-8")
    assert trim_snapshot_readme(root, ["v6"]) == 0
    assert trim_snapshot_readme(root / "missing", ["v6"]) == 0


def test_snapshot_file_patterns_only_when_subsets_are_restricted() -> None:
    # 选了全部或没有选择时下载整个仓库；只选部分时只下载对应目录与根部说明文件
    assert snapshot_file_patterns([], ALL) is None
    assert snapshot_file_patterns(ALL, ALL) is None
    assert snapshot_file_patterns(["default"], ["default"]) is None
    patterns = snapshot_file_patterns(["v6"], ALL)
    assert patterns[0] == "v6/*"
    assert "*.json" in patterns and "*.md" in patterns
    assert snapshot_file_patterns(["v5", "v6"], ALL)[:2] == ["v5/*", "v6/*"]


def test_apply_snapshot_fixup_declares_configs_and_keeps_body() -> None:
    root = ARTIFACTS / "fixup"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    (root / "README.md").write_text("# AlpacaEval\n", encoding="utf-8")
    assert apply_snapshot_fixup("aime26", root) == []
    assert apply_snapshot_fixup("alpaca_eval", root) == ["alpaca_eval_gpt4_baseline"]
    text = (root / "README.md").read_text(encoding="utf-8")
    assert text.startswith("---\nconfigs:\n")
    assert "config_name: alpaca_eval_gpt4_baseline" in text
    assert "path: alpaca_eval_gpt4_baseline.json" in text
    assert text.endswith("---\n# AlpacaEval\n")


def test_alpaca_eval_snapshot_loads_after_fixup() -> None:
    # 真实下载 alpaca_eval 的基线文件，整理 README 后用 evalscope adapter 加载出 805 条
    for name in ("all_proxy", "http_proxy", "https_proxy", "ALL_PROXY", "HTTP_PROXY", "HTTPS_PROXY"):
        os.environ.pop(name, None)
    from evalscope.api.dataset import download_dataset_snapshot

    fixup = SNAPSHOT_FIXUPS["alpaca_eval"]
    cache = ARTIFACTS / "alpaca"
    if cache.exists():
        shutil.rmtree(cache)
    root = Path(
        download_dataset_snapshot(
            "AI-ModelScope/alpaca_eval",
            data_source="modelscope",
            cache_dir=str(cache),
            allow_file_pattern=list(fixup.allow_file_pattern),
        )
    )
    assert (root / "alpaca_eval_gpt4_baseline.json").is_file()
    assert not (root / "alpaca_eval_all_outputs.json").exists()
    apply_snapshot_fixup("alpaca_eval", root)
    info = inspect_snapshot("alpaca_eval", root, cache / "cache", "eval", ["alpaca_eval_gpt4_baseline"], None)
    assert info["sample_count"] == 805
    assert info["split_counts"] == [{"split": "alpaca_eval_gpt4_baseline/eval", "sample_count": 805}]
    assert info["sample_preview"][0]["input"]


def test_dataset_args_carry_selected_subsets() -> None:
    args = build_dataset_args("live_code_bench", Path("/snap"), {}, {"start_date": "2025-01-01"}, ["v6"])
    assert args["live_code_bench"]["subset_list"] == ["v6"]
    assert args["live_code_bench"]["extra_params"] == {"start_date": "2025-01-01"}
    assert "subset_list" not in build_dataset_args("aime26", Path("/snap"), {}, None, [])["aime26"]


def test_format_size_picks_readable_unit() -> None:
    assert format_size(150 * 1024) == "150 KB"
    assert format_size(5 * 1024 * 1024 + 300 * 1024) == "5.3 MB"
    assert format_size(2.5 * 1024 * 1024 * 1024) == "2.50 GB"


class RecordingCallback:
    # 记录监控线程上报的日志与进度，验证内容与顺序
    def __init__(self) -> None:
        self.logs: list[str] = []
        self.progresses: list[tuple[int, int | None, str | None]] = []

    def log(self, level: str, message: str, stage: str | None = None, source: str | None = None) -> None:
        self.logs.append(message)

    def progress(self, stage: str, processed: int, total: int | None = None, unit: str | None = None) -> None:
        self.progresses.append((processed, total, unit))


def test_snapshot_download_monitor_reports_growing_cache() -> None:
    root = ARTIFACTS / "monitor"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    (root / "a.bin").write_bytes(b"x" * (200 * 1024))
    callback = RecordingCallback()
    monitor = SnapshotDownloadMonitor(callback, root, interval_seconds=0.05)
    monitor.start()
    (root / "sub").mkdir()
    (root / "sub" / "b.bin").write_bytes(b"y" * (900 * 1024))
    time.sleep(0.2)
    monitor.stop()
    assert len(callback.logs) >= 2
    assert "2 个文件" in callback.logs[-1]
    assert "1.1 MB" in callback.logs[-1]
    assert "速度" in callback.logs[-1]
    processed_values = [item[0] for item in callback.progresses]
    assert processed_values == sorted(processed_values)
    assert callback.progresses[-1] == (1, None, "MB")
