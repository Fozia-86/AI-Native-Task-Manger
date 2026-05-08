# Tasks Management System

An AI-native task manager built as a small set of cooperating agents. Talk to it in natural language; it creates tasks, books appointments, and reminds you when something is due.

> **Looking for the engineering constitution?** See [AGENTS.md](./AGENTS.md) for agent contracts, principles, and deployment rules.
> **Working with Claude Code?** See [CLAUDE.md](./CLAUDE.md).

---

## What it does

- **Manage tasks** — add, update, and delete tasks via natural-language requests.
- **Book appointments** — extract date/time from a sentence and persist a booking.
- **Send reminders** — push, email, or SMS notifications triggered by task events and schedules.

## How it's built

Four agents, each with one job, talking only over public APIs:

| Agent | Role |
| --- | --- |
| 🗂️ **Tasks Manager** | The front door. Interprets requests and routes them. |
| 📅 **Appointment Booking** | Parses scheduling intents and stores bookings. |
| 🔌 **Tasks MCP** | Source of truth for task state. Owns the database. |
| 🔔 **Notifications** | Schedules and delivers reminders across channels. |

Supporting layers: an **Auth layer** for sessions and API access, and a **UI layer** for web/mobile.

For the full agent contracts and interaction flow, read [AGENTS.md](./AGENTS.md#-agents).

---

## Getting started

### Prerequisites

- **Python 3.12+**
- [**uv**](https://docs.astral.sh/uv/) — our package and environment manager. Install once:

  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```

### Setup

```bash
# Install dependencies from the lockfile
uv sync

# Run a command inside the project environment
uv run pytest
```

### Common commands

| Task | Command |
| --- | --- |
| Install / sync deps | `uv sync` |
| Add a runtime dep | `uv add <pkg>` |
| Add a dev-only dep | `uv add --dev <pkg>` |
| Run tests | `uv run pytest` |
| Run any tool in-env | `uv run <cmd>` |

`uv.lock` is committed and authoritative — don't bypass it with `pip` or `poetry`.

---

## Contributing

Before opening a PR, please skim these sections of [AGENTS.md](./AGENTS.md):

- [Engineering Principles](./AGENTS.md#%EF%B8%8F-how-we-work--engineering-principles) — TDD, read-the-docs-first, small reversible changes, verification.
- [Creator Workflow](./AGENTS.md#-creator-workflow--working-effectively-with-ai-agents) — how we work with AI agents on this codebase.
- [Deployment & Runtime](./AGENTS.md#%EF%B8%8F-deployment--runtime--designed-for-kubernetes) — restart-safety expectations for any new service.

The short version:

1. Write a failing test first.
2. Keep PRs small enough to review in 30 minutes.
3. Verify your work — passing tests, green build, real output. Not "it should work."

---

## Roadmap

- 🧠 Smart prioritization agent (AI-based task ranking)
- 📊 Analytics agent (productivity insights)
- 🔄 Sync with external calendars (Google Calendar, Outlook)
- 🗣️ Voice-enabled agent interface
