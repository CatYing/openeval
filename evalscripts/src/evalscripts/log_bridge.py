import logging
import threading
from typing import Any

from evalscripts.callback import log_event

LEVEL_NAMES = {
    logging.DEBUG: "debug",
    logging.INFO: "info",
    logging.WARNING: "warning",
    logging.ERROR: "error",
    logging.CRITICAL: "error",
}


class CallbackLogHandler(logging.Handler):
    # 缓冲 evalscope 的日志记录，由主线程定期批量发送到后端
    def __init__(self, source: str, stage_getter) -> None:
        super().__init__(level=logging.INFO)
        self._source = source
        self._stage_getter = stage_getter
        self._lock = threading.Lock()
        self._buffer: list[dict[str, Any]] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if record.exc_info:
            message = f"{message}\n{logging.Formatter().formatException(record.exc_info)}"
        level = LEVEL_NAMES.get(record.levelno, "info")
        with self._lock:
            self._buffer.append(log_event(level, message, self._stage_getter(), self._source))

    def drain(self) -> list[dict[str, Any]]:
        with self._lock:
            events = self._buffer
            self._buffer = []
        return events


def attach_to_evalscope(handler: logging.Handler) -> list[logging.Logger]:
    # evalscope 的每个 logger 都关闭了 propagate，需要逐个挂载
    attached: list[logging.Logger] = []
    for name, logger in list(logging.Logger.manager.loggerDict.items()):
        if not isinstance(logger, logging.Logger):
            continue
        if name == "evalscope" or name.startswith("evalscope."):
            logger.addHandler(handler)
            attached.append(logger)
    if not attached:
        raise RuntimeError("没有找到 evalscope 的 logger，请先导入 evalscope")
    return attached
