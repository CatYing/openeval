import json
import logging
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evalscripts.callback import CallbackClient
from evalscripts.evaluation_config import build_task_config, should_rerun_review
from evalscripts.evaluation_outputs import (
    drop_broken_jsonl_lines,
    iter_sample_results,
    load_report,
    locate_artifacts,
    summarize_report,
)
from evalscripts.log_bridge import CallbackLogHandler, attach_to_evalscope
from evalscripts.storage import ObjectStore

logger = logging.getLogger("evaluation-runner")

PROGRESS_POLL_SECONDS = 5.0
CHECKPOINT_INTERVAL_SECONDS = 300.0
SAMPLE_BATCH_SIZE = 200
EVENT_BATCH_SIZE = 500


@dataclass(frozen=True)
class RunnerEnv:
    attempt_id: str
    callback_base_url: str
    callback_token: str
    work_dir: Path
    api_key: str
    extra_headers: dict[str, str]

    @classmethod
    def from_environ(cls) -> "RunnerEnv":
        return cls(
            attempt_id=os.environ["ATTEMPT_ID"],
            callback_base_url=os.environ["CALLBACK_BASE_URL"],
            callback_token=os.environ["CALLBACK_TOKEN"],
            work_dir=Path(os.environ["WORK_DIR"]),
            api_key=os.environ["EVAL_API_KEY"],
            extra_headers=json.loads(os.environ["EVAL_EXTRA_HEADERS"]),
        )


class NoSuccessfulSamples(RuntimeError):
    pass


class Stages:
    def __init__(self, callback: CallbackClient) -> None:
        self._callback = callback
        self.current = "preparing"
        self.uploaded = False

    def enter(self, stage: str, message: str, total: int | None = None) -> None:
        self.current = stage
        self._callback.progress(stage, 0, total)
        self._callback.log("info", message, stage, "runner")

    def log(self, message: str, level: str = "info") -> None:
        self._callback.log(level, message, self.current, "runner")


class EvaluationThread(threading.Thread):
    def __init__(self, task_config: Any) -> None:
        super().__init__(name="evalscope-run", daemon=True)
        self._task_config = task_config
        self.result: dict[str, Any] | None = None
        self.error: BaseException | None = None

    def run(self) -> None:
        from evalscope.run import run_task

        try:
            self.result = run_task(self._task_config)
        except BaseException as exc:  # noqa: BLE001  # 主线程会重新抛出
            self.error = exc


def _evaluate(
    task_config: Any,
    run_dir: Path,
    callback: CallbackClient,
    handler: CallbackLogHandler,
    checkpoint: Callable[[tuple[int, int | None] | None], None] | None = None,
) -> BaseException | None:
    # 在线程里执行 evalscope，主线程定期上报进度、转发日志并按间隔保存检查点；返回评估抛出的异常
    worker = EvaluationThread(task_config)
    worker.start()
    last_progress: tuple[int, int | None] | None = None
    last_checkpoint = time.monotonic()
    while worker.is_alive():
        worker.join(PROGRESS_POLL_SECONDS)
        progress = _read_progress(run_dir)
        if progress is not None:
            current = (int(progress["processed_count"]), progress.get("total_count"))
            if current != last_progress:
                callback.progress("evaluating", current[0], current[1])
                last_progress = current
        _flush_logs(callback, handler)
        if (
            checkpoint is not None
            and worker.is_alive()
            and time.monotonic() - last_checkpoint >= CHECKPOINT_INTERVAL_SECONDS
        ):
            checkpoint(last_progress)
            last_checkpoint = time.monotonic()
    _flush_logs(callback, handler)
    return worker.error


def _read_progress(work_dir: Path) -> dict[str, Any] | None:
    path = work_dir / "progress.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _flush_logs(callback: CallbackClient, handler: CallbackLogHandler) -> None:
    events = handler.drain()
    for start in range(0, len(events), EVENT_BATCH_SIZE):
        callback.post_events(events[start : start + EVENT_BATCH_SIZE])


