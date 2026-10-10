from collections.abc import Mapping
from pathlib import Path
from typing import Any

GENERATION_KEYS = ("temperature", "max_tokens", "top_p", "seed", "timeout", "reasoning_effort", "extra_body")
DATASET_OVERRIDE_KEYS = ("few_shot_num", "system_prompt", "prompt_template")


def merge_generation_config(
    task_generation: dict[str, Any],
    run_overrides: dict[str, Any],
    extra_headers: dict[str, str],
) -> dict[str, Any]:
    # 优先级：评估集覆盖 > 任务公共；推理固定使用流式输出
    merged: dict[str, Any] = {}
    for source in (task_generation, run_overrides.get("generation") or {}):
        for key in GENERATION_KEYS:
            if source.get(key) is not None:
                merged[key] = source[key]
    merged["stream"] = True
    if extra_headers:
        merged["extra_headers"] = dict(extra_headers)
    return merged


def build_dataset_args(
    benchmark_name: str,
    snapshot_dir: Path,
    run_overrides: dict[str, Any],
    extra_params: dict[str, Any] | None = None,
    subset_list: list[str] | None = None,
) -> dict[str, Any]:
    args: dict[str, Any] = {"local_path": str(snapshot_dir)}
    # 只评估引入时选定的 subset；LiveCodeBench 这类 subset 互相重叠的 benchmark 不能评全部
    if subset_list:
        args["subset_list"] = list(subset_list)
    for key in DATASET_OVERRIDE_KEYS:
        if run_overrides.get(key) is not None:
            args[key] = run_overrides[key]
    if extra_params:
        args["extra_params"] = dict(extra_params)
    return {benchmark_name: args}


def build_judge_config(judge: dict[str, Any], env: Mapping[str, str]) -> dict[str, Any]:
    # 裁判模型的 api_key 从输入指定的环境变量读取，不出现在输入 JSON 里
    models = []
    for model in judge["models"]:
        entry: dict[str, Any] = {
            "judge_id": model["judge_id"],
            "model_id": model["model_id"],
            "api_url": model["api_url"],
            "api_key": env[model["api_key_env"]],
            "eval_type": model.get("eval_type") or "openai_api",
            "model_args": dict(model.get("model_args") or {}),
            "generation_config": dict(model.get("generation_config") or {}),
        }
        models.append(entry)
    return {
        "strategy": judge["strategy"],
        "models": models,
        "repeats": judge.get("repeats", 1),
        "position_swap": judge.get("position_swap", "auto"),
        "aggregation": judge.get("aggregation", "mean"),
        "min_valid_judges": judge.get("min_valid_judges", 1),
    }


def build_sandbox_config(sandbox: dict[str, Any], env: Mapping[str, str]) -> dict[str, Any]:
    manager = sandbox["manager_config"]
    manager_config: dict[str, Any] = {"base_url": manager["base_url"], "timeout": manager.get("timeout", 600)}
    api_key = env.get(manager["api_key_env"], "")
    if api_key and api_key != "EMPTY":
        manager_config["api_key"] = api_key
    config: dict[str, Any] = {
        "enabled": True,
        "engine": sandbox.get("engine") or "docker",
        "manager_config": manager_config,
        "default_config": dict(sandbox.get("default_config") or {}),
    }
    if sandbox.get("pool_size") is not None:
        config["pool_size"] = sandbox["pool_size"]
    return config


def build_task_config_kwargs(
    task_input: dict[str, Any],
    api_key: str,
    extra_headers: dict[str, str],
    snapshot_dir: Path,
    work_dir: Path,
    resume: bool,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    # 生成 TaskConfig 的参数；续跑时各字段必须与上一次完全一致，因此这里是纯函数
    env = env if env is not None else {}
    task = task_input["task"]
    run = task_input["run"]
    overrides = run.get("overrides") or {}
    kwargs: dict[str, Any] = {
        "model": task["model_id"],
        "api_url": task["base_url"],
        "api_key": api_key,
        "eval_type": "openai_api",
        "datasets": [run["benchmark_name"]],
        "dataset_args": build_dataset_args(
            run["benchmark_name"], snapshot_dir, overrides, run.get("extra_params"), run.get("subset_list")
        ),
        "generation_config": merge_generation_config(task.get("generation_config") or {}, overrides, extra_headers),
        "eval_batch_size": overrides.get("eval_batch_size") or task["eval_batch_size"],
        "work_dir": str(work_dir),
        "no_timestamp": True,
        "enable_progress_tracker": True,
        "ignore_errors": True,
        "collect_perf": True,
        "analysis_report": False,
        "seed": 42,
        "judge": build_judge_config(task_input["judge"], env) if task_input.get("judge") else {"strategy": "auto"},
    }
    if task_input.get("sandbox"):
        kwargs["sandbox"] = build_sandbox_config(task_input["sandbox"], env)
    if resume:
        kwargs["use_cache"] = str(work_dir)
    return kwargs


IDENTITY_MISMATCH = "Cached evaluation identity does not match"


def should_rerun_review(error: BaseException, resume: bool, task_config: Any) -> bool:
    # evalscope 把并发数等运行参数算进缓存指纹；续跑时参数变了，就按它的规定改用 rerun_review 复用预测、重新判分
    return resume and not task_config.rerun_review and isinstance(error, ValueError) and IDENTITY_MISMATCH in str(error)


def build_task_config(
    task_input: dict[str, Any],
    api_key: str,
    extra_headers: dict[str, str],
    snapshot_dir: Path,
    work_dir: Path,
    resume: bool,
    env: Mapping[str, str] | None = None,
):
    import evalscope  # noqa: F401  # 触发 benchmark 注册
    from evalscope.config import TaskConfig

    return TaskConfig(
        **build_task_config_kwargs(task_input, api_key, extra_headers, snapshot_dir, work_dir, resume, env)
    )
