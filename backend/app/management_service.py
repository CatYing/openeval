import time
import uuid

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import catalog_service
from app.catalog import BenchmarkCatalog, BenchmarkCatalogEntry
from app.connection_test import test_model_connection
from app.errors import ApiError
from app.evaluation_schemas import ConnectionTestRequest
from app.management_schemas import (
    BenchmarkSettingsInput,
    CheckResult,
    JudgePolicy,
    JudgeProfileCreateRequest,
    JudgeProfileUpdateRequest,
    SandboxProfileCreateRequest,
    SandboxProfileUpdateRequest,
)
from app.models import (
    BenchmarkSetting,
    EvaluationRun,
    JudgeProfile,
    SandboxProfile,
    utcnow,
)
from app.secrets_store import (
    JUDGE_API_KEY_ENV,
    JUDGE_SECRET_LABEL,
    SANDBOX_API_KEY_ENV,
    SANDBOX_SECRET_LABEL,
    SecretManager,
    secret_name_for_judge,
    secret_name_for_sandbox,
)
from app.settings import Settings

# 裁判模型


def get_judge_profile(session: Session, profile_id: uuid.UUID) -> JudgeProfile:
    profile = session.get(JudgeProfile, profile_id)
    if profile is None:
        raise ApiError(404, "judge_profile_not_found", "裁判模型配置不存在")
    return profile


def _check_unique_name(session: Session, model, name: str, exclude_id: uuid.UUID | None, code: str) -> None:
    statement = select(model).where(model.name == name)
    if exclude_id is not None:
        statement = statement.where(model.id != exclude_id)
    if session.scalar(statement) is not None:
        raise ApiError(409, code, f"名称 {name} 已存在")


def create_judge_profile(session: Session, secrets: SecretManager, payload: JudgeProfileCreateRequest) -> JudgeProfile:
    _check_unique_name(session, JudgeProfile, payload.name, None, "judge_profile_name_conflict")
    profile_id = uuid.uuid4()
    secret_name = secret_name_for_judge(profile_id)
    secrets.write(secret_name, {JUDGE_API_KEY_ENV: payload.api_key or "EMPTY"}, JUDGE_SECRET_LABEL)
    profile = JudgeProfile(
        id=profile_id,
        name=payload.name,
        model_id=payload.model_id,
        base_url=payload.base_url,
        eval_type=payload.eval_type,
        secret_name=secret_name,
        api_key_configured=payload.api_key is not None,
        generation_config=payload.generation_config,
        model_args=payload.model_args,
    )
    session.add(profile)
    session.commit()
    return profile


def update_judge_profile(
    session: Session, secrets: SecretManager, profile_id: uuid.UUID, payload: JudgeProfileUpdateRequest
) -> JudgeProfile:
    profile = get_judge_profile(session, profile_id)
    if payload.name is not None:
        _check_unique_name(session, JudgeProfile, payload.name, profile.id, "judge_profile_name_conflict")
        profile.name = payload.name
    for key in ("model_id", "base_url", "eval_type", "generation_config", "model_args"):
        value = getattr(payload, key)
        if value is not None:
            setattr(profile, key, value)
    if payload.api_key is not None:
        secrets.write(profile.secret_name, {JUDGE_API_KEY_ENV: payload.api_key}, JUDGE_SECRET_LABEL)
        profile.api_key_configured = True
    profile.last_test_at = None
    profile.last_test_ok = None
    profile.last_test_message = None
    session.commit()
    return profile


def delete_judge_profile(session: Session, secrets: SecretManager, profile_id: uuid.UUID) -> None:
    profile = get_judge_profile(session, profile_id)
    settings_using = session.scalar(
        select(func.count()).select_from(BenchmarkSetting).where(BenchmarkSetting.judge_profile_id == profile.id)
    )
    # 评估子任务会一直引用裁判模型作为历史记录，被引用过的配置只能修改不能删除
    runs_using = session.scalar(
        select(func.count()).select_from(EvaluationRun).where(EvaluationRun.judge_profile_id == profile.id)
    )
    if settings_using or runs_using:
        raise ApiError(
            409,
            "judge_profile_in_use",
            "该裁判模型配置仍被评估集设置或评估任务引用，可以修改但不能删除",
            {"benchmark_settings": int(settings_using or 0), "runs": int(runs_using or 0)},
        )
    session.delete(profile)
    session.commit()
    secrets.delete(profile.secret_name)


