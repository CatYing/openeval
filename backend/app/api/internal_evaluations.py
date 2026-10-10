import uuid

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app import evaluation_service
from app.api.deps import get_settings
from app.database import get_session
from app.evaluation_schemas import (
    AttemptEventsRequest,
    AttemptEventsResponse,
    AttemptRunnerInput,
    RunnerDatasetInput,
    RunnerJudgeInput,
    RunnerJudgeModel,
    RunnerOutputInput,
    RunnerResumeInput,
    RunnerRunInput,
    RunnerSandboxInput,
    RunnerSandboxManager,
    RunnerTaskInput,
    SampleResultsRequest,
    SampleResultsResponse,
)
from app.models import EvaluationAttempt
from app.secrets_store import JUDGE_API_KEY_ENV, SANDBOX_API_KEY_ENV
from app.settings import Settings

router = APIRouter(prefix="/evaluation-attempts", tags=["internal"])


@router.get("/{attempt_id}/input", response_model=AttemptRunnerInput)
def get_attempt_input(
    attempt_id: uuid.UUID,
    x_runner_callback_token: str = Header(),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> AttemptRunnerInput:
    attempt = evaluation_service.authenticate_attempt(session, attempt_id, x_runner_callback_token, lock=False)
    run = attempt.run
    task = run.task
    resume = None
    if attempt.resume_from_attempt_id is not None:
        previous = session.get(EvaluationAttempt, attempt.resume_from_attempt_id)
        if previous is not None and previous.artifacts_uploaded:
            resume = RunnerResumeInput(storage_prefix=previous.storage_prefix)
    return AttemptRunnerInput(
        attempt_id=attempt.id,
        attempt_number=attempt.attempt_number,
        task=RunnerTaskInput(
            id=task.id,
            model_id=task.model_id,
            base_url=task.base_url,
            generation_config=task.generation_config,
            eval_batch_size=task.eval_batch_size,
        ),
        run=RunnerRunInput(
            id=run.id,
            benchmark_name=run.benchmark_name,
            eval_split=run.dataset.eval_split,
            subset_list=list(run.dataset.subset_list),
            overrides=run.overrides,
            extra_params=run.extra_params or {},
            sample_total=run.sample_total or None,
        ),
        dataset=RunnerDatasetInput(bucket=settings.s3_bucket, snapshot_prefix=f"{run.dataset_storage_prefix}snapshot/"),
        output=RunnerOutputInput(bucket=settings.s3_bucket, storage_prefix=attempt.storage_prefix),
        resume_from=resume,
        judge=_judge_input(run),
        sandbox=_sandbox_input(run),
    )


def _judge_input(run) -> RunnerJudgeInput | None:
    profile = run.judge_profile
    if profile is None or not run.judge_policy:
        return None
    policy = run.judge_policy
    return RunnerJudgeInput(
        strategy=policy["strategy"],
        repeats=policy.get("repeats", 1),
        position_swap=policy.get("position_swap", "auto"),
        aggregation=policy.get("aggregation", "mean"),
        min_valid_judges=policy.get("min_valid_judges", 1),
        models=[
            RunnerJudgeModel(
                judge_id="primary",
                model_id=profile.model_id,
                api_url=profile.base_url,
                eval_type=profile.eval_type,
                generation_config=profile.generation_config,
                model_args=profile.model_args,
                api_key_env=JUDGE_API_KEY_ENV,
            )
        ],
    )


def _sandbox_input(run) -> RunnerSandboxInput | None:
    profile = run.sandbox_profile
    if profile is None:
        return None
    return RunnerSandboxInput(
        engine=profile.engine,
        manager_config=RunnerSandboxManager(
            base_url=profile.base_url, timeout=profile.request_timeout, api_key_env=SANDBOX_API_KEY_ENV
        ),
        default_config=profile.default_config,
        pool_size=profile.pool_size,
    )


@router.post("/{attempt_id}/events", response_model=AttemptEventsResponse)
def post_attempt_events(
    attempt_id: uuid.UUID,
    payload: AttemptEventsRequest,
    x_runner_callback_token: str = Header(),
    session: Session = Depends(get_session),
) -> AttemptEventsResponse:
    attempt = evaluation_service.apply_attempt_events(session, attempt_id, x_runner_callback_token, payload.events)
    return AttemptEventsResponse(accepted_through_sequence=attempt.last_sequence, attempt_status=attempt.status)


@router.post("/{attempt_id}/samples", response_model=SampleResultsResponse)
def post_attempt_samples(
    attempt_id: uuid.UUID,
    payload: SampleResultsRequest,
    x_runner_callback_token: str = Header(),
    session: Session = Depends(get_session),
) -> SampleResultsResponse:
    accepted = evaluation_service.replace_sample_results(session, attempt_id, x_runner_callback_token, payload.items)
    return SampleResultsResponse(accepted=accepted)
