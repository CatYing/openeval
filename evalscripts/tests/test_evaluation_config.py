from pathlib import Path

from evalscripts.evaluation_config import build_dataset_args, build_task_config_kwargs, merge_generation_config


def _task_input(overrides: dict | None = None) -> dict:
    return {
        "attempt_id": "a",
        "attempt_number": 1,
        "task": {
            "id": "t",
            "model_id": "deepseek-test",
            "base_url": "https://example.com/compatible-mode/v1",
            "generation_config": {"temperature": 0.3, "max_tokens": 4096, "extra_body": {"enable_thinking": False}},
            "eval_batch_size": 6,
        },
        "run": {"id": "r", "benchmark_name": "aime26", "eval_split": "test", "overrides": overrides or {}},
        "dataset": {"bucket": "b", "snapshot_prefix": "datasets/x/imports/y/snapshot/"},
        "output": {"bucket": "b", "storage_prefix": "evaluations/t/r/a/"},
        "resume_from": None,
    }


def test_merge_generation_config_prefers_run_overrides_and_forces_stream() -> None:
    merged = merge_generation_config(
        {"temperature": 0.3, "max_tokens": 4096, "top_p": None},
        {"generation": {"max_tokens": 2048, "seed": 7}},
        {"X-Workspace": "ws"},
    )
    assert merged == {
        "temperature": 0.3,
        "max_tokens": 2048,
        "seed": 7,
        "stream": True,
        "extra_headers": {"X-Workspace": "ws"},
    }
    assert merge_generation_config({}, {}, {}) == {"stream": True}


def test_build_dataset_args_only_includes_set_overrides() -> None:
    args = build_dataset_args("ifeval", Path("/work/snapshot"), {"few_shot_num": 0, "system_prompt": "Be brief."})
    assert args == {"ifeval": {"local_path": "/work/snapshot", "few_shot_num": 0, "system_prompt": "Be brief."}}
    assert build_dataset_args("aime26", Path("/s"), {}) == {"aime26": {"local_path": "/s"}}


def test_judge_sandbox_and_extra_params() -> None:
    task_input = _task_input()
    task_input["run"]["extra_params"] = {"start_date": "2025-01-01"}
    task_input["judge"] = {
        "strategy": "llm",
        "repeats": 2,
        "position_swap": "auto",
        "aggregation": "majority_vote",
        "min_valid_judges": 1,
        "models": [
            {
                "judge_id": "primary",
                "model_id": "qwen-plus",
                "api_url": "https://judge.example.com/v1",
                "eval_type": "openai_api",
                "generation_config": {"temperature": 0.0, "max_tokens": 4096},
                "model_args": {},
                "api_key_env": "JUDGE_API_KEY",
            }
        ],
    }
    task_input["sandbox"] = {
        "engine": "docker",
        "manager_config": {
            "base_url": "http://host.docker.internal:1234",
            "timeout": 600,
            "api_key_env": "SANDBOX_API_KEY",
        },
        "default_config": {"memory_limit": "2g"},
        "pool_size": 4,
    }
    env = {"JUDGE_API_KEY": "sk-judge", "SANDBOX_API_KEY": "sandbox-secret"}
    kwargs = build_task_config_kwargs(task_input, "sk", {}, Path("/s"), Path("/w"), resume=False, env=env)
    assert kwargs["dataset_args"]["aime26"]["extra_params"] == {"start_date": "2025-01-01"}
    assert kwargs["judge"]["strategy"] == "llm"
    assert kwargs["judge"]["repeats"] == 2
    assert kwargs["judge"]["aggregation"] == "majority_vote"
    assert kwargs["judge"]["models"][0]["api_key"] == "sk-judge"
    assert kwargs["judge"]["models"][0]["judge_id"] == "primary"
    assert kwargs["sandbox"] == {
        "enabled": True,
        "engine": "docker",
        "manager_config": {"base_url": "http://host.docker.internal:1234", "timeout": 600, "api_key": "sandbox-secret"},
        "default_config": {"memory_limit": "2g"},
        "pool_size": 4,
    }
    no_judge = build_task_config_kwargs(_task_input(), "sk", {}, Path("/s"), Path("/w"), resume=False)
    assert no_judge["judge"] == {"strategy": "auto"}
    assert "sandbox" not in no_judge


def test_build_task_config_kwargs_is_deterministic_and_resumable() -> None:
    task_input = _task_input(
        {"generation": {"max_tokens": 1024}, "eval_batch_size": 2, "prompt_template": "Q: {question}"}
    )
    first = build_task_config_kwargs(task_input, "sk", {}, Path("/work/snapshot"), Path("/work/run"), resume=False)
    second = build_task_config_kwargs(task_input, "sk", {}, Path("/work/snapshot"), Path("/work/run"), resume=True)
    assert first["eval_type"] == "openai_api"
    assert first["datasets"] == ["aime26"]
    assert first["eval_batch_size"] == 2
    assert first["ignore_errors"] is True
    assert first["generation_config"]["stream"] is True
    assert first["generation_config"]["max_tokens"] == 1024
    assert first["generation_config"]["extra_body"] == {"enable_thinking": False}
    assert first["dataset_args"] == {"aime26": {"local_path": "/work/snapshot", "prompt_template": "Q: {question}"}}
    assert "use_cache" not in first
    assert second["use_cache"] == "/work/run"
    second.pop("use_cache")
    assert first == second
