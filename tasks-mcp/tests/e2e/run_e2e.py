"""Human-style end-to-end driver for tasks-mcp.

Runs through the conversational flow specified in the implementation plan
(Phase 5), captures every request/response into transcripts/, and asserts
the contract holds. Uses the official MCP Python client over streamable
HTTP — the same transport a real LLM agent would use.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

URL = "http://127.0.0.1:8765/mcp"
TRANSCRIPT_DIR = Path(__file__).parent / "transcripts"


def record(name: str, payload: dict[str, Any]) -> None:
    TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
    (TRANSCRIPT_DIR / f"{name}.json").write_text(json.dumps(payload, indent=2, default=str))


def _data(result) -> dict:
    """Pull the structured payload out of an MCP CallToolResult.

    FastMCP returns dicts as TextContent JSON when no output schema is
    declared; structuredContent is None in that case.
    """
    sc = result.structuredContent
    if isinstance(sc, dict):
        if "result" in sc and "ok" not in sc:
            return sc["result"]
        return sc
    if result.content:
        first = result.content[0]
        text = getattr(first, "text", None)
        if text:
            return json.loads(text)
    raise AssertionError(f"no payload in result: {result}")


async def call(session: ClientSession, name: str, args: dict[str, Any], slug: str) -> dict:
    result = await session.call_tool(name, args)
    payload = _data(result)
    record(slug, {"tool": name, "args": args, "response": payload})
    return payload


def assert_ok(payload: dict, slug: str) -> dict:
    assert payload.get("ok") is True, f"[{slug}] expected ok, got {payload}"
    return payload["data"]


def assert_err(payload: dict, code: str, slug: str) -> None:
    assert payload.get("ok") is False, f"[{slug}] expected error, got {payload}"
    assert payload["error"]["code"] == code, (
        f"[{slug}] expected code={code}, got {payload['error']}"
    )


async def main() -> int:
    async with streamablehttp_client(URL) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # --- 0. tool discovery ----------------------------------------
            tools = await session.list_tools()
            tool_names = sorted(t.name for t in tools.tools)
            record("00_tools", {"tools": tool_names})
            expected = {
                "add_task",
                "reschedule_task",
                "snooze_task",
                "complete_task",
                "cancel_task",
                "book_time_for_task",
                "my_tasks",
            }
            assert expected.issubset(set(tool_names)), tool_names

            # --- 1. add_task with a reminder ------------------------------
            p = await call(
                session,
                "add_task",
                {
                    "title": "Call dentist",
                    "user_id": "alice",
                    "due_at": "2026-05-09T15:00:00Z",
                    "remind_at": "2026-05-09T14:55:00Z",
                },
                "01_add_task",
            )
            t = assert_ok(p, "01")
            assert t["due_at"].endswith("Z")
            assert t["reminder_id"] is not None
            dentist_id = t["task_id"]

            # --- 2. my_tasks default (open) -------------------------------
            p = await call(
                session, "my_tasks", {"user_id": "alice", "filter": "open"}, "02_my_tasks_open"
            )
            ts = assert_ok(p, "02")
            assert any(x["task_id"] == dentist_id for x in ts), ts

            # --- 3. snooze by fuzzy ref + ISO duration --------------------
            p = await call(
                session,
                "snooze_task",
                {"task_ref": "dentist", "for_duration": "PT1H", "user_id": "alice"},
                "03_snooze",
            )
            t = assert_ok(p, "03")
            assert t["due_at"].startswith("2026-05-09T16:00:00")

            # --- 4. complete_task -----------------------------------------
            p = await call(
                session,
                "complete_task",
                {"task_ref": "dentist", "user_id": "alice"},
                "04_complete",
            )
            t = assert_ok(p, "04")
            assert t["status"] == "done"
            assert t["completed_at"] is not None

            # --- 5. idempotency on add_task -------------------------------
            args = {
                "title": "Pay rent",
                "user_id": "alice",
                "idempotency_key": "rent-2026-05",
            }
            p1 = await call(session, "add_task", args, "05a_idem_first")
            p2 = await call(session, "add_task", args, "05b_idem_second")
            id1 = assert_ok(p1, "05a")["task_id"]
            id2 = assert_ok(p2, "05b")["task_id"]
            assert id1 == id2, (id1, id2)

            # --- 6. cross-user isolation ----------------------------------
            await call(
                session,
                "add_task",
                {"title": "Bob private", "user_id": "bob"},
                "06a_bob_add",
            )
            p = await call(
                session,
                "my_tasks",
                {"user_id": "alice"},
                "06b_alice_list",
            )
            alice_titles = [x["title"] for x in assert_ok(p, "06b")]
            assert "Bob private" not in alice_titles, alice_titles

            p = await call(
                session,
                "my_tasks",
                {"user_id": "bob"},
                "06c_bob_list",
            )
            bob_titles = [x["title"] for x in assert_ok(p, "06c")]
            assert bob_titles == ["Bob private"], bob_titles

            # --- 7. bad input: non-UTC datetime ---------------------------
            p = await call(
                session,
                "add_task",
                {
                    "title": "bad",
                    "user_id": "alice",
                    "due_at": "2026-05-09T15:00:00+05:00",
                },
                "07_bad_time",
            )
            assert_err(p, "bad_time", "07")

            # --- 8. ambiguous fuzzy ref -----------------------------------
            await call(
                session,
                "add_task",
                {"title": "Buy milk", "user_id": "alice"},
                "08a_milk1",
            )
            await call(
                session,
                "add_task",
                {"title": "Buy milkshake", "user_id": "alice"},
                "08b_milk2",
            )
            p = await call(
                session,
                "complete_task",
                {"task_ref": "milk", "user_id": "alice"},
                "08c_ambiguous",
            )
            assert_err(p, "ambiguous_ref", "08")

            # --- 9. default user fallback ---------------------------------
            p = await call(
                session,
                "add_task",
                {"title": "no user given"},
                "09_default_user",
            )
            t = assert_ok(p, "09")
            assert t["user_id"] == "default", t

            # --- 10. book_time_for_task -----------------------------------
            await call(
                session,
                "add_task",
                {"title": "Doctor visit", "user_id": "alice"},
                "10a_doctor_add",
            )
            p = await call(
                session,
                "book_time_for_task",
                {
                    "task_ref": "Doctor visit",
                    "start": "2026-05-12T10:00:00Z",
                    "end": "2026-05-12T11:00:00Z",
                    "remind_minutes_before": 30,
                    "user_id": "alice",
                },
                "10b_book",
            )
            t = assert_ok(p, "10")
            assert t["booking_id"] is not None
            assert t["reminder_id"] is not None

    print("E2E PASSED — transcripts in", TRANSCRIPT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
