from datetime import datetime, timezone

import pytest

from tasks_mcp.models import Task
from tasks_mcp.store import TaskStore
from tasks_mcp.refs import resolve_ref
from tasks_mcp.errors import ToolError


def _t(task_id: str, title: str, user: str = "alice") -> Task:
    return Task(
        task_id=task_id,
        user_id=user,
        title=title,
        status="open",
        created_at=datetime(2026, 5, 8, tzinfo=timezone.utc),
    )


async def test_resolve_by_uuid():
    store = TaskStore()
    t = _t("11111111-1111-1111-1111-111111111111", "Call dentist")
    await store.create(t)
    resolved = await resolve_ref(store, "alice", t.task_id)
    assert resolved.task_id == t.task_id


async def test_resolve_exact_title_case_insensitive():
    store = TaskStore()
    await store.create(_t("a", "Call Dentist"))
    r = await resolve_ref(store, "alice", "call dentist")
    assert r.task_id == "a"


async def test_resolve_substring():
    store = TaskStore()
    await store.create(_t("a", "Call dentist tomorrow"))
    r = await resolve_ref(store, "alice", "dentist")
    assert r.task_id == "a"


async def test_resolve_not_found():
    store = TaskStore()
    with pytest.raises(ToolError) as exc:
        await resolve_ref(store, "alice", "ghost")
    assert exc.value.code == "not_found"


async def test_resolve_ambiguous():
    store = TaskStore()
    await store.create(_t("a", "Call dentist Mon"))
    await store.create(_t("b", "Call dentist Tue"))
    with pytest.raises(ToolError) as exc:
        await resolve_ref(store, "alice", "dentist")
    assert exc.value.code == "ambiguous_ref"
    assert len(exc.value.details["candidates"]) == 2


async def test_resolve_does_not_cross_users():
    store = TaskStore()
    await store.create(_t("a", "Call dentist", user="alice"))
    with pytest.raises(ToolError) as exc:
        await resolve_ref(store, "bob", "dentist")
    assert exc.value.code == "not_found"
