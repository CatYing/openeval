import re
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    # 运行平台，与 Makefile 读取的是同一个配置项
    host_platform: Literal["linux", "windows"] = "linux"

    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"

    database_url: str
    database_pool_size: int = 10
    database_max_overflow: int = 20

    s3_endpoint_url: str
    s3_runner_endpoint_url: str
    s3_access_key_id: str
    s3_secret_access_key: str
    s3_bucket: str
    s3_region: str = "us-east-1"
    s3_presign_expiry_seconds: int = 900

    kubernetes_context: str
    kubernetes_namespace: str
    kubernetes_in_cluster: bool = False
    runner_image: str
    runner_s3_secret_name: str
    runner_callback_base_url: str
    # Linux 上 Docker 不提供 host.docker.internal，由 k8s-setup 探测宿主机网关地址后填入；
    # Windows 的 Docker Desktop 自带解析，该值保持为空
    runner_host_alias_ip: str = ""
    import_job_active_deadline_seconds: int = 21600
    import_job_watch_interval_seconds: int = 10

    benchmark_catalog_path: Path
    evalscope_dataset_hub: str = "modelscope"

    evaluation_max_active_runs: int = 4
    evaluation_job_active_deadline_seconds: int = 21600
    evaluation_connection_test_timeout_seconds: float = 30.0
    sandbox_check_timeout_seconds: float = 10.0
    site_timezone: str = "Asia/Shanghai"

    @property
    def runner_host_alias(self) -> str:
        # 只有 Linux 需要给 Job 添加 hostAliases，Windows 由 Docker Desktop 解析 host.docker.internal
        return self.runner_host_alias_ip if self.host_platform == "linux" else ""

    @property
    def instance_name(self) -> str:
        # 用数据库名标识这一套后端实例（开发库与测试库共用命名空间），值要符合 Kubernetes 标签规则
        database = self.database_url.rsplit("/", 1)[-1].split("?", 1)[0]
        return re.sub(r"[^A-Za-z0-9_.-]", "-", database)[:63] or "default"

    @property
    def catalog_path(self) -> Path:
        if self.benchmark_catalog_path.is_absolute():
            return self.benchmark_catalog_path
        return (BACKEND_DIR / self.benchmark_catalog_path).resolve()
