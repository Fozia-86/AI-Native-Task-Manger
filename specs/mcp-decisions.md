# MCP Server — Cross-Cutting Decisions

This document records the project-wide MCP design decisions made before any
server-specific work. Server-specific specs (tool surface, schemas, etc.) will
be appended below as separate sections once decided.

Status legend: ✅ Decided · 🟡 Deferred · ⛔ Out of scope (for now)

---

## Decision Index

| #  | Topic                             | Status                   |
|----|-----------------------------------|--------------------------|
| 1  | Transport & deployment shape      | ✅ Decided               |
| 2  | Identity, auth, multi-tenancy     | ⛔ No auth in v1         |
| 3  | Tool surface design               | ✅ Decided               |
| 4  | Schemas & response format         | ✅ Decided               |
| 5  | Versioning & compatibility        | 🟡 Later                 |
| 6  | Observability & ops               | ⛔ Out of scope (v1)     |
| 7  | Reliability & limits              | ⛔ Out of scope (v1)     |
| 8  | Storage & state ownership         | ⛔ Out of scope (v1)     |
| 9  | Security                          | ⛔ Out of scope (v1)     |
| 10 | Testing & evaluation strategy     | 🟡 Later                 |

> v1 = simplest working version. Skipped sections will be revisited before
> production deployment. They are not abandoned — just not blocking the first
> implementation.

---

## 1. Transport & Deployment Shape ✅

### 1a. Transport: **Streamable HTTP**

The MCP server is a long-running HTTP service, not a stdio child process.

**Why:**

- AGENTS.md mandates Kubernetes deployment. stdio cannot be a shared backend
  for multiple agents in a cluster — it would mean every consuming agent
  spawns its own copy of the server, losing the "single source of truth"
  property the Tasks MCP requires.
- Streamable HTTP deploys as a normal `Deployment` + `Service`, supports
  rolling updates, and is reachable from any agent in the cluster.

**Trade-off accepted:** more moving parts than stdio (HTTP server, health
probes, eventually auth). Worth it for shareability and k8s fit.

**Rejected:** stdio — incompatible with multi-agent shared-backend model.

### 1b. Session model: **Stateless JSON**

Every MCP request is self-contained. The server keeps no per-client session
state in memory. No `Mcp-Session-Id`, no SSE streaming for normal calls.

**Why:**

- Matches AGENTS.md "Restart-Safe by Construction": any pod can answer any
  request, pod restarts do not kill in-flight client work (the client just
  retries the request).
- Trivial horizontal scaling — no sticky sessions, no shared session store,
  no load-balancer affinity rules.
- The planned tool surface (create/update/delete a task) has no long-running
  operations that benefit from server-push or progress streaming.

**Trade-off accepted:** no server-initiated messages. If a future tool needs
progress streaming, we revisit this decision for that specific tool — not
the whole server.

**Rejected:** stateful sessions — complexity not justified by current
requirements.

### 1c. Server topology: **One shared MCP**

A single MCP server exposes the canonical task operations. All consuming
agents (Tasks Manager, Appointment Booking, Notifications, future agents)
call the same server.

**Why:**

- Matches AGENTS.md §3: "Tasks MCP … owns the task database … source of
  truth for task state." One source of truth means one server.
