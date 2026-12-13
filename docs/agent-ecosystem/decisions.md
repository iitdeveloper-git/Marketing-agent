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
