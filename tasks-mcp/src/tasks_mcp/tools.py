"""Intent verbs per §3c. Each tool completes one human-meaningful unit of
work in a single call, including side effects (§3d/§5d)."""
from __future__ import annotations

import uuid
from datetime import timedelta

from .errors import ToolError
from .models import DEFAULT_USER_ID, Task, TaskFilter
from .refs import resolve_ref
from .side_effects import Bookings, Reminders
from .store import TaskStore
from .time_utils import now_utc, parse_duration, parse_utc


def _user(user_id: str | None) -> str:
    return user_id if user_id else DEFAULT_USER_ID


class Tools:
    def __init__(
        self,
        store: TaskStore,
        reminders: Reminders,
        bookings: Bookings,
    ) -> None:
        self.store = store
        self.reminders = reminders
        self.bookings = bookings

    # ------------------------------------------------------------------
    # add_task
    # ------------------------------------------------------------------
    async def add_task(
        self,
        title: str,
        *,
        user_id: str | None = None,
        due_at: str | None = None,
        remind_at: str | None = None,
        description: str | None = None,
        idempotency_key: str | None = None,
    ) -> Task:
        if not title or not title.strip():
            raise ToolError("bad_input", "title is required")
        uid = _user(user_id)

        if idempotency_key:
            existing = await self.store.find_by_idempotency_key(
                uid, idempotency_key
            )
            if existing is not None:
                return existing

        due_dt = parse_utc(due_at) if due_at else None
        remind_dt = parse_utc(remind_at) if remind_at else None

        task = Task(
            task_id=str(uuid.uuid4()),
            user_id=uid,
            title=title.strip(),
            description=description,
            status="open",
            due_at=due_dt,
            created_at=now_utc(),
            idempotency_key=idempotency_key,
        )
        await self.store.create(task)

        if remind_dt is not None:
            r = await self.reminders.schedule(uid, task.task_id, remind_dt)
            task.reminder_id = r.reminder_id
            await self.store.update(task)

        return task

    # ------------------------------------------------------------------
    # reschedule_task
    # ------------------------------------------------------------------
    async def reschedule_task(
        self,
        task_ref: str,
        new_due_at: str,
        *,
        user_id: str | None = None,
    ) -> Task:
        uid = _user(user_id)
        task = await resolve_ref(self.store, uid, task_ref)
        new_due = parse_utc(new_due_at)

        delta: timedelta | None = None
        if task.due_at is not None:
            delta = new_due - task.due_at

        task.due_at = new_due
        await self.store.update(task)

        if task.reminder_id is not None and delta is not None:
            r = await self.reminders.get(task.reminder_id)
            if r is not None:
                await self.reminders.reschedule(r.reminder_id, r.fire_at + delta)
        return task

    # ------------------------------------------------------------------
    # snooze_task
    # ------------------------------------------------------------------
    async def snooze_task(
        self,
        task_ref: str,
        *,
        until: str | None = None,
        for_duration: str | int | float | None = None,
        user_id: str | None = None,
    ) -> Task:
        if (until is None) == (for_duration is None):
            raise ToolError(
                "bad_input",
                "exactly one of `until` or `for_duration` must be provided",
            )
        uid = _user(user_id)
        task = await resolve_ref(self.store, uid, task_ref)

        base = task.due_at or now_utc()
        if until is not None:
            new_due = parse_utc(until)
        else:
            new_due = base + parse_duration(for_duration)

        delta = new_due - base
        task.due_at = new_due
        await self.store.update(task)

        if task.reminder_id is not None:
            r = await self.reminders.get(task.reminder_id)
            if r is not None:
                await self.reminders.reschedule(r.reminder_id, r.fire_at + delta)
        return task

    # ------------------------------------------------------------------
    # complete_task
    # ------------------------------------------------------------------
    async def complete_task(
        self, task_ref: str, *, user_id: str | None = None
    ) -> Task:
        uid = _user(user_id)
        task = await resolve_ref(self.store, uid, task_ref)
        if task.status == "done":
            return task  # idempotent
        task.status = "done"
        task.completed_at = now_utc()
        await self.store.update(task)
        await self.reminders.cancel(task.reminder_id)
        await self.bookings.cancel(task.booking_id)
        return task

    # ------------------------------------------------------------------
    # cancel_task
    # ------------------------------------------------------------------
    async def cancel_task(
        self, task_ref: str, *, user_id: str | None = None
    ) -> Task:
        uid = _user(user_id)
        task = await resolve_ref(self.store, uid, task_ref)
        await self.reminders.cancel(task.reminder_id)
        await self.bookings.cancel(task.booking_id)
        await self.store.delete(uid, task.task_id)
        task.status = "cancelled"
        return task

    # ------------------------------------------------------------------
    # book_time_for_task
    # ------------------------------------------------------------------
    async def book_time_for_task(
        self,
        task_ref: str,
        start: str,
        end: str,
        *,
        remind_minutes_before: int | None = None,
        user_id: str | None = None,
    ) -> Task:
        uid = _user(user_id)
        task = await resolve_ref(self.store, uid, task_ref)
        s = parse_utc(start)
        e = parse_utc(end)
        if e <= s:
            raise ToolError("bad_input", "end must be after start")

        booking = await self.bookings.create(uid, task.task_id, s, e)
        task.booking_id = booking.booking_id

        if remind_minutes_before is not None:
            fire_at = s - timedelta(minutes=int(remind_minutes_before))
            r = await self.reminders.schedule(uid, task.task_id, fire_at)
            task.reminder_id = r.reminder_id

        await self.store.update(task)
        return task

    # ------------------------------------------------------------------
    # my_tasks
    # ------------------------------------------------------------------
    async def my_tasks(
        self,
        *,
        user_id: str | None = None,
        filter: TaskFilter = "all",
        limit: int | None = None,
    ) -> list[Task]:
        uid = _user(user_id)
        tasks = await self.store.list(uid)
        now = now_utc()

        def keep(t: Task) -> bool:
            if filter == "all":
                return True
            if filter == "open":
                return t.status == "open"
            if filter == "done":
                return t.status == "done"
            if filter == "overdue":
                return t.status == "open" and t.due_at is not None and t.due_at < now
            if filter == "due_today":
                return (
                    t.due_at is not None
                    and t.due_at.date() == now.date()
                )
            return True

        out = [t for t in tasks if keep(t)]
        out.sort(key=lambda t: (t.due_at or t.created_at))
        if limit is not None:
            out = out[: int(limit)]
        return out
