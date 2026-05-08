from datetime import datetime, timezone


from tasks_mcp.models import Task
from tasks_mcp.store import TaskStore


def make_task(user_id: str = "alice", title: str = "test", **extra) -> Task:
    return Task(
        task_id=extra.pop("task_id", "11111111-1111-1111-1111-111111111111"),
        user_id=user_id,
        title=title,
        status="open",
        created_at=datetime(2026, 5, 8, tzinfo=timezone.utc),
        **extra,
    )


async def test_create_and_get():
    store = TaskStore()
    t = make_task()
    created = await store.create(t)
    fetched = await store.get("alice", t.task_id)
    assert created == fetched


async def test_get_unknown_returns_none():
    store = TaskStore()
    assert await store.get("alice", "nope") is None


async def test_user_isolation():
    store = TaskStore()
    t = make_task(user_id="alice")
    await store.create(t)
    assert await store.get("bob", t.task_id) is None
    assert await store.list("bob") == []


async def test_list_returns_only_user_tasks():
    store = TaskStore()
    a = make_task(task_id="a-1", user_id="alice", title="A")
    b = make_task(task_id="b-1", user_id="bob", title="B")
    await store.create(a)
    await store.create(b)
    alice = await store.list("alice")
    assert [t.task_id for t in alice] == ["a-1"]


async def test_update_persists():
    store = TaskStore()
    t = await store.create(make_task())
    t.status = "done"
    await store.update(t)
    assert (await store.get("alice", t.task_id)).status == "done"


async def test_delete_removes():
    store = TaskStore()
    t = await store.create(make_task())
    assert await store.delete("alice", t.task_id) is True
    assert await store.get("alice", t.task_id) is None
    assert await store.delete("alice", t.task_id) is False


async def test_idempotency_lookup():
    store = TaskStore()
    t = make_task()
    t.idempotency_key = "abc"
    await store.create(t)
    found = await store.find_by_idempotency_key("alice", "abc")
    assert found is not None
    assert await store.find_by_idempotency_key("bob", "abc") is None
