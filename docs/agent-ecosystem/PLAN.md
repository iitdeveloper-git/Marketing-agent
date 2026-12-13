# Agent ecosystem plan (Phase 2)

Date: 2026-12-13. Status: **waiting for owner approval**. Only documents have been written.
Product design: [ARCHITECTURE.md](../product/ARCHITECTURE.md).

## 1. Decisions so far

| Topic | Decision |
|---|---|
| Product | Standalone, business-agnostic AI marketing team. May become a Growixa add-on later |
| Use | Run by the owners in Claude Code for their own and client businesses, with a local web UI |
| First version | 14 core agents end to end, then the other 24 in batches |
| Publishing | Drafts and files only. No real integrations in v1 |
| Business data | Not in git, except two fictional samples |
| Owner | Nikhil approves everything (DEC-006) |
| Other repos | Growixa, Sendrin and IAM are not touched |

## 2. Two teams, kept apart

| | Build team (AgentKit) | Marketing team (the product) |
|---|---|---|
| Job | Develops this repo | Makes marketing drafts for businesses |
| Defined in | `docs/agent-ecosystem/roles/` | `product/agents/` |
| Works in | Task worktrees | `businesses/<slug>/` |
| Started by | `/feature` | `/daily-run` and the other product commands |
| Logs | `logs/` | `businesses/<slug>/activity.jsonl` |

Task worktrees do not contain git-ignored files, so builders work without real client data.

## 3. Capability profile: Standard

| Capability | State | Decision | Effect |
|---|---|---|---|
| Git and GitHub | Empty repo, SSH works | Use | Needs a first commit |
| Branch protection | Unknown; assumed unavailable (Free plan) | Compensating controls | PR-only merges, drift audit |
| Tests | Absent | Build: pytest, 80% coverage floor | Level A until they exist |
| Lint and types | Absent | Build: ruff, mypy | Part of the gate |
| CI | Absent | Build: DeployKit, pinned to a commit SHA | Level B impossible without it |
| Security | Absent | Build: gitleaks, dependency audit | Blocks merge |
| Verify target | Absent | Build: café and SaaS dry runs on mock adapters | Proof for each wave |
| Deployment | Absent | Skip | None in v1 |
| Database | Absent | Skip: files are enough | Revisit if it becomes SaaS |
| Product web UI | Absent | Build: local only | Adds UI tests |

**Autonomy:** start at **Level A** (everything waits). Move to **Level C** (Low-risk tasks merge to `dev` automatically) once the bootstrap PR is merged and CI on `dev` is green. Level B also needs a separate bot account and your approval.

## 4. Build team

Owners → cto and product-manager → manager → team.

| Role | Model tier | Notes |
|---|---|---|
| cto | strong | Weekly and on escalation only |
| product-manager | default | Triage, acceptance criteria |
| manager | fast | Queue, reports |
| architect | strong | Spec before code, pre-mortems |
| builder (max 2) | default, strong for Medium and High | One worktree per task |
| reviewer | strong | Different model from the builder |
| tester | default | Tries to break approval and isolation |
| security | strong | Required on every High task |
| ui-ux-designer | default | Enabled because there is now a UI |
| docs-writer | fast | README, guides |
| verifier | default | Runs the dry runs |
| market-analyst, sales-marketing | - | Later, by your decision |

**Flow:** triage → spec → build in a worktree → review, security, UI → test with evidence → acceptance → approval gate → PR to `dev` → dry run → docs.
**Debates:** evidence only, 2 rounds at most. The cto settles technical disputes; scope, cost and High-risk matters go to the owners. Three failed attempts stop a task.

## 5. Guardrails

- **Blocked:** pushes to `main` and `dev`, force pushes, reading env files or keys, writing outside the worktree, discarding changes, touching other repos, publishing or contacting anyone.
- **Three layers:** editor hooks, git hooks and CI. All three are tested in Phase 3.
- **Protected paths** (always High risk, changed only through a script an owner runs): the AgentKit defaults, plus `product/agents/permissions.yaml`, `src/marketing_agent/approval.py`, `isolation.py` and `adapters/`.
- **Conflict found:** AgentKit protects all of `.claude/` and this cannot be switched off. Product agents must end up there. So their sources live in `product/` (Medium risk, normal review), `.claude/agents/` and `.claude/skills/` are generated and git-ignored, and tool permissions stay protected. This is a real trade-off: prompt changes get a lighter check than AgentKit's default. Approving this plan approves it.
- **Two-owner approval:** AgentKit's approve command accepts one person. The second approval is a GitHub PR review by the other owner, checked in CI. If agents use one owner's GitHub login, that owner is the PR author and the other must review.

