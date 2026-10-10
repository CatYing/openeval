import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import catalog_service, management_service
from app.api.deps import get_catalog, get_secrets, get_settings
from app.catalog import BenchmarkCatalog
from app.database import get_session
from app.errors import ApiError
from app.management_schemas import (
    BenchmarkManagementDetail,
    BenchmarkManagementPage,
    BenchmarkSettingsInput,
    CheckResult,
    JudgeProfileCreateRequest,
    JudgeProfileItem,
    JudgeProfileUpdateRequest,
    SandboxProfileCreateRequest,
    SandboxProfileItem,
    SandboxProfileUpdateRequest,
)
from app.models import JudgeProfile, SandboxProfile
from app.secrets_store import SecretManager
from app.settings import Settings

router = APIRouter(tags=["management"])


@router.get("/benchmarks", response_model=BenchmarkManagementPage)
def list_benchmarks(
    query: str | None = Query(default=None, max_length=120),
    scoring: str | None = Query(default=None, pattern="^(rule_default|judge_default|judge_only)$"),
    sandbox: str | None = Query(default=None, pattern="^(none|optional|required)$"),
    enabled: bool | None = None,
    session: Session = Depends(get_session),
    catalog: BenchmarkCatalog = Depends(get_catalog),
) -> BenchmarkManagementPage:
    resolved = catalog_service.resolve_all(session, catalog, query)
    if scoring:
        resolved = [item for item in resolved if item.entry.scoring_policy == scoring]
    if sandbox:
        resolved = [item for item in resolved if item.entry.sandbox_mode == sandbox]
    if enabled is not None:
        resolved = [item for item in resolved if item.enabled == enabled]
    return BenchmarkManagementPage(
        evalscope_version=catalog.evalscope_version,
        items=[catalog_service.management_item(item) for item in resolved],
    )


@router.get("/benchmarks/{benchmark_name}", response_model=BenchmarkManagementDetail)
def get_benchmark_detail(
    benchmark_name: str,
    session: Session = Depends(get_session),
    catalog: BenchmarkCatalog = Depends(get_catalog),
) -> BenchmarkManagementDetail:
    if not catalog.has(benchmark_name):
        raise ApiError(404, "benchmark_not_found", f"目录中没有名为 {benchmark_name} 的 LLM benchmark")
    return catalog_service.management_detail(catalog_service.resolve_one(session, catalog, benchmark_name))


@router.patch("/benchmarks/{benchmark_name}/settings", response_model=BenchmarkManagementDetail)
def update_settings(
    benchmark_name: str,
    payload: BenchmarkSettingsInput,
    session: Session = Depends(get_session),
    catalog: BenchmarkCatalog = Depends(get_catalog),
) -> BenchmarkManagementDetail:
    management_service.update_benchmark_settings(session, catalog, benchmark_name, payload)
    return catalog_service.management_detail(catalog_service.resolve_one(session, catalog, benchmark_name))


def _judge_item(profile: JudgeProfile) -> JudgeProfileItem:
    return JudgeProfileItem.model_validate(profile, from_attributes=True)


def _sandbox_item(profile: SandboxProfile) -> SandboxProfileItem:
    return SandboxProfileItem.model_validate(profile, from_attributes=True)


@router.get("/judge-profiles", response_model=list[JudgeProfileItem])
def list_judge_profiles(session: Session = Depends(get_session)) -> list[JudgeProfileItem]:
    rows = session.scalars(select(JudgeProfile).order_by(JudgeProfile.created_at)).all()
    return [_judge_item(row) for row in rows]


@router.post("/judge-profiles", response_model=JudgeProfileItem, status_code=201)
def create_judge_profile(
    payload: JudgeProfileCreateRequest,
    session: Session = Depends(get_session),
    secrets: SecretManager = Depends(get_secrets),
) -> JudgeProfileItem:
    return _judge_item(management_service.create_judge_profile(session, secrets, payload))


@router.get("/judge-profiles/{profile_id}", response_model=JudgeProfileItem)
def get_judge_profile(profile_id: uuid.UUID, session: Session = Depends(get_session)) -> JudgeProfileItem:
    return _judge_item(management_service.get_judge_profile(session, profile_id))


@router.patch("/judge-profiles/{profile_id}", response_model=JudgeProfileItem)
def update_judge_profile(
    profile_id: uuid.UUID,
    payload: JudgeProfileUpdateRequest,
    session: Session = Depends(get_session),
    secrets: SecretManager = Depends(get_secrets),
) -> JudgeProfileItem:
    return _judge_item(management_service.update_judge_profile(session, secrets, profile_id, payload))


@router.delete("/judge-profiles/{profile_id}", status_code=204)
def delete_judge_profile(
    profile_id: uuid.UUID,
    session: Session = Depends(get_session),
    secrets: SecretManager = Depends(get_secrets),
) -> None:
    management_service.delete_judge_profile(session, secrets, profile_id)


@router.post("/judge-profiles/{profile_id}/test", response_model=CheckResult)
def test_judge_profile(
    profile_id: uuid.UUID,
    session: Session = Depends(get_session),
    secrets: SecretManager = Depends(get_secrets),
    settings: Settings = Depends(get_settings),
) -> CheckResult:
    return management_service.test_judge_profile(session, secrets, settings, profile_id)


@router.get("/sandbox-profiles", response_model=list[SandboxProfileItem])
def list_sandbox_profiles(session: Session = Depends(get_session)) -> list[SandboxProfileItem]:
    rows = session.scalars(select(SandboxProfile).order_by(SandboxProfile.created_at)).all()
    return [_sandbox_item(row) for row in rows]


@router.post("/sandbox-profiles", response_model=SandboxProfileItem, status_code=201)
def create_sandbox_profile(
    payload: SandboxProfileCreateRequest,
    session: Session = Depends(get_session),
    secrets: SecretManager = Depends(get_secrets),
) -> SandboxProfileItem:
    return _sandbox_item(management_service.create_sandbox_profile(session, secrets, payload))


@router.get("/sandbox-profiles/{profile_id}", response_model=SandboxProfileItem)
def get_sandbox_profile(profile_id: uuid.UUID, session: Session = Depends(get_session)) -> SandboxProfileItem:
    return _sandbox_item(management_service.get_sandbox_profile(session, profile_id))


@router.patch("/sandbox-profiles/{profile_id}", response_model=SandboxProfileItem)
def update_sandbox_profile(
    profile_id: uuid.UUID,
    payload: SandboxProfileUpdateRequest,
    session: Session = Depends(get_session),
    secrets: SecretManager = Depends(get_secrets),
) -> SandboxProfileItem:
    return _sandbox_item(management_service.update_sandbox_profile(session, secrets, profile_id, payload))


@router.delete("/sandbox-profiles/{profile_id}", status_code=204)
def delete_sandbox_profile(
    profile_id: uuid.UUID,
    session: Session = Depends(get_session),
    secrets: SecretManager = Depends(get_secrets),
) -> None:
    management_service.delete_sandbox_profile(session, secrets, profile_id)


@router.post("/sandbox-profiles/{profile_id}/check", response_model=CheckResult)
def check_sandbox_profile(
    profile_id: uuid.UUID,
    session: Session = Depends(get_session),
    secrets: SecretManager = Depends(get_secrets),
    settings: Settings = Depends(get_settings),
) -> CheckResult:
    return management_service.check_sandbox_profile(session, secrets, settings, profile_id)
