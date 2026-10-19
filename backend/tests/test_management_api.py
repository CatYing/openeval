import uuid
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import BenchmarkSetting
from tests.conftest import delete_task_secrets, make_ready_dataset, make_run, make_task
from tests.credentials import load_model_credentials

SANDBOX_BASE_URL = "http://host.docker.internal:1234"
SANDBOX_CHECK_URL = "http://127.0.0.1:1234"
SANDBOX_API_KEY = "sandbox-local-only"


@pytest.fixture(autouse=True)
def _cleanup_secrets(application: FastAPI) -> Iterator[None]:
    yield
    delete_task_secrets(application)


def _judge_payload(**overrides) -> dict:
    credentials = load_model_credentials()
    payload = {
        "name": "默认裁判",
        "model_id": credentials.model_id,
        "base_url": credentials.base_url,
        "api_key": credentials.api_key,
        "eval_type": "openai_api",
        "generation_config": {"temperature": 0.0, "max_tokens": 4096},
        "model_args": {},
    }
    payload.update(overrides)
    return payload


def _sandbox_payload(**overrides) -> dict:
    payload = {
        "name": "本机沙箱",
        "engine": "docker",
        "base_url": SANDBOX_BASE_URL,
        "check_url": SANDBOX_CHECK_URL,
        "api_key": SANDBOX_API_KEY,
        "request_timeout": 600,
        "default_config": {"memory_limit": "2g"},
        "pool_size": 4,
    }
    payload.update(overrides)
    return payload


def test_management_list_and_detail(client: TestClient, session: Session) -> None:
    dataset = make_ready_dataset(session, "aime26")
    page = client.get("/api/v1/benchmarks").json()
    assert page["evalscope_version"] == "1.11.0"
    assert len(page["items"]) == 233
    by_name = {item["name"]: item for item in page["items"]}
    assert [item["name"] for item in page["items"][:5]] == ["aime26", "gpqa_diamond", "hmmt26", "ifbench", "ifeval"]
    aime = by_name["aime26"]
    assert aime["settings"]["enabled"] is True
    assert aime["dataset"]["id"] == str(dataset.id)
    assert aime["requirements"]["scoring_policy"] == "rule_default"
    assert aime["can_enable"] is True
    simple_qa = by_name["simple_qa"]
    assert simple_qa["requirements"]["judge_required"] is True
    assert simple_qa["can_enable"] is False
    assert any("裁判" in blocker for blocker in simple_qa["enable_blockers"])
    assert by_name["mbpp"]["requirements"]["sandbox_mode"] == "required"
    assert by_name["swe_bench_verified"]["can_enable"] is False
    assert "scicode" not in by_name

    judge_only = client.get("/api/v1/benchmarks", params={"scoring": "judge_only"}).json()["items"]
    assert len(judge_only) == 23
    sandbox_required = client.get("/api/v1/benchmarks", params={"sandbox": "required"}).json()["items"]
    assert {item["name"] for item in sandbox_required} >= {"mbpp", "mbpp_plus", "bigcodebench"}
    enabled = client.get("/api/v1/benchmarks", params={"enabled": "true"}).json()["items"]
    assert len(enabled) == 5

    detail = client.get("/api/v1/benchmarks/live_code_bench").json()
    assert detail["extra_params_spec"]["start_date"]["type"]
    assert detail["readme_zh"]
    assert detail["requirements"]["sandbox_image"] == "python:3.11-slim"
    # agent 类 benchmark 已纳入目录，不在目录的返回 404
    assert client.get("/api/v1/benchmarks/gaia").status_code == 200
    assert client.get("/api/v1/benchmarks/scicode").status_code == 404