def run_evaluation(env: RunnerEnv, callback: CallbackClient, stages: Stages) -> tuple[Path, str, bool]:
    # 返回 (work_dir, storage_prefix, 是否续跑)
    stages.enter("preparing", "读取评估任务输入")
    task_input = callback.fetch_input()
    benchmark_name = task_input["run"]["benchmark_name"]
    output_prefix = task_input["output"]["storage_prefix"]
    store = ObjectStore.from_environ(task_input["output"]["bucket"])
    snapshot_dir = env.work_dir / "snapshot"
    run_dir = env.work_dir / "run"
    run_dir.mkdir(parents=True, exist_ok=True)

    stages.log(f"下载数据集快照 {task_input['dataset']['snapshot_prefix']}")
    files = store.download_prefix(task_input["dataset"]["snapshot_prefix"], snapshot_dir)
    stages.log(f"快照共 {len(files)} 个文件")
    resume = False
    if task_input.get("resume_from"):
        cached = store.download_prefix(f"{task_input['resume_from']['storage_prefix']}work/", run_dir)
        resume = True
        stages.log(f"已下载上一次 attempt 的 {len(cached)} 个缓存文件，将从缓存续跑")
        dropped = drop_broken_jsonl_lines(run_dir)
        if dropped:
            stages.log(f"缓存里有 {dropped} 行写到一半的记录，已丢弃，对应样本会重新评估", level="warning")

    import evalscope  # noqa: F401  # 触发 benchmark 注册
    from evalscope.version import __version__ as evalscope_version

    task_config = build_task_config(
        task_input, env.api_key, env.extra_headers, snapshot_dir, run_dir, resume, os.environ
    )
    generation_text = json.dumps(_public_generation(task_config), ensure_ascii=False)
    stages.log(
        f"evalscope {evalscope_version}，benchmark {benchmark_name}，模型 {task_config.model}，"
        f"并发 {task_config.eval_batch_size}，generation_config {generation_text}"
    )
    if task_input.get("judge"):
        judges = ", ".join(model["model_id"] for model in task_input["judge"]["models"])
        stages.log(f"裁判模型 {judges}，策略 {task_input['judge']['strategy']}")
    if task_input.get("sandbox"):
        stages.log(f"沙箱服务 {task_input['sandbox']['manager_config']['base_url']}")
    if task_input["run"].get("extra_params"):
        stages.log(f"extra_params {json.dumps(task_input['run']['extra_params'], ensure_ascii=False)}")

    stages.enter("evaluating", "开始执行 evalscope 评估", total=task_input["run"].get("sample_total"))
    handler = CallbackLogHandler("evalscope", lambda: stages.current)
    attach_to_evalscope(handler)

    def checkpoint(progress: tuple[int, int | None] | None) -> None:
        # 定期把已有输出上传到本 attempt 的前缀，并告诉后端有可续跑的产物；Job 被强杀时进度不会丢
        uploaded = store.upload_directory(run_dir, f"{output_prefix}work/")
        stages.uploaded = True
        processed, total = progress if progress is not None else (0, task_input["run"].get("sample_total"))
        callback.progress("evaluating", processed, total, artifacts_uploaded=True)
        stages.log(f"已保存检查点：{len(uploaded)} 个文件，进度 {processed} / {total if total is not None else '—'}")

    error = _evaluate(task_config, run_dir, callback, handler, checkpoint)
    if error is not None and should_rerun_review(error, resume, task_config):
        stages.log("上一次 attempt 的配置指纹与本次不同（例如并发数变化），复用已有预测并重新判分", level="warning")
        task_config.rerun_review = True
        error = _evaluate(task_config, run_dir, callback, handler, checkpoint)
    if error is not None:
        raise error
    progress = _read_progress(run_dir)
    if progress is not None:
        callback.progress("evaluating", int(progress["processed_count"]), progress.get("total_count"))

    stages.enter("uploading", f"上传评估输出到 {output_prefix}work/")
    uploaded = store.upload_directory(run_dir, f"{output_prefix}work/")
    stages.uploaded = True
    stages.log(f"已上传 {len(uploaded)} 个文件")

    stages.enter("publishing", "解析报告并上报结果")
    artifacts = locate_artifacts(run_dir, benchmark_name)
    report = load_report(artifacts["report"])
    summary = summarize_report(report)
    execution = summary["execution_summary"]
    if execution["succeeded"] == 0:
        raise NoSuccessfulSamples(f"全部 {execution['requested']} 个样本的模型请求都失败，没有可用结果")
    batch: list[dict[str, Any]] = []
    sent = 0
    for item in iter_sample_results(run_dir, benchmark_name):
        batch.append(item)
        if len(batch) >= SAMPLE_BATCH_SIZE:
            sent += callback.post_samples(batch)
            batch = []
    if batch:
        sent += callback.post_samples(batch)
    stages.log(f"已上报 {sent} 条样本结果")
    artifact_list = [
        {
            "kind": kind,
            "key": f"{output_prefix}work/{path.relative_to(run_dir).as_posix()}",
            "size_bytes": path.stat().st_size,
        }
        for kind, path in artifacts.items()
    ]
    summary.update({"artifacts": artifact_list, "evalscope_version": evalscope_version})
    callback.completion_succeeded(summary)
    return run_dir, output_prefix, resume


def _public_generation(task_config: Any) -> dict[str, Any]:
    config = task_config.generation_config.model_dump(exclude_none=True)
    config.pop("extra_headers", None)
    return config


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    env = RunnerEnv.from_environ()
    env.work_dir.mkdir(parents=True, exist_ok=True)
    callback = CallbackClient(
        env.callback_base_url, f"/internal/v1/evaluation-attempts/{env.attempt_id}", env.callback_token
    )
    stages = Stages(callback)
    try:
        run_evaluation(env, callback, stages)
    except Exception as exc:
        # 先尽量上传已有输出供续跑，再把失败上报给后端，最后让进程以非零状态退出
        message = f"{type(exc).__name__}: {exc}"
        logger.exception("评估失败")
        callback.log("error", message, stages.current, "runner")
        # 即使已有检查点也再上传一次，把最后一次检查点之后的输出补上
        uploaded = _upload_partial_outputs(env, callback, stages) or stages.uploaded
        code = "no_successful_samples" if isinstance(exc, NoSuccessfulSamples) else f"{stages.current}_failed"
        callback.completion_failed(code, message[:2000], artifacts_uploaded=uploaded)
        raise
    finally:
        callback.close()
    logger.info("评估完成")


def _upload_partial_outputs(env: RunnerEnv, callback: CallbackClient, stages: Stages) -> bool:
    run_dir = env.work_dir / "run"
    if stages.current not in ("evaluating", "uploading") or not (run_dir / "predictions").is_dir():
        return False
    task_input = callback.fetch_input()
    store = ObjectStore.from_environ(task_input["output"]["bucket"])
    uploaded = store.upload_directory(run_dir, f"{task_input['output']['storage_prefix']}work/")
    callback.log("info", f"失败前已上传 {len(uploaded)} 个输出文件，重试时可续跑", stages.current, "runner")
    return True
