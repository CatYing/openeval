import uuid

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app import catalog_service, import_service
from app.api.deps import get_settings, get_storage
from app.database import get_session
from app.object_storage import ObjectStorage
from app.schemas import RunnerEventsRequest, RunnerEventsResponse, RunnerInput, RunnerOutput
from app.settings import Settings

router = APIRouter(prefix="/dataset-imports", tags=["internal"])


@router.get("/{import_id}/input", response_model=RunnerInput)
def get_runner_input(
    import_id: uuid.UUID,
    x_runner_callback_token: str = Header(),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> RunnerInput:
    dataset_import = import_service.authenticate_runner(session, import_id, x_runner_callback_token, lock=False)
    dataset = dataset_import.dataset
    setting = catalog_service.get_setting(session, dataset.benchmark_name)
    return RunnerInput(
        import_id=dataset_import.id,
        benchmark_name=dataset.benchmark_name,
        source_dataset_id=dataset.source_dataset_id,
        dataset_hub=dataset.dataset_hub,
        eval_split=dataset.eval_split,
        subset_list=dataset.subset_list,
        extra_params=(setting.extra_params if setting else {}),
        output=RunnerOutput(
            bucket=settings.s3_bucket,
            storage_prefix=import_service.storage_prefix_for(dataset.id, dataset_import.id),
        ),
    )


@router.post("/{import_id}/events", response_model=RunnerEventsResponse)
def post_runner_events(
    import_id: uuid.UUID,
    payload: RunnerEventsRequest,
    x_runner_callback_token: str = Header(),
    session: Session = Depends(get_session),
    storage: ObjectStorage = Depends(get_storage),
) -> RunnerEventsResponse:
    dataset_import, old_prefix = import_service.apply_runner_events(
        session, import_id, x_runner_callback_token, payload.events
    )
    if old_prefix is not None:
        storage.delete_prefix(old_prefix)
    return RunnerEventsResponse(
        accepted_through_sequence=dataset_import.last_sequence, import_status=dataset_import.status
    )
