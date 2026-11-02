import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from evalscripts.callback import CallbackClient
from evalscripts.inspection import inspect_snapshot
from evalscripts.manifest import build_manifest, content_sha256, scan_snapshot
from evalscripts.storage import ObjectStore

logger = logging.getLogger("dataset-import-runner")


@dataclass(frozen=True)
class RunnerEnv:
    import_id: str
    callback_base_url: str
    callback_token: str
    work_dir: Path
    s3_endpoint_url: str
    s3_access_key_id: str
    s3_secret_access_key: str
    s3_region: str

    @classmethod
    def from_environ(cls) -> "RunnerEnv":
        return cls(
            import_id=os.environ["IMPORT_ID"],
            callback_base_url=os.environ["CALLBACK_BASE_URL"],
            callback_token=os.environ["CALLBACK_TOKEN"],
            work_dir=Path(os.environ["WORK_DIR"]),
            s3_endpoint_url=os.environ["S3_ENDPOINT_URL"],
            s3_access_key_id=os.environ["S3_ACCESS_KEY_ID"],
            s3_secret_access_key=os.environ["S3_SECRET_ACCESS_KEY"],
            s3_region=os.environ["S3_REGION"],
        )


class StageTracker:
    def __init__(self, callback: CallbackClient) -> None:
        self._callback = callback
        self.current = "resolving_source"

    def enter(self, stage: str, message: str, total: int | None = None, unit: str | None = None) -> None:
        self.current = stage
        self._callback.progress(stage, 0, total, unit)
        self._callback.log("info", message, stage)

    def log(self, message: str, level: str = "info") -> None:
        self._callback.log(level, message, self.current)

    def progress(self, processed: int, total: int | None = None, unit: str | None = None) -> None:
        self._callback.progress(self.current, processed, total, unit)


SNAPSHOT_COMMON_PATTERNS = ["*.json", "*.jsonl", "*.md", "*.txt", "*.yaml", "*.yml", "*.py"]


def format_size(size_bytes: float) -> str:
    if size_bytes >= 1024 * 1024 * 1024:
        return f"{size_bytes / 1024 / 1024 / 1024:.2f} GB"
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / 1024 / 1024:.1f} MB"
    return f"{size_bytes / 1024:.0f} KB"


class SnapshotDownloadMonitor:
    # 下载库只在终端打印进度条，UI 日志看不到；改为定期扫描快照缓存目录，
    # 把已下载文件数、字节数与速度上报到引入日志
    def __init__(self, callback: CallbackClient, cache_dir: Path, interval_seconds: float = 30.0) -> None:
        self._callback = callback
        self._cache_dir = cache_dir
        self._interval = interval_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_bytes = 0
        self._last_time = 0.0

    def start(self) -> None:
        # 先记录起始规模，让第一次上报就能算出速度
        self._last_bytes = self._scan()[1]
        self._last_time = time.monotonic()
        self._thread = threading.Thread(target=self._run, name="snapshot-download-monitor", daemon=True)
        self._thread.start()

    def _scan(self) -> tuple[int, int]:
        # 含下载库的临时文件，正在写入的字节也计入下载量
        file_count = 0
        total_bytes = 0
        for path in self._cache_dir.rglob("*"):
            if path.is_file():
                file_count += 1
                total_bytes += path.stat().st_size
        return file_count, total_bytes

    def _run(self) -> None:
        while not self._stop.wait(self._interval):
            file_count, total_bytes = self._scan()
            now = time.monotonic()
            speed = (total_bytes - self._last_bytes) / max(now - self._last_time, 1e-6)
            message = f"下载中：已下载 {file_count} 个文件、{format_size(total_bytes)}，速度 {format_size(speed)}/s"
            self._callback.log("info", message, "downloading")
            # 上报整数 MB；字节数超过数据库整型上限的快照会溢出
            self._callback.progress("downloading", round(total_bytes / 1024 / 1024), None, "MB")
            self._last_bytes = total_bytes
            self._last_time = now

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None


@dataclass(frozen=True)
class SnapshotFixup:
    # 只下载这些文件，并在 README 里声明 config 与数据文件、split 的对应关系
    allow_file_pattern: tuple[str, ...]
    configs: tuple[dict, ...]