def test_judge_profile(
    session: Session, secrets: SecretManager, settings: Settings, profile_id: uuid.UUID
) -> CheckResult:
    profile = get_judge_profile(session, profile_id)
    api_key = secrets.read(profile.secret_name).get(JUDGE_API_KEY_ENV)
    request = ConnectionTestRequest(
        model_id=profile.model_id,
        base_url=profile.base_url,
        api_key=None if api_key in (None, "EMPTY") else api_key,
        extra_headers=[],
    )
    result = test_model_connection(request, settings.evaluation_connection_test_timeout_seconds)
    message = f"模型回复：{result.reply_preview}" if result.ok else (result.error or "连接失败")
    profile.last_test_at = utcnow()
    profile.last_test_ok = result.ok
    profile.last_test_message = message[:2000]
    session.commit()
    return CheckResult(ok=result.ok, latency_ms=result.latency_ms, message=message[:2000])


# 沙箱服务


def get_sandbox_profile(session: Session, profile_id: uuid.UUID) -> SandboxProfile:
    profile = session.get(SandboxProfile, profile_id)
    if profile is None:
        raise ApiError(404, "sandbox_profile_not_found", "沙箱服务配置不存在")
    return profile


def create_sandbox_profile(
    session: Session, secrets: SecretManager, payload: SandboxProfileCreateRequest
) -> SandboxProfile:
    _check_unique_name(session, SandboxProfile, payload.name, None, "sandbox_profile_name_conflict")
    profile_id = uuid.uuid4()
    secret_name = secret_name_for_sandbox(profile_id)
    secrets.write(secret_name, {SANDBOX_API_KEY_ENV: payload.api_key or "EMPTY"}, SANDBOX_SECRET_LABEL)
    profile = SandboxProfile(
        id=profile_id,
        name=payload.name,
        engine=payload.engine,
        base_url=payload.base_url,
        check_url=payload.check_url,
        secret_name=secret_name,
        api_key_configured=payload.api_key is not None,
        request_timeout=payload.request_timeout,
        default_config=payload.default_config,
        pool_size=payload.pool_size,
    )
    session.add(profile)
    session.commit()
    return profile


def update_sandbox_profile(
    session: Session, secrets: SecretManager, profile_id: uuid.UUID, payload: SandboxProfileUpdateRequest
) -> SandboxProfile:
    profile = get_sandbox_profile(session, profile_id)
    if payload.name is not None:
        _check_unique_name(session, SandboxProfile, payload.name, profile.id, "sandbox_profile_name_conflict")
        profile.name = payload.name
    for key in ("engine", "base_url", "request_timeout", "default_config"):
        value = getattr(payload, key)
        if value is not None:
            setattr(profile, key, value)
    if payload.clear_check_url:
        profile.check_url = None
    elif payload.check_url is not None:
        profile.check_url = payload.check_url
    if payload.clear_pool_size:
        profile.pool_size = None
    elif payload.pool_size is not None:
        profile.pool_size = payload.pool_size
    if payload.api_key is not None:
        secrets.write(profile.secret_name, {SANDBOX_API_KEY_ENV: payload.api_key}, SANDBOX_SECRET_LABEL)
        profile.api_key_configured = True
    profile.last_check_at = None
    profile.last_check_ok = None
    profile.last_check_message = None
    session.commit()
    return profile


def delete_sandbox_profile(session: Session, secrets: SecretManager, profile_id: uuid.UUID) -> None:
    profile = get_sandbox_profile(session, profile_id)
    settings_using = session.scalar(
        select(func.count()).select_from(BenchmarkSetting).where(BenchmarkSetting.sandbox_profile_id == profile.id)
    )
    runs_using = session.scalar(
        select(func.count()).select_from(EvaluationRun).where(EvaluationRun.sandbox_profile_id == profile.id)
    )
    if settings_using or runs_using:
        raise ApiError(
            409,
            "sandbox_profile_in_use",
            "该沙箱服务配置仍被评估集设置或评估任务引用，可以修改但不能删除",
            {"benchmark_settings": int(settings_using or 0), "runs": int(runs_using or 0)},
        )
    session.delete(profile)
    session.commit()
    secrets.delete(profile.secret_name)


