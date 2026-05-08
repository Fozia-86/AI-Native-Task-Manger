# 📄 agents.md

## Tasks Management System — Constitution

This document defines **how we work**: the agents in the system, their responsibilities, and the engineering principles every contributor (human or AI) must follow.

---

## 🧩 Agents

### 1. 🗂️ Tasks Manager Agent

Primary interface between users and the system. Interprets natural-language requests, manages task lifecycle (create / update / delete), routes to the right downstream service, and confirms actions back to the user.

### 2. 📅 Appointment Booking Agent

Handles scheduling intents. Extracts booking details, parses time/date, persists booking records, and optionally coordinates with external calendars.

### 3. 🔌 Tasks MCP (Task Control Plane)

Core backend service for task operations. Owns the task database and exposes the canonical add / update / delete operations. Source of truth for task state.

### 4. 🔔 Notifications Agent

Schedules and delivers reminders. Triggers on task creation, updates, and time-based events. Delivery channels: push, email, SMS.

---

## 🧱 Supporting Layers

- **Auth Layer** — authentication, sessions, secure API access.
- **UI Layer** — web/mobile interface for input and display.

---

## 🔄 Agent Interaction Flow

Agents communicate over well-defined APIs. The Tasks Manager is the entry point; it delegates to the Booking Agent or Tasks MCP, which in turn coordinates with the Notifications Agent. No agent reaches into another agent's internal state.

---

## 🧰 Tech Stack — Defaults

These are the default choices for new code in this repository. Deviations require justification in the PR.

