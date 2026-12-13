# Decisions (append-only)

## DEC-001 · 2026-12-13 · Phase 2 plan approved, with defaults

Standalone product, 14 agents first, local UI, no real integrations in v1. Each business lives on one machine. GitHub is assumed to be on the Free plan.

Decided by: Nikhil. Ravi's agreement is recorded by their review of the bootstrap pull request.

## DEC-002 · 2026-12-13 · Branch protection is assumed unavailable

Layer 2 is partial. Compensating controls: local hooks, the CI guard job, both-owner reviews for High risk, and the drift audit. A CI check on a Free private repo can warn but cannot physically stop an owner from merging.

Decided by: cto.

## DEC-003 · 2026-12-13 · Native secret and dependency scans instead of DeployKit security-scan

DeployKit v1.0.1 pins a trivy-action version that depends on the tag setup-trivy@v0.2.2, which no longer exists. CI uses gitleaks and pip-audit. DeployKit still runs the Python job.

Decided by: cto.

## DEC-004 · 2026-12-13 · Agents share an owner's GitHub login for now

GitHub cannot tell them apart; only the git identity differs. A separate bot account is required before Level B.

Decided by: Owners, by default.

## DEC-005 · 2026-12-13 · No run-loop, run-task or review-task scripts

The AgentKit feature engine already runs tasks, and unattended runs are switched off.

Decided by: cto.

## DEC-006 · 2026-12-13 · One owner

Nikhil is the only owner of this project and approves every risk class. This replaces the two-owner rule in DEC-001 and DEC-002.

What is lost: nobody else reviews High-risk changes. Agents also use the owner's GitHub login (DEC-004), so the CI guard cannot tell an agent's pull request from the owner's. The controls that remain are that only an owner merges, that enforcement paths change only through an owner script, and that reviewer and security agents check every High-risk task.

Decided by: Nikhil.

## DEC-007 · 2026-12-13 · The repository stays public

The owner chose this after being told what is visible: the plan, the architecture and the commit emails. So nothing about a real client may reach git, including logs, discussions and task files. Branch protection, which DEC-002 assumed was unavailable, can now be switched on by the owner.

Decided by: Nikhil.
