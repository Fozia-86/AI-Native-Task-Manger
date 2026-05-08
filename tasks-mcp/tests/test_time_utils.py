from datetime import datetime, timezone

import pytest

from tasks_mcp.time_utils import (
    parse_utc,
    format_utc,
    now_utc,
    parse_nl_time,
    parse_duration,
)
from tasks_mcp.errors import ToolError


def test_parse_utc_accepts_z_suffix():
    dt = parse_utc("2026-05-08T14:30:00Z")
    assert dt == datetime(2026, 5, 8, 14, 30, tzinfo=timezone.utc)


def test_parse_utc_rejects_offset():
    with pytest.raises(ToolError) as exc:
        parse_utc("2026-05-08T14:30:00+05:00")
    assert exc.value.code == "bad_time"


def test_parse_utc_rejects_naive():
    with pytest.raises(ToolError) as exc:
        parse_utc("2026-05-08T14:30:00")
    assert exc.value.code == "bad_time"


def test_format_utc_emits_z():
    dt = datetime(2026, 5, 8, 14, 30, tzinfo=timezone.utc)
    assert format_utc(dt) == "2026-05-08T14:30:00Z"


def test_now_utc_is_aware_utc():
    n = now_utc()
    assert n.tzinfo is timezone.utc


def test_parse_nl_time_requires_tz():
    with pytest.raises(ToolError) as exc:
        parse_nl_time("tomorrow 5pm", tz=None)
    assert exc.value.code == "bad_time"


def test_parse_nl_time_returns_utc():
    # 5pm Los Angeles in May (PDT, UTC-7) → 00:00 UTC next day
    dt = parse_nl_time("2026-05-09 17:00", tz="America/Los_Angeles")
    assert dt.tzinfo is timezone.utc
    assert dt == datetime(2026, 5, 10, 0, 0, tzinfo=timezone.utc)


def test_parse_duration_iso():
    assert parse_duration("PT2H").total_seconds() == 7200
    assert parse_duration("P1D").total_seconds() == 86400


def test_parse_duration_seconds_int():
    assert parse_duration(3600).total_seconds() == 3600


def test_parse_duration_rejects_freeform():
    with pytest.raises(ToolError) as exc:
        parse_duration("2h")
    assert exc.value.code == "bad_time"