def test_judge_profile_crud_and_real_test(client: TestClient, application: FastAPI) -> None:
    created = client.post("/api/v1/judge-profiles", json=_judge_payload())
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["api_key_configured"] is True
    assert body["last_test_ok"] is None
    profile_id = body["id"]
    secret_name = f"judge-profile-{uuid.UUID(profile_id).hex[:12]}"
    secret = application.state.secrets.read(secret_name)
    assert secret["JUDGE_API_KEY"] == load_model_credentials().api_key
    assert application.state.secrets.labels_of(secret_name) == {
        "app.kubernetes.io/name": "judge-profile",
        "workbench/instance": "workbench_claude_test",
    }

    assert client.post("/api/v1/judge-profiles", json=_judge_payload()).status_code == 409

    tested = client.post(f"/api/v1/judge-profiles/{profile_id}/test")
    assert tested.status_code == 200, tested.text
    assert tested.json()["ok"] is True, tested.text
    assert client.get(f"/api/v1/judge-profiles/{profile_id}").json()["last_test_ok"] is True

    updated = client.patch(
        f"/api/v1/judge-profiles/{profile_id}", json={"name": "改名裁判", "generation_config": {"max_tokens": 2048}}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "改名裁判"
    assert updated.json()["generation_config"] == {"max_tokens": 2048}
    assert updated.json()["last_test_ok"] is None
    assert application.state.secrets.read(f"judge-profile-{uuid.UUID(profile_id).hex[:12]}")["JUDGE_API_KEY"] == (
        load_model_credentials().api_key
    )

    listed = client.get("/api/v1/judge-profiles").json()
    assert [item["id"] for item in listed] == [profile_id]

    wrong = client.patch(f"/api/v1/judge-profiles/{profile_id}", json={"api_key": "wrong-key"})
    assert wrong.status_code == 200
    failed = client.post(f"/api/v1/judge-profiles/{profile_id}/test").json()
    assert failed["ok"] is False
    assert failed["message"]

    assert client.delete(f"/api/v1/judge-profiles/{profile_id}").status_code == 204
    assert client.get(f"/api/v1/judge-profiles/{profile_id}").status_code == 404


def test_sandbox_profile_crud_and_real_check(client: TestClient, application: FastAPI) -> None:
    created = client.post("/api/v1/sandbox-profiles", json=_sandbox_payload())
    assert created.status_code == 201, created.text
    body = created.json()
    profile_id = body["id"]
    assert body["check_url"] == SANDBOX_CHECK_URL
    assert body["pool_size"] == 4
    secret = application.state.secrets.read(f"sandbox-profile-{uuid.UUID(profile_id).hex[:12]}")
    assert secret["SANDBOX_API_KEY"] == SANDBOX_API_KEY

    checked = client.post(f"/api/v1/sandbox-profiles/{profile_id}/check")
    assert checked.status_code == 200, checked.text
    assert checked.json()["ok"] is True, checked.text
    assert "healthy" in checked.json()["message"]

    updated = client.patch(
        f"/api/v1/sandbox-profiles/{profile_id}", json={"clear_pool_size": True, "request_timeout": 300}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["pool_size"] is None
    assert updated.json()["request_timeout"] == 300

    broken = client.patch(f"/api/v1/sandbox-profiles/{profile_id}", json={"check_url": "http://127.0.0.1:1"})
    assert broken.status_code == 200
    failed = client.post(f"/api/v1/sandbox-profiles/{profile_id}/check").json()
    assert failed["ok"] is False

    assert client.delete(f"/api/v1/sandbox-profiles/{profile_id}").status_code == 204
    assert client.get("/api/v1/sandbox-profiles").json() == []


def test_benchmark_settings_validation(client: TestClient, session: Session) -> None:
    judge = client.post("/api/v1/judge-profiles", json=_judge_payload()).json()
    sandbox = client.post("/api/v1/sandbox-profiles", json=_sandbox_payload()).json()

    blocked = client.patch("/api/v1/benchmarks/simple_qa/settings", json={"enabled": True})
    assert blocked.status_code == 422
    assert blocked.json()["error"]["code"] == "benchmark_not_enableable"

    bad_strategy = client.patch("/api/v1/benchmarks/simple_qa/settings", json={"judge_policy": {"strategy": "rule"}})
    assert bad_strategy.status_code == 422
    assert bad_strategy.json()["error"]["code"] == "invalid_judge_strategy"

    enabled = client.patch(
        "/api/v1/benchmarks/simple_qa/settings",
        json={"judge_profile_id": judge["id"], "judge_policy": {"strategy": "auto", "repeats": 2}, "enabled": True},
    )
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["settings"]["enabled"] is True
    assert enabled.json()["settings"]["judge_profile"]["id"] == judge["id"]
    assert enabled.json()["settings"]["judge_policy"]["repeats"] == 2

    incompatible = client.patch("/api/v1/benchmarks/swe_bench_verified/settings", json={"enabled": True})
    assert incompatible.status_code == 422

    need_sandbox = client.patch("/api/v1/benchmarks/mbpp/settings", json={"enabled": True})
    assert need_sandbox.status_code == 422
    with_sandbox = client.patch(
        "/api/v1/benchmarks/mbpp/settings", json={"sandbox_profile_id": sandbox["id"], "enabled": True}
    )
    assert with_sandbox.status_code == 200, with_sandbox.text
    assert with_sandbox.json()["settings"]["sandbox_profile"]["name"] == "本机沙箱"

    unknown = client.patch("/api/v1/benchmarks/live_code_bench/settings", json={"extra_params": {"bogus": 1}})
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "unknown_extra_params"
    bad_choice = client.patch("/api/v1/benchmarks/truthful_qa/settings", json={"extra_params": {"multiple_correct": 1}})
    assert bad_choice.status_code == 200
    bad_choice = client.patch("/api/v1/benchmarks/multi_if/settings", json={"extra_params": {"max_turns": 9}})
    assert bad_choice.status_code == 422
    assert bad_choice.json()["error"]["code"] == "invalid_extra_param"
    ok_params = client.patch(
        "/api/v1/benchmarks/live_code_bench/settings",
        json={"extra_params": {"start_date": "2025-01-01"}, "notes": "只评 2025 年之后的题"},
    )
    assert ok_params.status_code == 200
    assert ok_params.json()["settings"]["extra_params"] == {"start_date": "2025-01-01"}
    assert ok_params.json()["settings"]["notes"] == "只评 2025 年之后的题"

    in_use = client.delete(f"/api/v1/judge-profiles/{judge['id']}")
    assert in_use.status_code == 409
    assert in_use.json()["error"]["code"] == "judge_profile_in_use"
    assert client.delete(f"/api/v1/sandbox-profiles/{sandbox['id']}").status_code == 409

    disabled = client.patch(
        "/api/v1/benchmarks/simple_qa/settings", json={"enabled": False, "clear_judge_profile": True}
    )
    assert disabled.status_code == 200
    assert disabled.json()["settings"]["enabled"] is False
    assert disabled.json()["settings"]["judge_profile"] is None
    assert client.patch("/api/v1/benchmarks/mbpp/settings", json={"clear_sandbox_profile": True}).status_code == 200
    session.expire_all()
    assert session.get(BenchmarkSetting, "mbpp").enabled is True

    assert client.delete(f"/api/v1/judge-profiles/{judge['id']}").status_code == 204
    assert client.delete(f"/api/v1/sandbox-profiles/{sandbox['id']}").status_code == 204


def test_profile_in_use_by_active_run(client: TestClient, session: Session) -> None:
    judge = client.post("/api/v1/judge-profiles", json=_judge_payload()).json()
    dataset = make_ready_dataset(session, "simple_qa")
    task = make_task(session, status="running")
    make_run(session, task, dataset, status="running", judge_profile_id=uuid.UUID(judge["id"]))
    blocked = client.delete(f"/api/v1/judge-profiles/{judge['id']}")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["details"]["runs"] == 1
