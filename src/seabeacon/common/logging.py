"""Structured JSON logging for SeaBeacon-LEO."""
from __future__ import annotations

import json
import logging
import sys
import time
from typing import Any


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": round(time.time(), 6),
            "level": record.levelname,
            "module": record.name,
            "msg": record.getMessage(),
        }
        extra_data = getattr(record, "data", None)
        if extra_data is not None:
            payload["data"] = extra_data
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def setup_logging(level: str = "INFO", json_output: bool = True) -> logging.Logger:
    """Configure root seabeacon logger with JSON formatting."""
    logger = logging.getLogger("seabeacon")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not logger.handlers:
        handler = logging.StreamHandler()
        if json_output:
            handler.setFormatter(JsonFormatter())
        else:
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
    else:
        for h in logger.handlers:
            if isinstance(h, logging.StreamHandler) and getattr(h.stream, "closed", False):
                h.setStream(sys.stderr)
    logger.propagate = False
    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the seabeacon hierarchy."""
    if not name.startswith("seabeacon"):
        name = f"seabeacon.{name}"
    return logging.getLogger(name)
