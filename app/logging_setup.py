"""Structured logging setup with automatic secret redaction."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

SECRET_PATTERNS = [
    re.compile(
        r'(?i)"?(password|passwd|secret|client_secret|access_token|refresh_token|id_token|api_key)"?\s*[:=]\s*(["\']?)[^\s,"\'\}]+\2'
    ),
    re.compile(r'(?i)"token"\s*:\s*"[^"]+"'),
    re.compile(r"(?i)Bearer\s+[A-Za-z0-9\-._~+/]+=*"),
    re.compile(r"GOCSPX-[A-Za-z0-9_\-]+"),
    re.compile(r"ya29\.[A-Za-z0-9_\-\.]+"),
    re.compile(r"1//[A-Za-z0-9_\-]{6,}"),
]


def redact_sensitive_text(text: str) -> str:
    """Redact credentials, tokens, and secrets from arbitrary log strings."""
    sanitized = text
    for idx, pattern in enumerate(SECRET_PATTERNS):
        if idx == 0:
            sanitized = pattern.sub(r"\1=[REDACTED]", sanitized)
        elif idx == 1:
            sanitized = pattern.sub('"token": "[REDACTED]"', sanitized)
        elif idx == 2:
            sanitized = pattern.sub("Bearer [REDACTED]", sanitized)
        else:
            sanitized = pattern.sub("[REDACTED_SECRET]", sanitized)
    return sanitized


class SecretRedactionFilter(logging.Filter):
    """Logging filter that strips sensitive tokens before writing handlers."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if record.args:
            redacted_args = []
            for arg in record.args if isinstance(record.args, tuple) else (record.args,):
                if isinstance(arg, str):
                    redacted_args.append(redact_sensitive_text(arg))
                else:
                    redacted_args.append(arg)
            record.args = tuple(redacted_args)
        return True


class JsonLineFormatter(logging.Formatter):
    """Structured JSONL log formatter."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive_text(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = redact_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(logs_dir: Path, level: int = logging.INFO) -> logging.Logger:
    """Configure root VORTEX loggers cleanly without duplicating handlers."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    root_logger = logging.getLogger("vortex")
    root_logger.disabled = False
    root_logger.setLevel(level)
    root_logger.propagate = False

    for existing in list(root_logger.handlers):
        existing.close()
        root_logger.removeHandler(existing)

    redactor = SecretRedactionFilter()

    text_handler = RotatingFileHandler(
        logs_dir / "vortex.log",
        maxBytes=2 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    text_handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"))
    text_handler.addFilter(redactor)

    json_handler = RotatingFileHandler(
        logs_dir / "vortex.jsonl",
        maxBytes=2 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    json_handler.setFormatter(JsonLineFormatter())
    json_handler.addFilter(redactor)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"))
    stream_handler.addFilter(redactor)

    root_logger.addHandler(text_handler)
    root_logger.addHandler(json_handler)
    root_logger.addHandler(stream_handler)
    return root_logger
