# Adding a new editor

Adapters hold configuration only. Every check calls a script in `scripts/agents/`.

1. Read the editor's current documentation for hooks and file locations.
2. Before each action, call `guard-check --mode <editor>`. Add a mode if its payload differs from `claude` and `antigravity`.
3. After each action, and at session start and stop, call `hook-log`. Never call `log-event` directly: `hook-log` keeps client names out.
4. Point its roles at `docs/agent-ecosystem/roles/`, and its feature command at `.claude/commands/feature.md`.
5. Add payload tests to `tests/test_guard_check.py`, then try one blocked and one allowed action in the live editor.

An editor without hooks still meets the git hooks and CI.
