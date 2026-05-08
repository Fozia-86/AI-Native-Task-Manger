"""Pydantic models per §4a."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, field_validator

TaskStatus = Literal["open", "done", "cancelled"]
ReminderStatus = Literal["scheduled", "fired", "cancelled"]
BookingStatus = Literal["booked", "cancelled"]
TaskFilter = Literal["all", "open", "done", "overdue", "due_today"]

DEFAULT_USER_ID = "default"


def _utc_only(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset().total_seconds() != 0:
        raise ValueError("datetime must be UTC (tzinfo=UTC)")
    return value


class Task(BaseModel):
    task_id: str
    user_id: str
    title: str
    description: str | None = None
    status: TaskStatus = "open"
    due_at: datetime | None = None
    created_at: datetime
    completed_at: datetime | None = None
    reminder_id: str | None = None
    booking_id: str | None = None
    idempotency_key: str | None = None

    @field_validator("due_at", "created_at", "completed_at")
    @classmethod
    def _check_utc(cls, v: datetime | None) -> datetime | None:
        return _utc_only(v)


class Reminder(BaseModel):
    reminder_id: str
    user_id: str
    task_id: str
    fire_at: datetime
    status: ReminderStatus = "scheduled"

    @field_validator("fire_at")
    @classmethod
    def _check_utc(cls, v: datetime) -> datetime:
        return _utc_only(v)


class Booking(BaseModel):
    booking_id: str
    user_id: str
    task_id: str
    start: datetime
    end: datetime
    status: BookingStatus = "booked"

    @field_validator("start", "end")
    @classmethod
    def _check_utc(cls, v: datetime) -> datetime:
        return _utc_only(v)


class ToolResult(BaseModel):
    """Wrapper for tool responses per §4c. Used by the MCP server layer."""

    ok: bool = True
    data: Any = None
    error: dict[str, Any] | None = None
