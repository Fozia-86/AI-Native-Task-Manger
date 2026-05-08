"""In-process Reminders and Bookings stores per §5a."""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime

from .models import Booking, Reminder


class Reminders:
    def __init__(self) -> None:
        self._items: dict[str, Reminder] = {}
        self._lock = asyncio.Lock()

    async def schedule(
        self, user_id: str, task_id: str, fire_at: datetime
    ) -> Reminder:
        r = Reminder(
            reminder_id=str(uuid.uuid4()),
            user_id=user_id,
            task_id=task_id,
            fire_at=fire_at,
            status="scheduled",
        )
        async with self._lock:
            self._items[r.reminder_id] = r
        return r

    async def reschedule(self, reminder_id: str, fire_at: datetime) -> Reminder:
        async with self._lock:
            r = self._items[reminder_id]
            r.fire_at = fire_at
            return r

    async def cancel(self, reminder_id: str | None) -> None:
        if reminder_id is None:
            return
        async with self._lock:
            r = self._items.get(reminder_id)
            if r is not None:
                r.status = "cancelled"

    async def get(self, reminder_id: str) -> Reminder | None:
        async with self._lock:
            return self._items.get(reminder_id)


class Bookings:
    def __init__(self) -> None:
        self._items: dict[str, Booking] = {}
        self._lock = asyncio.Lock()

    async def create(
        self, user_id: str, task_id: str, start: datetime, end: datetime
    ) -> Booking:
        b = Booking(
            booking_id=str(uuid.uuid4()),
            user_id=user_id,
            task_id=task_id,
            start=start,
            end=end,
            status="booked",
        )
        async with self._lock:
            self._items[b.booking_id] = b
        return b

    async def cancel(self, booking_id: str | None) -> None:
        if booking_id is None:
            return
        async with self._lock:
            b = self._items.get(booking_id)
            if b is not None:
                b.status = "cancelled"

    async def get(self, booking_id: str) -> Booking | None:
        async with self._lock:
            return self._items.get(booking_id)
