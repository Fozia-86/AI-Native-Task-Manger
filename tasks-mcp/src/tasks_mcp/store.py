"""In-memory TaskStore per §5b."""
from __future__ import annotations

import asyncio

from .models import Task


class TaskStore:
    def __init__(self) -> None:
        # keyed by (user_id, task_id) so cross-user lookups are structurally impossible
        self._tasks: dict[tuple[str, str], Task] = {}
        self._lock = asyncio.Lock()

    async def create(self, task: Task) -> Task:
        async with self._lock:
            self._tasks[(task.user_id, task.task_id)] = task
            return task

    async def get(self, user_id: str, task_id: str) -> Task | None:
        async with self._lock:
            return self._tasks.get((user_id, task_id))

    async def list(self, user_id: str) -> list[Task]:
        async with self._lock:
            return [t for (u, _), t in self._tasks.items() if u == user_id]

    async def update(self, task: Task) -> Task:
        async with self._lock:
            self._tasks[(task.user_id, task.task_id)] = task
            return task

    async def delete(self, user_id: str, task_id: str) -> bool:
        async with self._lock:
            return self._tasks.pop((user_id, task_id), None) is not None

    async def find_by_idempotency_key(
        self, user_id: str, key: str
    ) -> Task | None:
        async with self._lock:
            for (u, _), t in self._tasks.items():
                if u == user_id and t.idempotency_key == key:
                    return t
            return None
