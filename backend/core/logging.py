"""统一日志出口：复用归档的脱敏日志实现。"""

from app_logging import (  # noqa: F401
    configure_logging,
    log_event,
    log_exception,
    logging_status,
    new_request_id,
    shutdown_logging,
)
