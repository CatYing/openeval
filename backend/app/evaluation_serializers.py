from app.evaluation_schemas import (
    AttemptError,
    AttemptProgress,
    EvaluationAttemptItem,
    EvaluationRunItem,
    EvaluationRunSummary,
    EvaluationTaskDetail,
    EvaluationTaskItem,
    RunDatasetRef,
    SampleResultItemOut,
    SampleStatusFilter,
)
from app.evaluation_service import current_attempt
from app.management_schemas import JudgePolicy, ProfileRef
from app.models import EvaluationAttempt, EvaluationRun, EvaluationSampleResult, EvaluationTask
from app.settings import Settings

USABLE_SAMPLE_STATUSES = ("success", "fallback", "degraded")


def sample_result_kind(status: str, score: float | None) -> SampleStatusFilter:
    if status not in USABLE_SAMPLE_STATUSES or score is None:
        return "failed"
    return "passed" if score >= 1.0 else "partial"


def attempt_item(attempt: EvaluationAttempt) -> EvaluationAttemptItem:
    progress = None
    if attempt.progress_processed is not None:
        progress = AttemptProgress(processed=attempt.progress_processed, total=attempt.progress_total)
    error = None
    if attempt.error_code is not None:
        error = AttemptError(code=attempt.error_code, message=attempt.error_message or "")
    return EvaluationAttemptItem(
        id=attempt.id,
        attempt_number=attempt.attempt_number,
        status=attempt.status,
        stage=attempt.stage,
        progress=progress,
        job_name=attempt.job_name,
        error=error,
        resume_from_attempt_id=attempt.resume_from_attempt_id,
        artifacts_uploaded=attempt.artifacts_uploaded,
        created_at=attempt.created_at,
        dispatched_at=attempt.dispatched_at,
        started_at=attempt.started_at,
        completed_at=attempt.completed_at,
    )


def run_dataset_ref(run: EvaluationRun) -> RunDatasetRef:
    return RunDatasetRef(id=run.dataset_id, benchmark_name=run.benchmark_name, pretty_name=run.dataset.pretty_name)


def run_summary(run: EvaluationRun) -> EvaluationRunSummary:
    return EvaluationRunSummary(
        id=run.id,
        dataset=run_dataset_ref(run),
        status=run.status,
        score=float(run.score) if run.score is not None else None,
    )


def run_item(run: EvaluationRun) -> EvaluationRunItem:
    attempt = current_attempt(run)
    duration = None
    if run.started_at is not None:
        end = run.completed_at
        if end is not None:
            duration = (end - run.started_at).total_seconds()
    return EvaluationRunItem(
        id=run.id,
        task_id=run.task_id,
        dataset=run_dataset_ref(run),
        status=run.status,
        attempt_count=run.attempt_count,
        current_attempt=attempt_item(attempt) if attempt else None,
        attempts=[attempt_item(item) for item in run.attempts],
        overrides=run.overrides,
        judge_profile=ProfileRef(id=run.judge_profile.id, name=run.judge_profile.name) if run.judge_profile else None,
        judge_policy=JudgePolicy(**run.judge_policy) if run.judge_policy else None,
        sandbox_profile=ProfileRef(id=run.sandbox_profile.id, name=run.sandbox_profile.name)
        if run.sandbox_profile
        else None,
        extra_params=run.extra_params or {},
        sample_total=run.sample_total,
        sample_processed=run.sample_processed,
        sample_errored=run.sample_errored,
        score=float(run.score) if run.score is not None else None,
        primary_metric=run.primary_metric,
        metrics=run.metrics,
        execution_summary=run.execution_summary,
        perf_summary=run.perf_summary,
        artifact_kinds=[item["kind"] for item in (run.artifacts or [])],
        evalscope_version=run.evalscope_version,
        duration_seconds=duration,
        can_cancel=run.status in ("queued", "running"),
        can_retry=run.status in ("failed", "cancelled"),
        can_resume=run.status == "succeeded" and run.sample_errored > 0,
        created_at=run.created_at,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


def _task_fields(task: EvaluationTask) -> dict:
    return {
        "id": task.id,
        "name": task.name,
        "model_id": task.model_id,
        "status": task.status,
        "average_score": float(task.average_score) if task.average_score is not None else None,
        "run_count": task.run_count,
        "succeeded_run_count": task.succeeded_run_count,
        "sample_total": task.sample_total,
        "sample_processed": task.sample_processed,
        "sample_errored": task.sample_errored,
        "runs": [run_summary(run) for run in task.runs],
        "can_cancel": task.status in ("queued", "running"),
        "can_retry": any(run.status in ("failed", "cancelled") for run in task.runs),
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "completed_at": task.completed_at,
    }


def task_item(task: EvaluationTask) -> EvaluationTaskItem:
    return EvaluationTaskItem(**_task_fields(task))


def task_detail(task: EvaluationTask, settings: Settings) -> EvaluationTaskDetail:
    return EvaluationTaskDetail(
        **_task_fields(task),
        base_url=task.base_url,
        api_key_configured=task.api_key_configured,
        extra_header_names=task.extra_header_names,
        generation_config=task.generation_config,
        eval_batch_size=task.eval_batch_size,
        runner_image=settings.runner_image,
        kubernetes_namespace=settings.kubernetes_namespace,
        run_details=[run_item(run) for run in task.runs],
    )


def sample_item(row: EvaluationSampleResult) -> SampleResultItemOut:
    score = float(row.score) if row.score is not None else None
    return SampleResultItemOut(
        subset=row.subset,
        sample_index=row.sample_index,
        input_text=row.input_text,
        target=row.target,
        prediction=row.prediction,
        extracted_prediction=row.extracted_prediction,
        score=score,
        metric_values=row.metric_values,
        status=row.status,
        result=sample_result_kind(row.status, score),
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        latency_seconds=float(row.latency_seconds) if row.latency_seconds is not None else None,
    )
