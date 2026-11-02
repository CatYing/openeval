import logging
import threading
from datetime import UTC, datetime

from sqlalchemy.orm import Session, sessionmaker

from app import evaluation_service, import_service
from app.kubernetes_jobs import JobManager
from app.settings import Settings

logger = logging.getLogger(__name__)


class BackgroundWorker(threading.Thread):
    # 周期执行：引入任务巡检、评估 attempt 巡检、排队 attempt 分发
    def __init__(self, session_factory: sessionmaker[Session], jobs: JobManager, settings: Settings) -> None:
        super().__init__(name="background-worker", daemon=True)
        self._session_factory = session_factory
        self._jobs = jobs
        self._settings = settings
        self._interval = settings.import_job_watch_interval_seconds
        self._stop_event = threading.Event()

    def run(self) -> None:
        while not self._stop_event.wait(self._interval):
            try:
                self.tick()
            except Exception:
                # 巡检不能因为一次异常而停止（例如集群暂时不可达），记录后继续下一轮
                logger.exception("后台巡检执行失败，将在下一轮重试")

    def tick(self) -> None:
        now = datetime.now(UTC)
        try:
            with self._session_factory() as session:
                failed_imports = import_service.reconcile_active_imports(session, self._jobs, now)
            for import_id in failed_imports:
                logger.warning("引入任务 %s 因 Job 状态异常被标记为 failed", import_id)
        except Exception:
            logger.exception("引入任务巡检失败")
        try:
            with self._session_factory() as session:
                failed_attempts = evaluation_service.reconcile_active_attempts(session, self._jobs, now)
            for attempt_id in failed_attempts:
                logger.warning("评估 attempt %s 因 Job 状态异常被标记为 failed", attempt_id)
        except Exception:
            logger.exception("评估 attempt 巡检失败")
        try:
            with self._session_factory() as session:
                dispatched = evaluation_service.dispatch_queued_attempts(session, self._jobs, self._settings)
            for attempt_id in dispatched:
                logger.info("评估 attempt %s 已创建 Job", attempt_id)
        except Exception:
            logger.exception("评估 attempt 分发失败")

    def stop(self) -> None:
        self._stop_event.set()