- **Language:** Python **3.12+**. Use modern syntax (PEP 604 unions, `match`, `typing` generics) and type hints on all public functions.
- **Package & environment manager:** [`uv`](https://docs.astral.sh/uv/). Use `uv` for dependency resolution, virtualenvs, lockfiles, and script running — not `pip`, `poetry`, `pipenv`, or `conda`.
  - Install deps: `uv sync`
  - Add a dep: `uv add <pkg>` (use `uv add --dev` for dev-only)
  - Run a command in the project env: `uv run <cmd>` (e.g., `uv run pytest`)
  - Lockfile (`uv.lock`) is committed and authoritative.

---

## 🛠️ How We Work — Engineering Principles

These principles are non-negotiable. They apply to every change, every agent, every PR.

### 1. Test-Driven Development (TDD)

- Write the failing test **before** the implementation.
- Red → Green → Refactor. No code merges without tests covering the behavior it adds or changes.
- Tests are documentation: they describe intent, not just check correctness.
- Bug fixes start with a regression test that reproduces the bug.

### 2. Read the Docs First

- Before adopting or changing usage of any SDK, framework, library, or external service, **check the official documentation** for the version in use.
- Prefer the SDK's idiomatic API over hand-rolled wrappers.
- When working with AI agents, prefer **agent skills** or **MCP servers** over ad-hoc prompt engineering — they are first-class extension points and benefit from versioning, discovery, and reuse.
- Cite the doc section in the PR when introducing a new dependency or pattern.

### 3. Modular Agents, Loose Coupling

- Each agent has a single, clearly stated responsibility.
- Agents communicate **only** through public APIs — never via shared databases, shared memory, or internal imports.
- A new capability is a new agent (or a new skill on an existing agent), not a feature flag bolted onto an unrelated one.

### 4. Explicit Contracts

- API boundaries are versioned and documented.
- Breaking changes require a deprecation window and migration notes.
- Inputs are validated at the boundary; internal code trusts its callers.

### 5. Small, Reversible Changes

- Prefer many small PRs over one large one.
- Every change should be reviewable in under 30 minutes.
- If a refactor and a feature are mixed, split them.

### 6. Observability by Default

- Every agent emits structured logs, metrics, and traces for its public operations.
- Errors carry enough context to diagnose without reproducing.
- No "print and pray" — if it's worth logging in development, it's worth structuring for production.

### 7. Always Verify What You Are Doing

- Never assume — confirm. Read the file before editing it; run the test before claiming it passes; check the API response before depending on its shape.
- Verify state at every boundary: before a destructive action, after a tool call, before reporting work as complete.
- If a memory, doc, or prior assumption names a file, function, or flag, grep for it before relying on it. Stale references are a primary source of bugs.
- Reproduce bugs locally before fixing; reproduce fixes locally before merging.
- "It should work" is not verification. Show the passing test, the green build, the correct output.

---

## 🧪 Creator Workflow — Working Effectively with AI Agents

Adapted from the [Panaversity Agent Factory creator-workflow lesson](https://agentfactory.panaversity.org/docs/General-Agents-Foundations/general-agents/creator-workflow). These practices govern how humans collaborate with AI agents (Claude Code and similar) on this codebase.

### Context Discipline

- **Context is the constraint.** An agent's context window fills fast and quality degrades as it fills. Treat context as the scarcest resource.
- **Clear between unrelated tasks.** Use `/clear` (or restart the session) when switching workstreams. Don't accumulate kitchen-sink conversations.
- **Abandon confused sessions.** After 2 failed corrections on the same issue, restart with a refined prompt rather than continuing to iterate.
- **Scope investigations narrowly.** Open-ended "investigate everything" queries waste context. Delegate exploratory research to subagents with isolated contexts.

### Plan Before You Execute

- **Plan Mode is mandatory for non-trivial work.** Iterate on the plan until alignment is solid, then switch to execution.
- **Reduce ambiguity in prompts.** Spell out constraints, audience, and success criteria. Vague requests produce vague results.
- **Describe outcomes, not solutions.** Give the agent the problem and the constraints; let it discover the approach.

### Verification Infrastructure

- **Give the agent a way to verify its work** — CLI commands, tests, browser checks, MCP integrations. Quality emerges from feedback loops, not hope.
- **Claude-reviews-Claude.** Implementation in one session, critical review in a fresh session. The reviewer catches blind spots the writer missed.
- **Challenge prompts.** Use targeted challenges like "poke holes in this plan", "grill me on these changes", "challenge every claim" to surface overlooked risks.
- **Use verification subagents** for code simplification, end-to-end testing, build validation, and architecture review.

### Self-Evolving Documentation

- **After every correction, update CLAUDE.md / AGENTS.md** so the same mistake isn't repeated. Mistakes become permanent institutional memory.
- **Commit-checked rules.** AGENTS.md and CLAUDE.md live in git; the whole team contributes corrections during code review.
- **Prune ruthlessly.** Remove rules for behaviors the agent already performs correctly. Bloat reduces effectiveness.
- **Maintain a notes folder** per project, updated after every PR, referenced from CLAUDE.md.

### Skills, Subagents, and MCP — Use the Right Extension Point

- **If you do something more than once a day, turn it into a skill.** Reusable assets beat re-prompting.
- **Prefer agent skills and MCP servers over ad-hoc prompt engineering** (already required by §2 Read the Docs First — restated here for emphasis).
- **Delegate parallelizable work to subagents.** Append "use subagents" to requests that fan out (e.g., search across multiple modules).
- **Build portable skills** stored at the user level or in a shared skills repo, reusable across projects.

### Permissions & Safety

- **Pre-allow safe commands via `/permissions`** (build, test, typecheck, format) rather than disabling permission checks wholesale.
- **Never use `--dangerously-skip-permissions`** for routine work. Share allowed-command lists in `.claude/settings.json` so the team maintains consistent safety boundaries.

### Recovery & Iteration

- **Stop early.** Press Esc the moment an agent goes off-track; redirect with new instructions instead of letting it complete a wrong action.
- **Use `/rewind` checkpoints** as reversible experiments.
- **"Scrap and redo elegantly."** After a mediocre result, ask the agent to rebuild with everything it now knows — accumulated context often unlocks a cleaner solution.

### Operational Principles (Five)

1. **Context is the constraint** — every practice traces back to preventing context pollution.
2. **Parallelization over optimization** — multiple focused sessions outperform one overloaded session.
3. **Plan Mode discipline** — planning is foundational, not optional.
4. **Self-evolving documentation** — each mistake becomes permanent institutional memory.
5. **Verification infrastructure** — quality emerges from feedback loops and tool validation, never hope.

---

## ☸️ Deployment & Runtime — Designed for Kubernetes

Everything ships to a Kubernetes cluster. Every agent and service must **respect restart**: pods can be killed, rescheduled, or scaled at any moment without warning. Design accordingly.

### Restart-Safe by Construction

- **Stateless processes.** No in-memory state that would be lost on restart. Persist anything that must survive to the database, a queue, or a durable cache.
- **Graceful shutdown.** Handle `SIGTERM`: stop accepting new work, finish in-flight requests within the termination grace period, flush logs/metrics, then exit.
- **Idempotent operations.** A retried task creation must not create duplicates. Use idempotency keys, dedupe windows, or upserts.
- **Resumable work.** Long-running jobs (notifications, bookings) must be safe to resume after a crash mid-execution. Checkpoint progress; never assume "the previous step already ran in this process."

### Health & Readiness

- **Liveness probe** — is the process alive?
- **Readiness probe** — is it ready to serve traffic? (dependencies reachable, caches warm, migrations applied)
- A failing dependency should fail readiness, not liveness — k8s should stop sending traffic, not kill the pod.

### Configuration & Secrets

- Configuration via environment variables and ConfigMaps.
- Secrets via Kubernetes Secrets or an external secret manager — never committed.
- No hardcoded hostnames; use service discovery.

### Resource Discipline

- Every container declares CPU and memory **requests and limits**.
- Log volume is bounded; no unbounded loops writing to stdout.
- Background workers respect backpressure.

### Rollouts

- Rolling updates with readiness gating.
- Migrations are forward-compatible: old and new versions of an agent must coexist during a rollout.

---

## 🧠 Design Principles

- **Single responsibility** per agent.
- **Loose coupling** through APIs.
- **Scalable** — new agents (prioritization, analytics) can be added without rewriting existing ones.
- **Extensible** — integrations (calendar, email, voice) are pluggable.

---

## 🚀 Future Enhancements

- 🧠 Smart prioritization agent (AI-based task ranking)
- 📊 Analytics agent (productivity insights)
- 🔄 Sync with external calendars (Google Calendar, Outlook)
- 🗣️ Voice-enabled agent interface