# 脚本型数据集仓库没有 configs 声明，datasets 库读本地目录时找不到 subset；按 benchmark 补上声明
SNAPSHOT_FIXUPS: dict[str, SnapshotFixup] = {
    "alpaca_eval": SnapshotFixup(
        allow_file_pattern=("alpaca_eval_gpt4_baseline.json", "README.md"),
        configs=(
            {
                "config_name": "alpaca_eval_gpt4_baseline",
                "data_files": [{"split": "eval", "path": "alpaca_eval_gpt4_baseline.json"}],
            },
        ),
    ),
}


def apply_snapshot_fixup(benchmark_name: str, snapshot_root: Path) -> list[str]:
    # 把 README 的 front matter 换成显式的 configs 声明，正文保留；返回声明的 config 名
    import yaml

    fixup = SNAPSHOT_FIXUPS.get(benchmark_name)
    if fixup is None:
        return []
    readme = snapshot_root / "README.md"
    body = ""
    if readme.is_file():
        text = readme.read_text(encoding="utf-8")
        if text.startswith("---") and text.find("\n---", 3) >= 0:
            body = text[text.find("\n---", 3) + len("\n---") :]
        else:
            body = f"\n{text}"
    front = yaml.safe_dump({"configs": [dict(item) for item in fixup.configs]}, allow_unicode=True, sort_keys=False)
    readme.write_text(f"---\n{front}---{body}", encoding="utf-8")
    return [item["config_name"] for item in fixup.configs]


def snapshot_file_patterns(subset_list: list[str], available: list[str]) -> list[str] | None:
    # 只选了部分 subset 时，只下载对应子目录（parquet 仓库按 subset 分目录）与仓库根部的说明文件
    if not subset_list or not available or set(subset_list) >= set(available):
        return None
    return [f"{subset}/*" for subset in subset_list] + SNAPSHOT_COMMON_PATTERNS


def trim_snapshot_readme(snapshot_root: Path, subset_list: list[str]) -> int:
    # datasets 库会解析 README 里全部 configs 的数据文件，未下载的 subset 会导致加载失败；只保留选中的 subset
    import yaml

    readme = snapshot_root / "README.md"
    if not readme.is_file():
        return 0
    text = readme.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return 0
    end = text.find("\n---", 3)
    if end < 0:
        return 0
    front = yaml.safe_load(text[3:end]) or {}
    removed = 0
    for key in ("configs", "dataset_info"):
        entries = front.get(key)
        if not isinstance(entries, list):
            continue
        kept = [item for item in entries if not isinstance(item, dict) or item.get("config_name") in subset_list]
        removed += len(entries) - len(kept)
        front[key] = kept
    if removed:
        body = text[end + len("\n---") :]
        readme.write_text(
            f"---\n{yaml.safe_dump(front, allow_unicode=True, sort_keys=False)}---{body}", encoding="utf-8"
        )
    return removed


