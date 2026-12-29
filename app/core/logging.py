
import logging
import os

from logging.handlers import RotatingFileHandler
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
LOG_DIR = BASE_DIR / "logs"


class DefaultFieldsFilter(logging.Filter):

    def filter(self, record):

        defaults = {
            "request_id": "-",
            "method": "-",
            "path": "-",
            "client_ip": "-",
            "status_code": "-",
            "duration_ms": "-",
        }

        for key, value in defaults.items():
            if not hasattr(record, key):
                setattr(record, key, value)

        return True


def setup_logging():

    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    log_format = (
        "%(asctime)s | %(levelname)s | %(name)s | "
        "%(message)s | "
        "request_id=%(request_id)s | "
        "method=%(method)s | "
        "path=%(path)s | "
        "client_ip=%(client_ip)s | "
        "status_code=%(status_code)s | "
        "duration_ms=%(duration_ms)s"
    )

    formatter = logging.Formatter(
        log_format,
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.addFilter(DefaultFieldsFilter())

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Avoid duplicate handlers
    root_logger.handlers.clear()

    root_logger.addHandler(console_handler)

    # Container hosts collect the console stream and don't need writable source files.
    if os.getenv("LOG_TO_FILE", "true").lower() == "true":
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            filename=LOG_DIR / "app.log",
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(DefaultFieldsFilter())
        root_logger.addHandler(file_handler)