**Risk classes:** Low: docs, tests, small UI text. Medium: agents, skills, playbooks, orchestrator, UI. High: approval gate, isolation, adapters, permissions, CI, secrets, personal data, scope or cost.

**Budget:** $5 per day soft cap, no unattended night runs, 2 debate rounds, about 300 changed lines per task. The cost of one daily run is unknown until the first live dry run measures it.

## 6. AgentKit Console and telemetry

Off until you approve this section and have rotated the token that was pasted in chat.

- **Sent:** time, repo, machine label, role, model, task ID, event type, a redacted summary of up to 240 characters, relative file paths, result, token counts.
- **Not sent:** file contents, terminal output, env files, keys.
- **Risk found:** file paths such as `businesses/<client>/...` would reveal client names. So events from marketing runs and any path under `businesses/` are excluded before sync, with a test to prove it. Only build-team activity goes to the Console.
- **Setup:** `AGENTKIT_CONSOLE_URL=https://agentkit.iitdeveloper.com` and the token go in `~/.agentkit/env`, set by you, outside git.

## 7. Initial architecture decisions (cto)

| ADR | Decision | Rejected alternative | Revisit when |
|---|---|---|---|
| 001 | Claude Code for agents, Python core for rules and state | Prompts only: the gate would not be enforceable | Agents must run without Claude Code |
| 002 | Files as the source of truth | Database: unnecessary for two users | Several people work on one business at once |
| 003 | Signed approvals tied to a content hash | Approve by chat message: could be imitated | It becomes a hosted product |
| 004 | Generate `.claude/` from `product/` | Editing `.claude/` directly: every prompt edit is High risk | AgentKit supports exceptions |
| 005 | Local FastAPI UI with server-rendered pages | Next.js: second toolchain; static page: cannot take approvals | Remote access is needed |
| 006 | Adapters with manual and mock first | Real APIs in v1 | The core is proven |

About 20% of each batch is reserved for debt and reliability.

## 8. Product and market brief

**For:** the owners first, running marketing for their own and client businesses. **Promise:** a full marketing team per business, where nothing goes out without your signature.