def run_import(env: RunnerEnv, callback: CallbackClient, stages: StageTracker) -> None:
    stages.enter("resolving_source", "读取引入任务输入")
    task_input = callback.fetch_input()
    benchmark_name = task_input["benchmark_name"]
    source_dataset_id = task_input["source_dataset_id"]
    dataset_hub = task_input["dataset_hub"]
    eval_split = task_input["eval_split"]
    subset_list = task_input["subset_list"]
    bucket = task_input["output"]["bucket"]
    storage_prefix = task_input["output"]["storage_prefix"]

    import evalscope  # noqa: F401  # 触发 benchmark 注册
    from evalscope.api.dataset import download_dataset_snapshot
    from evalscope.api.registry import get_benchmark
    from evalscope.version import __version__ as evalscope_version

    adapter = get_benchmark(benchmark_name)
    stages.log(
        f"benchmark {benchmark_name}（{adapter.pretty_name}）来源 {dataset_hub}:{source_dataset_id}，"
        f"eval_split={eval_split}，evalscope {evalscope_version}"
    )

    stages.enter("downloading", f"从 {dataset_hub} 下载 {source_dataset_id} 的快照")
    fixup = SNAPSHOT_FIXUPS.get(benchmark_name)
    if fixup is not None:
        allow_patterns: list[str] | None = list(fixup.allow_file_pattern)
        stages.log(f"该 benchmark 的仓库需要整理，只下载：{', '.join(allow_patterns)}")
    else:
        allow_patterns = snapshot_file_patterns(subset_list, list(adapter.subset_list))
        if allow_patterns:
            stages.log(f"只下载选定 subset 的文件：{', '.join(subset_list)}")
    snapshot_cache_dir = env.work_dir / "snapshot"
    monitor = SnapshotDownloadMonitor(callback, snapshot_cache_dir)
    monitor.start()
    try:
        snapshot_root = Path(
            download_dataset_snapshot(
                source_dataset_id,
                data_source=dataset_hub,
                cache_dir=str(snapshot_cache_dir),
                allow_file_pattern=allow_patterns,
            )
        )
    finally:
        # 下载线程停掉之后再继续上报，保证事件序号始终单线程递增
        monitor.stop()
    stages.log(f"下载完成，目录 {snapshot_root}")
    if fixup is not None:
        declared = apply_snapshot_fixup(benchmark_name, snapshot_root)
        stages.log(f"已在 README 里声明 config：{', '.join(declared)}")
    elif allow_patterns:
        removed = trim_snapshot_readme(snapshot_root, subset_list)
        if removed:
            stages.log(f"README 里 {removed} 条未下载 subset 的配置已去掉，只保留 {', '.join(subset_list)}")

    stages.enter("validating", "用 evalscope adapter 从快照加载数据并统计样本")
    inspection = inspect_snapshot(
        benchmark_name,
        snapshot_root,
        env.work_dir / "cache",
        eval_split,
        subset_list,
        task_input.get("extra_params"),
    )
    stages.log(
        f"加载成功，共 {inspection['sample_count']} 个样本，{len(inspection['columns'])} 个字段，"
        f"预览 {len(inspection['sample_preview'])} 条"
    )
    # evalscope 加载本地目录时会删除快照里的 dataset_infos.json，因此在加载之后再扫描文件
    files = scan_snapshot(snapshot_root)
    total_size = sum(item.size_bytes for item in files)
    stages.log(f"快照共 {len(files)} 个文件，{total_size} 字节")

    stages.enter("uploading", f"上传快照到 {bucket}/{storage_prefix}snapshot/", total=len(files), unit="files")
    uploader = ObjectStore(env.s3_endpoint_url, env.s3_access_key_id, env.s3_secret_access_key, env.s3_region, bucket)
    report_every = max(1, len(files) // 20)
    for index, item in enumerate(files, start=1):
        uploader.upload_file(snapshot_root / item.path, f"{storage_prefix}snapshot/{item.path}")
        if index % report_every == 0 or index == len(files):
            stages.progress(index, len(files), "files")
    manifest_key = f"{storage_prefix}manifest.json"
    manifest = build_manifest(
        benchmark_name,
        source_dataset_id,
        dataset_hub,
        eval_split,
        storage_prefix,
        files,
        inspection,
        evalscope_version,
    )
    uploader.put_json(manifest_key, manifest)
    stages.log(f"manifest 已写入 {manifest_key}")

    stages.enter("publishing", "上报引入结果")
    callback.completion_succeeded(
        {
            "sample_count": inspection["sample_count"],
            "split_counts": inspection["split_counts"],
            "columns": inspection["columns"],
            "sample_preview": inspection["sample_preview"],
            "total_size_bytes": total_size,
            "file_count": len(files),
            "content_sha256": content_sha256(files),
            "evalscope_version": evalscope_version,
            "manifest_key": manifest_key,
        }
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    env = RunnerEnv.from_environ()
    env.work_dir.mkdir(parents=True, exist_ok=True)
    callback = CallbackClient(
        env.callback_base_url, f"/internal/v1/dataset-imports/{env.import_id}", env.callback_token
    )
    stages = StageTracker(callback)
    try:
        run_import(env, callback, stages)
    except Exception as exc:
        # 先把失败上报给后端，再让进程以非零状态退出
        message = f"{type(exc).__name__}: {exc}"
        logger.exception("引入任务失败")
        callback.log("error", message, stages.current)
        callback.completion_failed(f"{stages.current}_failed", message[:2000])
        raise
    finally:
        callback.close()
    logger.info("引入任务完成")
