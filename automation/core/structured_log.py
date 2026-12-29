"""Helper minimalista de log estruturado JSON com correlation_id e redação estendida."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import re
import sys
from typing import Any, TextIO
import uuid

_AFFILIATE_KEY_SUBSTRINGS = (
    "affiliate_url",
    "affiliate_link",
)

_SENSITIVE_ID_KEYS = frozenset(
    {
        "target_account_id",
        "account_id",
    }
)

_AFFILIATE_URL_RE = re.compile(
    r"https?://[^\s\"'<>]*[?&](?:tag|aff_id|ref|affiliate_id)=[^\s\"'<>]*",
    re.IGNORECASE,
)

_ABS_POSIX_PATH_RE = re.compile(r"(?<!\w)/(?:home|Users|root|tmp|var|etc|opt)/[^\s\"',;]+")
_ABS_WIN_PATH_RE = re.compile(r"[A-Za-z]:\\[^\s\"',;]+")
_LONG_NUMERIC_ID_RE = re.compile(r"\b\d{9,}\b")


def new_correlation_id() -> str:
    """Gera identificador curto e único para rastreabilidade operacional."""
    return uuid.uuid4().hex[:12]


def _redact_text_observability(text: str) -> str:
    result = _AFFILIATE_URL_RE.sub("[REDACTED_AFFILIATE_URL]", text)
    result = _ABS_POSIX_PATH_RE.sub("[REDACTED_PATH]", result)
    result = _ABS_WIN_PATH_RE.sub("[REDACTED_PATH]", result)
    result = _LONG_NUMERIC_ID_RE.sub("[REDACTED_ID]", result)
    return result


def redact_for_observability(value: Any) -> Any:
    """Aplica redação base e mascaramento complementar para logs e diagnóstico."""
    from automation.core._dashboard_collector import redact_secrets

    base_redacted = redact_secrets(value)
    if isinstance(base_redacted, dict):
        result: dict[str, Any] = {}
        for key, item in base_redacted.items():
            key_str = str(key)
            key_lower = key_str.lower()
            if any(sub in key_lower for sub in _AFFILIATE_KEY_SUBSTRINGS):
                result[key_str] = "[REDACTED_AFFILIATE_URL]"
            elif key_lower in _SENSITIVE_ID_KEYS:
                result[key_str] = "[REDACTED_ID]"
            else:
                result[key_str] = redact_for_observability(item)
        return result
    if isinstance(base_redacted, list):
        return [redact_for_observability(item) for item in base_redacted]
    if isinstance(base_redacted, str):
        return _redact_text_observability(base_redacted)
    return base_redacted


def emit_structured_log(
    event: str,
    *,
    level: str = "INFO",
    correlation_id: str | None = None,
    details: dict[str, Any] | None = None,
    stream: TextIO | None = None,
) -> str:
    """Emite linha JSON estruturada em stderr (ou stream injetado) sem poluir stdout."""
    cid = correlation_id.strip() if isinstance(correlation_id, str) and correlation_id.strip() else new_correlation_id()
    payload: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "level": level.upper(),
        "event": event,
        "correlation_id": cid,
        "details": redact_for_observability(details or {}),
    }
    target_stream = sys.stderr if stream is None else stream
    target_stream.write(json.dumps(payload, ensure_ascii=False) + "\n")
    target_stream.flush()
    return cid