def check_sandbox_profile(
    session: Session, secrets: SecretManager, settings: Settings, profile_id: uuid.UUID
) -> CheckResult:
    # 对 ms-enclave 服务的 /health 发起真实请求
    profile = get_sandbox_profile(session, profile_id)
    api_key = secrets.read(profile.secret_name).get(SANDBOX_API_KEY_ENV)
    headers = {}
    if api_key and api_key != "EMPTY":
        headers["X-API-Key"] = api_key
    url = f"{profile.check_url or profile.base_url}/health"
    started = time.monotonic()
    try:
        with httpx.Client(timeout=settings.sandbox_check_timeout_seconds, trust_env=False) as client:
            response = client.get(url, headers=headers)
        latency_ms = int((time.monotonic() - started) * 1000)
        ok = response.status_code < 400
        message = f"HTTP {response.status_code}: {response.text[:300]}"
    except httpx.HTTPError as exc:
        latency_ms = int((time.monotonic() - started) * 1000)
        ok = False
        message = f"{type(exc).__name__}: {exc}"
    profile.last_check_at = utcnow()
    profile.last_check_ok = ok
    profile.last_check_message = message[:2000]
    session.commit()
    return CheckResult(ok=ok, latency_ms=latency_ms, message=message[:2000])


# 评估集设置


def _validate_extra_params(entry: BenchmarkCatalogEntry, values: dict) -> dict:
    spec = entry.extra_params or {}
    unknown = [key for key in values if key not in spec]
    if unknown:
        raise ApiError(422, "unknown_extra_params", "extra_params 包含未声明的参数", {"unknown": unknown})
    for key, value in values.items():
        choices = spec[key].get("choices")
        if choices and value not in choices:
            raise ApiError(
                422, "invalid_extra_param", f"参数 {key} 的取值必须是 {choices} 之一", {"param": key, "value": value}
            )
    return dict(values)


def _validate_subset_list(entry: BenchmarkCatalogEntry, subset_list: list[str]) -> list[str]:
    # 只接受目录里登记的 subset，按目录顺序去重，至少保留一个
    unknown = [name for name in subset_list if name not in entry.subset_list]
    if unknown:
        raise ApiError(422, "invalid_subset_list", f"{entry.pretty_name} 没有这些 subset", {"unknown": unknown})
    chosen = [name for name in entry.subset_list if name in set(subset_list)]
    if not chosen:
        raise ApiError(422, "invalid_subset_list", "至少要选择一个 subset")
    return chosen


def validate_judge_policy(entry: BenchmarkCatalogEntry, policy: JudgePolicy | None) -> None:
    if policy is None:
        return
    if entry.judge_required and policy.strategy in ("rule", "llm_recall"):
        raise ApiError(
            422, "invalid_judge_strategy", f"{entry.pretty_name} 必须使用裁判模型，策略不能是 {policy.strategy}"
        )
    if policy.position_swap == "on" and not entry.supports_position_swap:
        raise ApiError(422, "position_swap_unsupported", f"{entry.pretty_name} 不支持 position_swap")


def update_benchmark_settings(
    session: Session, catalog: BenchmarkCatalog, benchmark_name: str, payload: BenchmarkSettingsInput
) -> BenchmarkSetting:
    if not catalog.has(benchmark_name):
        raise ApiError(404, "benchmark_not_found", f"目录中没有名为 {benchmark_name} 的 LLM benchmark")
    entry = catalog.get(benchmark_name)
    setting = session.get(BenchmarkSetting, benchmark_name)
    if setting is None:
        setting = BenchmarkSetting(benchmark_name=benchmark_name, enabled=False, extra_params={}, notes="")
        session.add(setting)

    if payload.clear_judge_profile:
        setting.judge_profile_id = None
    elif payload.judge_profile_id is not None:
        get_judge_profile(session, payload.judge_profile_id)
        setting.judge_profile_id = payload.judge_profile_id
    if payload.judge_policy is not None:
        validate_judge_policy(entry, payload.judge_policy)
        setting.judge_policy = payload.judge_policy.model_dump()
    if payload.clear_sandbox_profile:
        setting.sandbox_profile_id = None
    elif payload.sandbox_profile_id is not None:
        get_sandbox_profile(session, payload.sandbox_profile_id)
        setting.sandbox_profile_id = payload.sandbox_profile_id
    if payload.extra_params is not None:
        setting.extra_params = _validate_extra_params(entry, payload.extra_params)
    if payload.clear_subset_list:
        setting.subset_list = None
    elif payload.subset_list is not None:
        setting.subset_list = _validate_subset_list(entry, payload.subset_list)
    if payload.notes is not None:
        setting.notes = payload.notes
    if payload.enabled is not None:
        if payload.enabled:
            blockers = catalog_service.enable_blockers(entry, setting)
            if blockers:
                raise ApiError(
                    422, "benchmark_not_enableable", "该 benchmark 还不能允许发起评估", {"blockers": blockers}
                )
        setting.enabled = payload.enabled
    session.commit()
    session.refresh(setting)
    return setting
