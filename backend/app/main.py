import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.api import catalog as catalog_api
from app.api import dataset_imports as dataset_imports_api
from app.api import datasets as datasets_api
from app.api import evaluations as evaluations_api
from app.api import internal as internal_api
from app.api import internal_evaluations as internal_evaluations_api
from app.api import leaderboards as leaderboards_api
from app.api import management as management_api
from app.api import score_tasks as score_tasks_api
from app.catalog import BenchmarkCatalog
from app.database import create_engine_from_settings, create_session_factory
from app.errors import register_exception_handlers
from app.kubernetes_jobs import JobManager
from app.object_storage import ObjectStorage
from app.secrets_store import SecretManager
from app.settings import Settings
from app.worker import BackgroundWorker


def create_app(settings: Settings | None = None, start_watcher: bool = True) -> FastAPI:
    settings = settings or Settings()
    logging.basicConfig(level=settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.storage.ensure_bucket()
        worker: BackgroundWorker | None = None
        if start_watcher:
            worker = BackgroundWorker(app.state.session_factory, app.state.jobs, settings)
            worker.start()
        yield
        if worker is not None:
            worker.stop()
        app.state.engine.dispose()

    app = FastAPI(title="evaluation-workbench", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = create_engine_from_settings(settings)
    app.state.session_factory = create_session_factory(app.state.engine)
    app.state.catalog = BenchmarkCatalog(settings.catalog_path)
    app.state.storage = ObjectStorage(settings)
    app.state.jobs = JobManager(settings)
    app.state.secrets = SecretManager(settings)

    register_exception_handlers(app)
    app.include_router(catalog_api.router, prefix="/api/v1")
    app.include_router(management_api.router, prefix="/api/v1")
    app.include_router(datasets_api.router, prefix="/api/v1")
    app.include_router(dataset_imports_api.router, prefix="/api/v1")
    app.include_router(evaluations_api.router, prefix="/api/v1")
    app.include_router(leaderboards_api.router, prefix="/api/v1")
    app.include_router(score_tasks_api.router, prefix="/api/v1")
    app.include_router(internal_api.router, prefix="/internal/v1")
    app.include_router(internal_evaluations_api.router, prefix="/internal/v1")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()


def run() -> None:
    uvicorn.run("app.main:app", host=app.state.settings.app_host, port=app.state.settings.app_port)
