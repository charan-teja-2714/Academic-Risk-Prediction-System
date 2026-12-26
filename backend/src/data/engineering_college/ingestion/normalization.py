"""Pure, meaning-preserving normalization utilities (never fabricate zeros or dates)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
from enum import Enum
from typing import Any, TypeVar

E = TypeVar("E", bound=Enum)

CODE_RE = re.compile(r"^[A-Z0-9_-]{2,32}$")
COMPONENT_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
ANON_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
ACADEMIC_YEAR_RE = re.compile(r"^(\d{4})-(\d{2}|\d{4})$")
ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
ISO_TS_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?(Z|[+-]\d{2}:\d{2})?$")

BLANK_SENTINELS = frozenset({""})


class NormalizationError(ValueError):
    """Raised when a raw value cannot be safely normalized without inventing data."""

    def __init__(self, code: str, message: str, suggestion: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.suggestion = suggestion


def is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str):
        return value.strip() in BLANK_SENTINELS
    return False


def normalize_text(value: Any) -> str | None:
    if is_blank(value):
        return None
    return str(value).strip()


def normalize_code(value: Any, *, pattern: re.Pattern[str] = CODE_RE, label: str = "code") -> str | None:
    if is_blank(value):
        return None
    if isinstance(value, bool):
        raise NormalizationError("SCHEMA_INVALID_FORMAT", f"Invalid {label}: boolean is not allowed.", "Provide a valid alphanumeric code.")
    text = str(value).strip()
    if not pattern.match(text):
        raise NormalizationError(
            "SCHEMA_INVALID_FORMAT",
            f"Invalid {label} format; does not match {pattern.pattern}.",
            f"Use only allowed characters matching {pattern.pattern}.",
        )
    return text


def normalize_identifier(value: Any) -> str | None:
    if is_blank(value):
        return None
    if isinstance(value, bool):
        raise NormalizationError("SCHEMA_INVALID_FORMAT", "anonymous_student_id cannot be a boolean.", "Provide a pseudonymized token.")
    text = str(value).strip()
    # Caller runs PII screening before/alongside format checks.
    if not ANON_ID_RE.match(text):
        raise NormalizationError(
            "SCHEMA_INVALID_FORMAT",
            "anonymous_student_id must be 4–64 characters (letters, digits, '_' or '-').",
            "Provide a pseudonymized token with no spaces, emails, or personal identifiers.",
        )
    return text


def normalize_bool(value: Any) -> bool | None:
    if is_blank(value):
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low == "true":
            return True
        if low == "false":
            return False
    raise NormalizationError(
        "SCHEMA_INVALID_FORMAT",
        f"Invalid boolean value '{value}'; expected TRUE or FALSE.",
        "Enter TRUE or FALSE (or leave blank if optional).",
    )


def normalize_int(value: Any) -> int | None:
    if is_blank(value):
        return None
    if isinstance(value, bool):
        raise NormalizationError("SCHEMA_INVALID_FORMAT", "Expected an integer, got boolean.", "Enter a whole number.")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return int(value)
        raise NormalizationError("SCHEMA_INVALID_FORMAT", f"Expected a whole number, got {value}.", "Enter an integer value.")
    if isinstance(value, str):
        text = value.strip()
        try:
            num = float(text)
            if math.isfinite(num) and num.is_integer() and "." not in text:
                return int(text)
        except ValueError:
            pass
    raise NormalizationError("SCHEMA_INVALID_FORMAT", f"Invalid integer value '{value}'.", "Enter a whole number.")


def normalize_number(value: Any) -> float | None:
    if is_blank(value):
        return None
    if isinstance(value, bool):
        raise NormalizationError("SCHEMA_INVALID_FORMAT", "Expected a number, got boolean.", "Enter a numeric value.")
    if isinstance(value, (int, float)):
        f = float(value)
        if not math.isfinite(f):
            raise NormalizationError("SCHEMA_VALUE_OUT_OF_RANGE", "Numeric value must be finite.", "Enter a valid finite number.")
        return f
    if isinstance(value, str):
        try:
            f = float(value.strip())
            if math.isfinite(f):
                return f
        except ValueError:
            pass
    raise NormalizationError("SCHEMA_INVALID_FORMAT", f"Invalid numeric value '{value}'.", "Enter a valid numeric value.")


def normalize_date(value: Any) -> dt.date | None:
    if is_blank(value):
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        text = value.strip()
        match = ISO_DATE_RE.match(text)
        if match:
            try:
                return dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            except ValueError as exc:
                raise NormalizationError(
                    "SCHEMA_INVALID_DATE",
                    f"Invalid calendar date '{text}'.",
                    "Provide a real calendar date formatted YYYY-MM-DD.",
                ) from exc
        raise NormalizationError(
            "SCHEMA_INVALID_DATE",
            f"Unsupported date format '{text}'; strict ISO-8601 YYYY-MM-DD required.",
            "Format dates unambiguously as YYYY-MM-DD (avoid DD/MM/YYYY or MM/DD/YYYY).",
        )
    raise NormalizationError(
        "SCHEMA_INVALID_DATE",
        f"Invalid date type '{type(value).__name__}'.",
        "Provide a valid date formatted YYYY-MM-DD.",
    )


def normalize_timestamp(value: Any) -> str | None:
    if is_blank(value):
        return None
    if isinstance(value, dt.datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=dt.timezone.utc).isoformat().replace("+00:00", "Z")
        return value.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(value, dt.date):
        return dt.datetime(value.year, value.month, value.day, tzinfo=dt.timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(value, str):
        text = value.strip()
        if ISO_DATE_RE.match(text):
            d = normalize_date(text)
            assert d is not None
            return f"{d.isoformat()}T00:00:00Z"
        if ISO_TS_RE.match(text):
            try:
                parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=dt.timezone.utc)
                return parsed.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
            except ValueError:
                pass
        raise NormalizationError(
            "SCHEMA_INVALID_DATE",
            f"Invalid timestamp '{text}'.",
            "Use ISO-8601 date (YYYY-MM-DD) or UTC timestamp (YYYY-MM-DDTHH:MM:SSZ).",
        )
    raise NormalizationError("SCHEMA_INVALID_DATE", "Invalid timestamp value.", "Use ISO-8601 format.")


def normalize_academic_year(value: Any) -> str | None:
    """Normalize academic year labels such as '2025-2026' or '2025-26' into canonical 'YYYY-YY'."""
    if is_blank(value):
        return None
    text = str(value).strip().replace("/", "-").replace(" ", "")
    match = ACADEMIC_YEAR_RE.match(text)
    if not match:
        raise NormalizationError(
            "SCHEMA_INVALID_FORMAT",
            f"Invalid academic_year '{value}'; expected YYYY-YY or YYYY-YYYY.",
            "Enter a consecutive academic year such as '2025-26'.",
        )
    start_year = int(match.group(1))
    end_part = match.group(2)
    end_year = int(end_part) if len(end_part) == 4 else (start_year // 100) * 100 + int(end_part)
    if end_year != start_year + 1:
        raise NormalizationError(
            "SCHEMA_INVALID_FORMAT",
            f"Non-consecutive academic_year '{value}'.",
            "Use consecutive years such as '2025-26'.",
        )
    return f"{start_year}-{str(end_year)[-2:]}"


def normalize_enum(value: Any, enum_cls: type[E], *, field_label: str) -> E | None:
    if is_blank(value):
        return None
    if isinstance(value, enum_cls):
        return value
    text = str(value).strip().lower()
    for member in enum_cls:
        if member.value.lower() == text:
            return member
    allowed = ", ".join(m.value for m in enum_cls)
    raise NormalizationError(
        "SCHEMA_INVALID_ENUM",
        f"Invalid {field_label} value '{value}'.",
        f"Choose one of: {allowed}.",
    )


def compute_canonical_payload_hash(payload: Any) -> str:
    """Compute a deterministic lowercase SHA-256 hash of a normalized canonical payload.

    NOTE: This is a canonical payload digest — NOT a raw uploaded file SHA-256 (`file_sha256`).
    """
    canonical_json = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

