"""End-to-end verb behavior + side-effect contract per §3d / §5d."""
import pytest

from tasks_mcp.tools import Tools
from tasks_mcp.store import TaskStore
from tasks_mcp.side_effects import Reminders, Bookings
from tasks_mcp.errors import ToolError


@pytest.fixture
def tools():
    return Tools(store=TaskStore(), reminders=Reminders(), bookings=Bookings())


# add_task ---------------------------------------------------------------

async def test_add_task_minimal(tools):
    t = await tools.add_task(title="Call dentist", user_id="alice")
    assert t.title == "Call dentist"
    assert t.user_id == "alice"
    assert t.status == "open"


async def test_add_task_default_user(tools):
    t = await tools.add_task(title="No user given")
    assert t.user_id == "default"


async def test_add_task_with_remind_schedules_reminder(tools):
    t = await tools.add_task(
        title="Take meds",
        user_id="alice",
        due_at="2026-05-09T12:00:00Z",
        remind_at="2026-05-09T11:55:00Z",
    )
    assert t.reminder_id is not None
    r = await tools.reminders.get(t.reminder_id)
    assert r.status == "scheduled"


async def test_add_task_rejects_non_utc(tools):
    with pytest.raises(ToolError) as exc:
        await tools.add_task(title="x", due_at="2026-05-09T12:00:00+05:00")
    assert exc.value.code == "bad_time"


# idempotency ------------------------------------------------------------

async def test_add_task_idempotent(tools):
    a = await tools.add_task(title="Once", user_id="alice", idempotency_key="k1")
    b = await tools.add_task(title="Once", user_id="alice", idempotency_key="k1")
    assert a.task_id == b.task_id


async def test_idempotency_scoped_per_user(tools):
    a = await tools.add_task(title="x", user_id="alice", idempotency_key="k1")
    b = await tools.add_task(title="x", user_id="bob", idempotency_key="k1")
    assert a.task_id != b.task_id


# reschedule -------------------------------------------------------------

async def test_reschedule_updates_due_and_reminder(tools):
    t = await tools.add_task(
        title="Meet",
        user_id="alice",
        due_at="2026-05-09T12:00:00Z",
        remind_at="2026-05-09T11:55:00Z",
    )
    updated = await tools.reschedule_task(
        task_ref=t.task_id,
        new_due_at="2026-05-10T12:00:00Z",
        user_id="alice",
    )
    assert updated.due_at.day == 10
    r = await tools.reminders.get(updated.reminder_id)
    assert r.fire_at.day == 10  # reminder shifted by same delta


# snooze -----------------------------------------------------------------

async def test_snooze_for_duration(tools):
    t = await tools.add_task(
        title="x", user_id="alice", due_at="2026-05-09T12:00:00Z"
    )
    out = await tools.snooze_task(
        task_ref=t.task_id, for_duration="PT1H", user_id="alice"
    )
    assert out.due_at.hour == 13


async def test_snooze_requires_one_of(tools):
    t = await tools.add_task(title="x", user_id="alice")
    with pytest.raises(ToolError) as exc:
        await tools.snooze_task(task_ref=t.task_id, user_id="alice")
    assert exc.value.code == "bad_input"


# complete ---------------------------------------------------------------

async def test_complete_cancels_reminder(tools):
    t = await tools.add_task(
        title="x",
        user_id="alice",
        due_at="2026-05-09T12:00:00Z",
        remind_at="2026-05-09T11:55:00Z",
    )
    done = await tools.complete_task(task_ref=t.task_id, user_id="alice")
    assert done.status == "done"
    assert done.completed_at is not None
    r = await tools.reminders.get(t.reminder_id)
    assert r.status == "cancelled"


async def test_complete_idempotent(tools):
    t = await tools.add_task(title="x", user_id="alice")
    a = await tools.complete_task(task_ref=t.task_id, user_id="alice")
    b = await tools.complete_task(task_ref=t.task_id, user_id="alice")
    assert a.completed_at == b.completed_at


# cancel -----------------------------------------------------------------

async def test_cancel_deletes_task_and_cancels_reminder(tools):
    t = await tools.add_task(
        title="x",
        user_id="alice",
        remind_at="2026-05-09T11:55:00Z",
        due_at="2026-05-09T12:00:00Z",
    )
    await tools.cancel_task(task_ref=t.task_id, user_id="alice")
    assert await tools.store.get("alice", t.task_id) is None
    r = await tools.reminders.get(t.reminder_id)
    assert r.status == "cancelled"


# book -------------------------------------------------------------------

async def test_book_creates_booking_and_reminder(tools):
    t = await tools.add_task(title="dentist", user_id="alice")
    out = await tools.book_time_for_task(
        task_ref=t.task_id,
        start="2026-05-09T15:00:00Z",
        end="2026-05-09T16:00:00Z",
        remind_minutes_before=15,
        user_id="alice",
    )
    assert out.booking_id is not None
    b = await tools.bookings.get(out.booking_id)
    assert b.status == "booked"
    r = await tools.reminders.get(out.reminder_id)
    assert r.fire_at.hour == 14 and r.fire_at.minute == 45


# my_tasks ---------------------------------------------------------------

async def test_my_tasks_filter_open(tools):
    a = await tools.add_task(title="open one", user_id="alice")
    b = await tools.add_task(title="done one", user_id="alice")
    await tools.complete_task(task_ref=b.task_id, user_id="alice")
    open_only = await tools.my_tasks(user_id="alice", filter="open")
    assert {t.task_id for t in open_only} == {a.task_id}


async def test_my_tasks_isolated_by_user(tools):
    await tools.add_task(title="alice task", user_id="alice")
    await tools.add_task(title="bob task", user_id="bob")
    bob = await tools.my_tasks(user_id="bob")
    assert len(bob) == 1 and bob[0].title == "bob task"


async def test_my_tasks_default_user(tools):
    await tools.add_task(title="default task")
    out = await tools.my_tasks()
    assert len(out) == 1


# fuzzy ref propagates ---------------------------------------------------

async def test_complete_by_fuzzy_title(tools):
    t = await tools.add_task(title="Call dentist tomorrow", user_id="alice")
    done = await tools.complete_task(task_ref="dentist", user_id="alice")
    assert done.task_id == t.task_id
