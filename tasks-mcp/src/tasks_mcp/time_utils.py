"""UTC-only time handling per §3f."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .errors import ToolError

_ISO_DURATION_RE = re.compile(
    r"^P"
    r"(?:(?P<days>\d+)D)?"
    r"(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)


def now_utc() -> datetime:
    return datetime.now(tz=timezone.utc)


def parse_utc(value: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ToolError(
            "bad_time",
            "datetime must be UTC ISO 8601 ending with 'Z'",
            {"value": value},
        )
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as e:
        raise ToolError(
            "bad_time", f"invalid datetime: {e}", {"value": value}
        ) from e
    return dt.astimezone(timezone.utc)


def format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        raise ToolError("bad_time", "naive datetime cannot be formatted")
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_nl_time(text: str, tz: str | None) -> datetime:
    """Minimal natural-language time parser.

    Accepts "YYYY-MM-DD HH:MM" or "YYYY-MM-DDTHH:MM" interpreted in the
    caller-supplied tz, returns UTC. The server never guesses tz — §3f.
    """
    if tz is None:
        raise ToolError(
            "bad_time",
            "tz argument is required to parse natural-language times",
        )
    try:
        zone = ZoneInfo(tz)
    except ZoneInfoNotFoundError as e:
        raise ToolError("bad_time", f"unknown tz: {tz}") from e
    normalized = text.strip().replace("T", " ")
    try:
        local = datetime.strptime(normalized, "%Y-%m-%d %H:%M")
    except ValueError as e:
        raise ToolError(
            "bad_time",
            f"could not parse '{text}'; expected YYYY-MM-DD HH:MM",
        ) from e
    return local.replace(tzinfo=zone).astimezone(timezone.utc)


def parse_duration(value: str | int | float) -> timedelta:
    if isinstance(value, (int, float)):
        return timedelta(seconds=float(value))
    if not isinstance(value, str):
        raise ToolError("bad_time", "duration must be ISO 8601 string or seconds")
    m = _ISO_DURATION_RE.match(value)
    if not m or value == "P":
        raise ToolError(
            "bad_time",
            f"duration '{value}' is not ISO 8601 (e.g. PT2H, P1D)",
        )
    parts = {k: int(v) for k, v in m.groupdict(default="0").items()}
    return timedelta(
        days=parts["days"],
        hours=parts["hours"],
        minutes=parts["minutes"],
        seconds=parts["seconds"],
    )
