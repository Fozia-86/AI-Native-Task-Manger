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
