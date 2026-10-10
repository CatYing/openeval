from fastapi import Request

from app.catalog import BenchmarkCatalog
from app.kubernetes_jobs import JobManager
from app.object_storage import ObjectStorage
from app.secrets_store import SecretManager
from app.settings import Settings


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_catalog(request: Request) -> BenchmarkCatalog:
    return request.app.state.catalog


def get_storage(request: Request) -> ObjectStorage:
    return request.app.state.storage


def get_jobs(request: Request) -> JobManager:
    return request.app.state.jobs


def get_secrets(request: Request) -> SecretManager:
    return request.app.state.secrets
