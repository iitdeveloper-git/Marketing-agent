# Marketing Agent

An AI marketing team for any number of businesses, run from Claude Code. Nothing is published or sent without an owner's signed approval.

**Status: being set up.** The build tooling exists; the marketing agents do not yet.

- [Plan and backlog](docs/agent-ecosystem/PLAN.md)
- [Architecture](docs/product/ARCHITECTURE.md)
- [Rules for AI agents](AGENTS.md)

## Set up a development machine

Needs `git`, `uv`, `gitleaks` and `shellcheck` (`brew install uv gitleaks shellcheck`).

```bash
uv sync
scripts/agents/install-hooks
scripts/agents/gate
```

Run `install-hooks` once per clone. Git does not copy hooks for you.
