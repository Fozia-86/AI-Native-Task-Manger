"""task_ref resolver per §5c."""
from __future__ import annotations

import uuid

from .errors import ToolError
from .models import Task
from .store import TaskStore


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
        return True
    except (ValueError, AttributeError, TypeError):
        return False


async def resolve_ref(store: TaskStore, user_id: str, ref: str) -> Task:
    if not ref or not isinstance(ref, str):
        raise ToolError("bad_input", "task_ref must be a non-empty string")

    if _is_uuid(ref):
        t = await store.get(user_id, ref)
        if t is None:
            raise ToolError(
                "not_found", f"task not found: {ref}", {"ref": ref}
            )
        return t

    tasks = await store.list(user_id)
    needle = ref.casefold()

    exact = [t for t in tasks if t.title.casefold() == needle]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        raise ToolError(
            "ambiguous_ref",
            f"multiple tasks match '{ref}' exactly",
            {"candidates": [{"task_id": t.task_id, "title": t.title} for t in exact]},
        )

    fuzzy = [t for t in tasks if needle in t.title.casefold()]
    if len(fuzzy) == 1:
        return fuzzy[0]
    if len(fuzzy) > 1:
        raise ToolError(
            "ambiguous_ref",
            f"multiple tasks match '{ref}'",
            {"candidates": [{"task_id": t.task_id, "title": t.title} for t in fuzzy]},
        )
    raise ToolError("not_found", f"no task matches '{ref}'", {"ref": ref})
