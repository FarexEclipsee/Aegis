"""Centralized logging setup: colored console output + rotating file
logs under /logs. Call setup_logging() once, at process start, before
anything else logs."""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"

RESET = "\033[0m"
COLORS = {
    logging.DEBUG: "\033[36m",     # cyan
    logging.INFO: "\033[32m",      # green
    logging.WARNING: "\033[33m",   # yellow
    logging.ERROR: "\033[31m",     # red
    logging.CRITICAL: "\033[41m",  # red background
}


class ColorFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        color = COLORS.get(record.levelno, "")
        message = super().format(record)
        if sys.stdout.isatty():
            return f"{color}{message}{RESET}"
        return message


def setup_logging(level: str = "INFO", process_name: str = "bot") -> logging.Logger:
    LOG_DIR.mkdir(exist_ok=True)

    fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    date_fmt = "%Y-%m-%d %H:%M:%S"

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(ColorFormatter(fmt, date_fmt))
    root.addHandler(console)

    file_handler = RotatingFileHandler(
        LOG_DIR / f"{process_name}.log", maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter(fmt, date_fmt))
    root.addHandler(file_handler)

    # discord.py's own logger is chatty at DEBUG; keep it at INFO+ unless
    # the whole app is explicitly set to DEBUG.
    logging.getLogger("discord").setLevel(logging.INFO if level != "DEBUG" else logging.DEBUG)
    logging.getLogger("discord.http").setLevel(logging.WARNING)

    return logging.getLogger("aegis")
