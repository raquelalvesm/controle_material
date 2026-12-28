from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler, SysLogHandler
from typing import Any

from app.core.config import DATA_DIR, settings


def setup_logging() -> logging.Logger:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger("patrimonio_os")
    if log.handlers:
        return log

    log.setLevel(logging.INFO)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        DATA_DIR / "app.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)

    log.addHandler(file_handler)
    log.addHandler(stream_handler)

    if settings.SIEM_SYSLOG_HOST.strip():
        try:
            syslog_handler = SysLogHandler(
                address=(settings.SIEM_SYSLOG_HOST.strip(), int(settings.SIEM_SYSLOG_PORT))
            )
            syslog_handler.setFormatter(logging.Formatter("patrimonio_os: %(message)s"))
            log.addHandler(syslog_handler)
        except Exception as exc:
            log.warning("Não foi possível inicializar SysLogHandler SIEM: %s", exc)

    return log


logger = setup_logging()


def log_siem_event(event: dict[str, Any]) -> None:
    """Emite evento estruturado em JSON (consumível por SIEM/ELK/Splunk)."""
    try:
        logger.info("AUDIT_JSON %s", json.dumps(event, ensure_ascii=False))
    except Exception:
        pass