- One service to deploy, monitor, and version.
- Per-agent MCPs would duplicate implementations and fracture the source of
  truth — which is exactly what AGENTS.md forbids ("agents communicate only
  through public APIs — never via shared databases").

**Trade-off accepted:** a bug or outage in this server affects every
consumer. Mitigation comes later from authorization (§2, deferred) and
observability (§6, deferred), not from splitting the server.

**Rejected:** per-agent MCPs — high ops cost, duplicated code, violates
single-source-of-truth principle.

### Summary of §1

| Sub-decision      | Choice              |
|-------------------|---------------------|
| Transport         | Streamable HTTP     |
| Session model     | Stateless JSON      |
| Topology          | One shared server   |

---

## 2. Auth — No auth in v1 ⛔

**Decision:** v1 ships with no authentication and no authorization. Every
caller is trusted.

**Why:** simplest possible working version. Internal cluster traffic only;
no external exposure planned for v1.

**Must revisit before:**

- exposing the server outside the cluster, OR
- onboarding any agent that should be restricted to a subset of tools, OR
- introducing per-user / per-workspace data.

When revisited, evaluate: OAuth 2.1 (MCP spec recommendation), mTLS via
cluster identity, or short-lived signed JWTs from a cluster issuer.

---

## 3. Tool Surface Design ✅

### 3a. Design philosophy: **Intent-based, single-call completion**

Tools are modeled on what a user would *say*, not on the underlying storage
shape. Each tool completes one human-meaningful unit of work in a single
call — including any side effects (reminders, bookings, cancellations).

**Why:**

- A pure CRUD surface forces the LLM to compose multi-step workflows
  (`get` → `update` → `schedule_reminder` → `notify`). More calls = more
  tokens, more drift, more failure modes (§Context Discipline in AGENTS.md).
- REST-style verbs are a transport concern, not an agent concern. The LLM
  reasons about *intent*, not HTTP methods.
- Bundling side effects inside the verb keeps state consistent without
  relying on the LLM to remember the follow-up call.

**Rejected alternatives:**

- **Pure CRUD** (`create_task`, `update_task`, `delete_task`, plus separate
  `schedule_reminder`, `cancel_reminder`): leaks DB shape into the agent
  surface; multi-call workflows for routine intents.
- **REST-shaped** tools: same problem, dressed differently.
- **CRUD + notify as separate tools**: still leaves the LLM responsible for
  cross-tool consistency (e.g., forgetting to cancel reminders on delete).

**Trade-off accepted:** more verbs to maintain than a 3-tool CRUD surface.
Worth it for fewer round-trips, clearer audit log, and consistent side
effects.

### 3b. Internal layering

The intent-based surface is the **public** contract. Internally, the Tasks
MCP delegates to a plain `TaskStore` with CRUD-shaped methods. This keeps
the agent boundary aligned with user goals (§Modular Agents) while leaving
the storage layer easy to swap (in-memory → real DB) behind a single
adapter (§Explicit Contracts).

```text
LLM → intent tool (add_task, reschedule_task, …)
        → TaskStore (create, get, update, delete)        ← swappable
        → Notifications side effect (schedule/cancel)    ← in-process v1
```

### 3c. v1 tool surface

Storage: in-memory `dict` keyed by `task_id`, guarded by a single lock.
No database in v1 — see §8 (deferred).

| Tool                       | Purpose                                                                 |
|----------------------------|-------------------------------------------------------------------------|
| `add_task`                 | Create a task from natural input; optionally set due time and reminder. |
| `reschedule_task`          | Move due date; reminders update atomically.                             |
| `snooze_task`              | Push a task forward by a duration or until a time.                      |
| `complete_task`            | Mark done; cancel pending reminders; log completion.                    |
| `cancel_task`              | Delete task and all linked reminders/bookings.                          |
| `book_time_for_task`       | Create a calendar booking linked to a task; set a reminder.             |
| `my_tasks`                 | Single read tool with a `filter` arg (e.g. `due_today`, `overdue`).     |

**Notes on what was merged or dropped:**

- No standalone `schedule_reminder` / `cancel_reminder` — folded into
  `add_task`, `reschedule_task`, `complete_task`, `cancel_task`. Reminders
  without a parent task are not a v1 use case.
- No generic `update_task(patch)` — too open-ended; the LLM tends to do the
  wrong partial update. Replaced by specific verbs.
- No `get_task` — `my_tasks` with a filter (or an explicit id) covers it.
- `task_ref` accepts either a `task_id` or fuzzy text (e.g. "the dentist
  one"). Resolution happens server-side, not in the prompt.

### 3d. Side-effect contract

Each verb is responsible for keeping linked state consistent:

- `complete_task` / `cancel_task` MUST cancel pending reminders and
  bookings tied to the task before returning.
- `reschedule_task` / `snooze_task` MUST update reminder fire times in the
  same call.
- `add_task` with a `remind` argument MUST schedule the reminder before
  returning success.

This is the single most important property of the intent-based surface:
the LLM never has to remember a follow-up call to keep state consistent.

### 3e. Idempotency

`add_task` accepts an optional `idempotency_key`. Repeated calls with the
same key return the original task instead of creating duplicates. Required
by AGENTS.md §Restart-Safe (retried task creation must not duplicate).

Mutating verbs (`reschedule_task`, `complete_task`, `cancel_task`,
`snooze_task`) are naturally idempotent on `task_ref` — applying them twice
is a no-op on the second call.

### 3f. Time format: **UTC, ISO 8601**

All time-valued arguments and response fields (`due_at`, `remind_at`,
`start`, `end`, `until`, `created_at`, `completed_at`, …) are **UTC ISO
8601 strings** with an explicit `Z` suffix — e.g. `2026-05-08T14:30:00Z`.

**Rules:**

- The server accepts only UTC. Inputs with a non-`Z` offset (e.g.
  `+05:00`) are rejected at the boundary; the caller is responsible for
  converting to UTC before calling.
- The server emits only UTC. No local-time fields in responses.
- Natural-language times in `add_task` (e.g. "tomorrow 5pm") are parsed
  against an explicit `tz` argument supplied by the caller, then stored as
  UTC. If `tz` is missing, parsing fails — the server never guesses.
- Durations (e.g. `snooze_task(for="2h")`) use ISO 8601 duration strings
  (`PT2H`, `P1D`) or seconds. No ambiguous "2h" free-form.

**Why:**

- One canonical representation in storage eliminates an entire class of
  off-by-timezone bugs.
- Matches AGENTS.md §Explicit Contracts: validate at the boundary, trust
  internal code.
- Leaves presentation-layer formatting (e.g. "in 3 hours", local clock
  times) where it belongs — in the UI/agent, not the MCP.

### 3g. User scoping (mock, pre-auth)

Every tool accepts an optional `user_id: str | None` argument. When omitted,
the server falls back to a single constant — `DEFAULT_USER_ID = "default"`
— and treats the call as belonging to that mock user.

**Why:**

- §2 deferred real auth, but tasks are inherently per-user. Threading a
  `user_id` through the tool surface now means the data model and storage
  keys are already user-scoped when auth lands — no schema migration, no
  retrofit of every verb.
- A default mock user keeps v1 ergonomics simple: local development, demos,
  and single-user agent flows work without supplying an id on every call.
- Forces the `TaskStore` to key on `(user_id, task_id)` from day one, so
  cross-user leakage is structurally impossible later.

**Rules:**

- All v1 tools (`add_task`, `reschedule_task`, `snooze_task`,
  `complete_task`, `cancel_task`, `book_time_for_task`, `my_tasks`) accept
  `user_id`.
- `task_ref` resolution is scoped to the calling `user_id` — fuzzy lookups
  cannot match another user's tasks.
- `my_tasks` only returns tasks owned by the resolved `user_id`.
- The default value is a constant in code, not a config value, so it is
  obvious in logs when a caller forgot to pass an id.

**Must revisit when §2 (auth) is decided:** the `user_id` argument becomes
*derived from the authenticated principal* rather than client-supplied, and
the `DEFAULT_USER_ID` fallback is removed. The tool signatures do not
change — only the source of the value does.

### Summary of §3

| Sub-decision         | Choice                                                |
|----------------------|-------------------------------------------------------|
| Surface style        | Intent-based, single-call completion                  |
| Time format          | UTC ISO 8601 (`...Z`); caller supplies `tz` for NL    |
| User scoping         | Optional `user_id`; fallback to `DEFAULT_USER_ID`     |
| Internal layering    | Intent verbs → `TaskStore` (CRUD) + side effects      |
| Storage (v1)         | In-memory dict, single lock                           |
| Read surface         | One `my_tasks` tool with filter arg                   |
| Side effects         | Owned by the verb, not the LLM                        |
| Idempotency          | `idempotency_key` on `add_task`; others natural       |

---

## 4. Schemas & Response Format ✅

### 4a. Models (Pydantic v2)

```text
Task
  task_id: str (uuid4)
  user_id: str
  title: str
  description: str | None
  status: Literal["open", "done", "cancelled"]
  due_at: datetime | None        # UTC, ...Z
  created_at: datetime           # UTC
  completed_at: datetime | None  # UTC
  reminder_id: str | None        # link to Reminder
  booking_id: str | None         # link to Booking
  idempotency_key: str | None

Reminder
  reminder_id: str
  user_id: str
  task_id: str
  fire_at: datetime              # UTC
  status: Literal["scheduled", "fired", "cancelled"]

Booking
  booking_id: str
  user_id: str
  task_id: str
  start: datetime                # UTC
  end: datetime                  # UTC
  status: Literal["booked", "cancelled"]

ToolError
  code: Literal["not_found","ambiguous_ref","bad_time","bad_input","conflict"]
  message: str
  details: dict[str, Any]
```

### 4b. Tool input shapes

- `add_task(title, *, user_id?, due_at?, remind_at?, tz?, description?, idempotency_key?)`
- `reschedule_task(task_ref, new_due_at, *, user_id?)`
- `snooze_task(task_ref, *, until?, for_duration?, user_id?)` — exactly one of `until`/`for_duration`
- `complete_task(task_ref, *, user_id?)`
- `cancel_task(task_ref, *, user_id?)`
- `book_time_for_task(task_ref, start, end, *, user_id?, remind_minutes_before?)`
- `my_tasks(*, user_id?, filter?, limit?)` — `filter ∈ {"all","open","done","overdue","due_today"}`

### 4c. Response format

Every tool returns a Pydantic model serialized to JSON:

- Success: the affected entity (`Task`, list of `Task`, `Booking`) plus a top-level `ok: true`.
- Failure: `ok: false, error: ToolError`. Never raise an unstructured exception across the tool boundary.

Tool descriptions in code MUST state: required fields, time-format rule
(UTC `...Z`), and the user-scoping fallback. Agent comprehension depends
on the tool docstring more than the schema.

---

## 5. Server-Specific Spec — `tasks-mcp` v1

### 5a. Package layout

```text
tasks-mcp/
  pyproject.toml
  src/tasks_mcp/
    __init__.py        # exports main()
    server.py          # FastMCP app + tool registrations
    tools.py           # the 7 intent verbs (thin: validate → store → side-effects)
    store.py           # TaskStore (in-memory, asyncio.Lock, (user_id, task_id) keyed)
    side_effects.py    # Reminders, Bookings — in-process dicts
    models.py          # Pydantic models from §4a
    refs.py            # task_ref resolver (id → exact title → fuzzy)
    time_utils.py      # parse_utc, now_utc, parse_nl_time(text, tz)
    errors.py          # ToolError + raise_* helpers
  tests/
    test_time_utils.py
    test_store.py
    test_refs.py
    test_tools_*.py    # one file per verb
    test_idempotency.py
    test_user_scope.py
    e2e/
      run_e2e.py       # human-style scripted session
      transcripts/     # captured request/response JSON
```

### 5b. TaskStore interface

```python
class TaskStore:
    async def create(task: Task) -> Task
    async def get(user_id: str, task_id: str) -> Task | None
    async def list(user_id: str) -> list[Task]
    async def update(task: Task) -> Task
    async def delete(user_id: str, task_id: str) -> bool
    async def find_by_idempotency_key(user_id: str, key: str) -> Task | None
```

Single `asyncio.Lock` guards the dict. Cross-user reads MUST return None
(no fallthrough). Pure CRUD — no side effects, no notifications.

### 5c. `task_ref` resolver

1. If `ref` looks like a UUID → exact `get(user_id, ref)`.
2. Else, list user's tasks; exact case-insensitive title match → return.
3. Else, substring match on title:
   - 0 hits → `ToolError("not_found")`.
   - 1 hit → return.
   - >1 hits → `ToolError("ambiguous_ref", details={candidates:[...]})`.
4. All resolution scoped to `user_id`. Never crosses users.

### 5d. Side-effect contract (concrete)

| Verb              | Reminder action                           | Booking action       |
|-------------------|-------------------------------------------|----------------------|
| add_task          | schedule if `remind_at` given             | none                 |
| reschedule_task   | update fire time on linked reminder       | none                 |
| snooze_task       | update fire time on linked reminder       | none                 |
| complete_task     | cancel linked reminder                    | cancel linked booking|
| cancel_task       | cancel linked reminder                    | cancel linked booking|
| book_time_for_task| schedule reminder N min before `start`    | create               |

### 5e. Transport & runtime

- FastMCP, transport `streamable-http`, stateless JSON (§1b).
- HTTP `/healthz` (liveness) and `/readyz` (readiness) endpoints.
- `SIGTERM` → stop accepting, drain in-flight, exit.
- CLI: `tasks-mcp serve --host 0.0.0.0 --port 8765`.

---

## Sections to be appended below

The following will be filled in as decisions are made:

- §6 Versioning & compatibility (renumbered from old §5)
- §10 Testing & evaluation strategy