| Alternative | What the sources say | What it means for us |
|---|---|---|
| [Jasper](https://www.jasper.ai/pricing?so=1) | Pro about $69 per seat per month with 2 brand voices; unlimited voices and its full marketing agents are on the custom-priced Business plan | Many brands per install is a useful difference |
| [Predis.ai](https://www.predis.ai/pricing) | From [$19 per month](https://www.capterra.com/p/231932/Predisai/pricing/); Rise covers about 4 brands (sources differ) | Cheap and strong on visuals; we should not compete on image generation |
| [claude-marketing](https://github.com/thatrebeccarae/claude-marketing), [OpenClaudia](https://github.com/OpenClaudia/openclaudia-skills/wiki) | Free, open-source Claude Code marketing skills: 56 and 69+ by their own descriptions | **The closest alternative.** Prompts alone are not a product |
| Growixa (yours) | Already has campaigns, social, SEO and AI modules | Do not rebuild sending or analytics; connect later |

Prices came from search results and were not checked on a live checkout page.

**What should set it apart** `[assumption]`: an enforced approval gate, isolation between businesses, a Brand Brain that improves, and regional language support.

**If clients get access later:** Anthropic's [legal page](https://code.claude.com/docs/en/legal-and-compliance) says developers building products or services should use API keys, and may not route users' requests through Free, Pro or Max plan credentials. Check your own client-service use with Anthropic, since the page does not define where "building products" begins.

**KPIs:** onboarding under 10 minutes; zero publishes without approval; draft approval rate (baseline from the first 50 drafts).

**Go-to-market outline (later):** use it on your own products → document real results → offer it as a service to a few clients → decide between add-on and product.

## 9. Feature triage

Score = Reach × Impact × Confidence ÷ Effort. Reach and Impact are 1-5, Effort is 1-5. All are estimates `[assumption]`.

| Item | R | I | C | E | Score | Verdict |
|---|---|---|---|---|---|---|
| Approval gate and queue | 5 | 5 | 0.9 | 3 | 7.5 | Build now |
| Onboarding and Brand Brain | 5 | 5 | 0.9 | 3 | 7.5 | Build now |
| Business isolation | 5 | 5 | 0.8 | 3 | 6.7 | Build now |
| Strategy and 10 playbooks | 5 | 4 | 0.8 | 3 | 5.3 | Build now |
| Core creative pipeline | 5 | 5 | 0.8 | 4 | 5.0 | Build now |
| Local web UI | 5 | 4 | 0.8 | 4 | 4.0 | Build now |
| Morning brief and learning loop | 5 | 3 | 0.6 | 3 | 3.0 | Build now |
| Wave 2 agents (12) | 4 | 3 | 0.7 | 4 | 2.1 | Later, after the core |
| First real adapter | 4 | 4 | 0.5 | 4 | 2.0 | Later, one at a time |
| Wave 3 agents (12) | 2 | 3 | 0.5 | 5 | 0.6 | Later: needs ad, CRM and video tools |
| Scheduled unattended runs | 3 | 2 | 0.5 | 3 | 1.0 | Later |
| Hosted SaaS with logins | 2 | 4 | 0.3 | 5 | 0.5 | Cut from this plan |
| Scraping behind logins | 2 | 2 | 0.3 | 4 | 0.3 | Cut: terms and privacy risk |

## 10. Backlog

Size: S under 100 changed lines, M under 300. Tasks bigger than that are split when specified.

| ID | Task | Risk | Size | Needs | Sellable |
|---|---|---|---|---|---|
| **Bootstrap (Phase 3)** | | | | | |
| T-00 | First commit, `dev` branch (owner runs it) | High | S | - | - |
| T-01 | AgentKit scaffold, roles, hooks, config | High | M | T-00 | S-1 |
| T-02 | Python project, test, lint and type setup | Medium | S | T-01 | Q-1 |
| T-03 | CI with DeployKit, two-owner check | High | M | T-02 | Q-1 |
| T-04 | Keep `businesses/` out of telemetry | High | S | T-01 | S-4 |
| **Milestone 1: safe core** | | | | | |
| T-10 | Schemas, store, Brand Brain template | Medium | M | T-02 | P-1 |
| T-11 | Orchestrator: state, module switches | Medium | M | T-10 | P-3 |
| T-12 | Retries, resume, activity log | Medium | M | T-11 | P-3 |
| T-13 | Owner keys and signed approvals | High | M | T-10 | S-2 |
| T-14 | Publish gate, manual and mock adapters | High | M | T-13 | S-2 |
| T-15 | Business isolation hook | High | M | T-11 | S-3 |
| T-16 | `mat setup`: generate agents, check permissions | High | M | T-10 | S-5 |
| **Milestone 2: 14 agents** | | | | | |
| T-20 | Onboarding agent, `/onboard`, `/businesses` | Medium | M | T-16 | P-1 |
| T-21 | Playbooks, first five | Medium | M | T-10 | P-2 |
| T-22 | Playbooks, other five | Medium | M | T-21 | P-2 |
| T-23 | Strategy agent, `/strategy` | Medium | M | T-20, T-21 | P-2 |
| T-24 | Research agents, `/research` | Medium | M | T-15, T-16 | P-3 |
| T-25 | Creative agents, `/create` | Medium | M | T-24 | P-3 |
| T-26 | Production and scheduler agents, `/produce` | Medium | M | T-25 | P-3 |
| T-27 | `/approve`, `/publish` | High | S | T-14, T-26 | S-2 |
| T-28 | Brief and learning agents, `/report`, `/learn` | Medium | M | T-26 | P-4 |
| T-29 | `/daily-run`, automated dry runs | Medium | M | T-27, T-28 | P-5 |
| **Milestone 3: web UI** | | | | | |
| T-30 | UI server, security basics, businesses screen | Medium | M | T-11 | U-1 |
| T-31 | Approval queue with signing | High | M | T-13, T-30 | U-1 |
| T-32 | Pipeline, Brand Brain, strategy approval | Medium | M | T-30 | U-1 |
| T-33 | Reports, activity, manual results | Medium | M | T-30 | U-1 |
| T-34 | Accessibility and empty or error states | Low | S | T-33 | U-2 |
| **Milestone 4: prove it** | | | | | |
| T-40 | Live dry runs: café and SaaS, with cost measured | Medium | S | T-29, T-31 | P-5 |
| T-41 | README and 10-minute onboarding test | Low | S | T-40 | D-1 |
| T-42 | Red-team: injection, leaks, forged approval | High | M | T-40 | S-2, S-3 |
| **Later** | | | | | |
| T-50+ | Wave 2 agents, then real adapters, then Wave 3 | Medium to High | - | T-42 | - |

T-30 and T-31 can start during Milestone 2, so you approve in a UI as early as possible. Until T-31, approval is signed in your own terminal.

### Design notes from FEAT-004

- T-11/T-12: warn at 80% of `ai_daily_cap_usd`; stop at 100%.
- T-13/T-14: pending → approved / rejected / revision requested → resubmitted. A resubmitted item needs a new signature.
- T-15: block other businesses' folders for reading, writing, searching and links, in subagents **and** the main conversation. Decide on web and connector (MCP) tools, which today's hook does not cover.
- T-16, files: package `product/agents` and `THIRD_PARTY_NOTICES.md` in the wheel together and extend the wheel test; add `name` and `description` to generated agents; generate none for onboarding and strategy; run the format checks again at setup.
- T-16, tools: tools come only from `permissions.yaml`; refuse front matter in a source and an agent without an entry; always write an explicit tools list, because without one a subagent inherits the session's tools ([docs](https://code.claude.com/docs/en/sub-agents)). Deny connector tools by default: a connected mail, ads or social account could send around `mat publish`. Keep web access away from business data where possible.
- T-20: subagent tool limits do not protect onboarding, which reads pages in the main conversation. Consider a restricted reader (web only, no write) that returns candidate facts; `mat` records the owner's confirmation. **Proposal for the owner, not decided:** raise T-20 from Medium to High and add T-15 to its needs.
- Until T-13 to T-16 are done, do not run these agents on real business data or with connected sending or posting tools. Prompt rules are not enforcement.
- T-20 to T-28: reuse these agent files; only wire up commands. T-25/T-26: `mat` builds `brief` and recomputes scores from the checks; a missing or failed compliance result blocks the item. T-28: `mat` appends `learnings_append` and refuses other files.
- T-50+: candidate sources for Wave 2 and 3 in A: `marketing/`, `paid-media/`, `sales/`, `support/`. `local-seo-gbp` has no dedicated source; we write it ourselves.

## 11. Definition of Sellable (0 of 15)

- [ ] S-1 Guardrail self-test passes in the editor, plain git and CI
- [ ] S-2 Publishing fails without a valid approval: missing, forged, expired, edited after approval
- [ ] S-3 A run for business A cannot read or write business B
- [ ] S-4 No secrets in git; no client paths in telemetry
- [ ] S-5 No marketing agent has tools outside its permissions entry
- [ ] P-1 Onboarding creates a complete Brand Brain, with unknowns marked and not guessed
- [ ] P-2 All 10 playbooks exist; different businesses get different configs
- [ ] P-3 Disabled modules never run; a failed stage resumes without repeating finished work
- [ ] P-4 Brief and learnings show "no data" where there is none
- [ ] P-5 Café and SaaS live dry runs reach their approval queues
- [ ] U-1 Every approval action works from the UI
- [ ] U-2 No dead buttons or silent errors; keyboard usable
- [ ] Q-1 CI green on `dev` for 7 days; coverage at least 80%
- [ ] Q-2 No open P0 or P1 bugs, no critical or high dependency alerts
- [ ] D-1 A new business is added in under 10 minutes using only the README

Legal pages, pricing and launch material are left out until you want to sell it.

## 12. Pre-mortem

| How it could fail | Prevention |
|---|---|
| Generic content that nobody approves | Track approval rate; rejection reasons feed the next run; fix quality before adding Wave 2 |
| One client's data appears in another's draft | T-15, plus planted marker text in tests |
| A web page tells an agent to do something | No shell, drafts only, red-team in T-42 |
| 38 agents burn the usage limit | Only enabled agents run; model tiers; cost measured in T-40 |
| Business data is lost, as it is not in git | Backup is yours; the README will include one command to export a business |

## 13. Branches and related repos

- No branches or worktrees to triage. The empty `.claude/worktrees/` folder is left alone.
- Growixa and Sendrin each have an uncommitted change. Nobody touches it.
- No shared services are affected in v1. A future Growixa link goes through an adapter and a versioned API.

## 14. Open questions for the owner

1. **Business data:** it is not in git. Default: each business lives on one machine.
2. **GitHub plan:** still assumed Free.

## 15. What happens after approval (Phase 3)

1. An owner runs T-00 (commands will be provided), because agents may not push to `main`.
2. On `chore/agent-ecosystem`: scaffold, hooks, CI, then the guardrail self-test at all three levels.
3. One small Low-risk task end to end as a trial.
4. You get the evidence and a PR. Feature work starts only after you merge it and CI is green.
