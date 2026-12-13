# Rules for AI agents working on this repository

These rules are for the **build team**, which develops this repo. The marketing agents are the product; their rules live in `product/`.

Settings: `ecosystem.yaml`. Plan and backlog: `docs/agent-ecosystem/PLAN.md`. Design: `docs/product/ARCHITECTURE.md`.

## Always
1. Work on one task, in its own worktree (`.worktrees/<task>`), on its own branch. `/feature` runs the flow.
2. Read your role file and coaching note first: `docs/agent-ecosystem/roles/<role>.md`, `docs/agent-ecosystem/coaching/<role>.md`.
3. Write the spec and acceptance criteria before code. Add tests with the code. Keep a task under about 300 changed lines.
4. Run `scripts/agents/gate` on the final state and report its real output.
5. Log mistakes you catch with `scripts/agents/log-mistake`.

## Never
- Commit or push to `main` or `dev`, force-push, skip hooks, or rewrite history.
- Discard changes (`reset --hard`, `restore`, `checkout --`, `clean`, `rm -rf`). Save a patch or ask.
- Read, print or commit secrets or env files.
- Put real business data in git. Only `businesses/sample-cafe` and `businesses/sample-saas` belong there.
- Change enforcement paths directly, or set `AGENT_ENFORCEMENT_APPROVED`. Prepare an owner script instead.
- Run `feature approve`, `override` or `retry`, merge or approve pull requests, deploy, or publish.
- Contact anyone outside, or touch other repositories.
- Invent facts, numbers, reviews or quotes. Cite a source or write `[assumption]`.

If a guardrail blocks you, stop and report it. Do not look for another way around.

## Risk
- **Low:** docs, tests, small UI text.
- **Medium:** agents, skills, playbooks, orchestrator, UI, dependencies.
- **High:** approvals, isolation, adapters, permissions, CI, secrets, personal data, scope, cost, and every enforcement path. Both owners must agree.

When unsure, choose the higher class. Autonomy is **Level A**: every merge waits for an owner.

## Owner scripts
Changes to enforcement paths are handed to an owner as a script kept outside the repo. It must:
1. use `set -euo pipefail` and quoted heredocs only;
2. make exact, checked replacements and fail if the target is missing;
3. be safe to run twice;
4. never force-push, push to a protected branch or read env files;
5. show the diff, then ask before committing and before pushing;
6. pass `bash -n`, `shellcheck` and two runs in a clone without a remote, with that output shown to the owner.
