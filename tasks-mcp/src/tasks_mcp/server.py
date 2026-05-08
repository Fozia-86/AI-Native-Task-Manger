"""FastMCP server wiring per §1 (transport) and §5e (runtime)."""
from __future__ import annotations

import argparse
import logging
import signal

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from .errors import ToolError
from .models import TaskFilter
from .side_effects import Bookings, Reminders
from .store import TaskStore
from .tools import Tools

logger = logging.getLogger(__name__)


def _ok(data) -> dict:
    if hasattr(data, "model_dump"):
        return {"ok": True, "data": data.model_dump(mode="json")}
    if isinstance(data, list):
        return {
            "ok": True,
            "data": [d.model_dump(mode="json") for d in data],
        }
    return {"ok": True, "data": data}


def _err(e: ToolError) -> dict:
    return {"ok": False, "error": e.to_model().model_dump(mode="json")}


def build_mcp() -> FastMCP:
    mcp = FastMCP("tasks-mcp", stateless_http=True, json_response=True)
    tools = Tools(store=TaskStore(), reminders=Reminders(), bookings=Bookings())

    @mcp.tool()
    async def add_task(
        title: str,
        user_id: str | None = None,
        due_at: str | None = None,
        remind_at: str | None = None,
        description: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict:
        """Create a task. Times are UTC ISO 8601 (e.g. 2026-05-09T12:00:00Z).
        user_id is optional; missing → 'default'. idempotency_key makes retries
        safe — same key returns the original task."""
        try:
            t = await tools.add_task(
                title=title,
                user_id=user_id,
                due_at=due_at,
                remind_at=remind_at,
                description=description,
                idempotency_key=idempotency_key,
            )
            return _ok(t)
        except ToolError as e:
            return _err(e)

    @mcp.tool()
    async def reschedule_task(
        task_ref: str,
        new_due_at: str,
        user_id: str | None = None,
    ) -> dict:
        """Move a task's due date. task_ref accepts task_id or fuzzy title.
        new_due_at must be UTC ISO 8601. Linked reminders shift by the same delta."""
        try:
            t = await tools.reschedule_task(
                task_ref=task_ref, new_due_at=new_due_at, user_id=user_id
            )
            return _ok(t)
        except ToolError as e:
            return _err(e)

    @mcp.tool()
    async def snooze_task(
        task_ref: str,
        until: str | None = None,
        for_duration: str | None = None,
        user_id: str | None = None,
    ) -> dict:
        """Push a task forward. Supply exactly one of `until` (UTC ISO) or
        `for_duration` (ISO 8601 duration like PT1H, P1D, or seconds)."""
        try:
            t = await tools.snooze_task(
                task_ref=task_ref,
                until=until,
                for_duration=for_duration,
                user_id=user_id,
            )
            return _ok(t)
        except ToolError as e:
            return _err(e)

    @mcp.tool()
    async def complete_task(
        task_ref: str, user_id: str | None = None
    ) -> dict:
        """Mark a task done. Cancels linked reminders and bookings.
        Idempotent — completing twice is a no-op on the second call."""
        try:
            t = await tools.complete_task(task_ref=task_ref, user_id=user_id)
            return _ok(t)
        except ToolError as e:
            return _err(e)

    @mcp.tool()
    async def cancel_task(
        task_ref: str, user_id: str | None = None
    ) -> dict:
        """Delete a task and cancel its linked reminders/bookings."""
        try:
            t = await tools.cancel_task(task_ref=task_ref, user_id=user_id)
            return _ok(t)
        except ToolError as e:
            return _err(e)

    @mcp.tool()
    async def book_time_for_task(
        task_ref: str,
        start: str,
        end: str,
        remind_minutes_before: int | None = None,
        user_id: str | None = None,
    ) -> dict:
        """Create a calendar booking linked to a task. start/end are UTC ISO 8601.
        If remind_minutes_before is set, schedules a reminder that many minutes
        before start."""
        try:
            t = await tools.book_time_for_task(
                task_ref=task_ref,
                start=start,
                end=end,
                remind_minutes_before=remind_minutes_before,
                user_id=user_id,
            )
            return _ok(t)
        except ToolError as e:
            return _err(e)

    @mcp.tool()
    async def my_tasks(
        user_id: str | None = None,
        filter: TaskFilter = "all",
        limit: int | None = None,
    ) -> dict:
        """List tasks for the user. filter ∈ {all, open, done, overdue, due_today}.
        Results are scoped to user_id (default='default') — never crosses users."""
        try:
            ts = await tools.my_tasks(
                user_id=user_id, filter=filter, limit=limit
            )
            return _ok(ts)
        except ToolError as e:
            return _err(e)

    @mcp.custom_route("/healthz", methods=["GET"])
    async def healthz(_: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    @mcp.custom_route("/readyz", methods=["GET"])
    async def readyz(_: Request) -> JSONResponse:
        return JSONResponse({"status": "ready"})

    @mcp.custom_route("/", methods=["GET"])
    async def root(_: Request) -> JSONResponse:
        return JSONResponse(
            {
                "service": "tasks-mcp",
                "version": "0.1.0",
                "transport": "streamable-http",
                "mcp_endpoint": "/mcp",
                "health": {"liveness": "/healthz", "readiness": "/readyz"},
                "tools": [
                    "add_task",
                    "reschedule_task",
                    "snooze_task",
                    "complete_task",
                    "cancel_task",
                    "book_time_for_task",
                    "my_tasks",
                ],
                "note": "This is an MCP server, not a web UI. Connect with an MCP client at /mcp.",
            }
        )

    return mcp


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    mcp = build_mcp()
    mcp.settings.host = host
    mcp.settings.port = port

    def _shutdown(signum, _frame):
        logger.info("received signal %s; shutting down", signum)

    signal.signal(signal.SIGTERM, _shutdown)
    mcp.run(transport="streamable-http")


def main() -> None:
    p = argparse.ArgumentParser(prog="tasks-mcp")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="run the MCP server")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    args = p.parse_args()
    if args.cmd == "serve":
        serve(host=args.host, port=args.port)
