# Marketing Agent: architecture (DRAFT, Phase 2)

Status: proposed, waiting for owner approval. Nothing described here exists yet.

## 1. Overview

The owner works in Claude Code. A small Python program, `mat`, owns the state, the rules and the approval gate. A local web UI shows everything and is where approvals are signed.

```mermaid
flowchart TB
  Owner((Owner))
  subgraph CC[Claude Code]
    CMD[Slash commands<br/>/onboard /strategy /daily-run ...]
    AG[38 marketing subagents<br/>no shell access]
  end
  UI[Local web UI<br/>127.0.0.1 only]
  subgraph CORE[mat: Python core]
    ORC[Orchestrator<br/>state, retries, module switches]
    VAL[Validators<br/>schema, compliance, isolation]
    GATE[Approval gate<br/>signature + content hash]
    ADP[Adapters<br/>manual and mock in v1]
  end
  DATA[(businesses/slug/<br/>brand-brain, config, pipeline,<br/>approval-queue, reports)]
  EXT[[Social, email, CRM, ads<br/>later, one at a time]]

  Owner --> CMD --> ORC
  Owner --> UI --> GATE
  ORC -->|job + allowed files| AG
  AG -->|drafts| VAL --> DATA
  ORC <--> DATA
  UI --> DATA
  GATE --> ADP -.-> EXT
```

Pipeline for each business:

```mermaid
flowchart LR
  ON[Onboarding] --> ST[Strategy] --> SA{Owner approves<br/>strategy}
  SA --> R[Research] --> C[Creative] --> P[Production] --> Q{Approval queue}
  Q -->|approve| D[Distribution<br/>v1: files to post by hand]
  Q -->|edit| C
  Q -->|reject + reason| L
  D --> RP[Reporting] --> L[Learning loop] --> R
```

## 2. Key design decisions

| # | Decision | Why |
|---|---|---|
| A1 | The gate is code, not a prompt. `mat publish` refuses any item without a valid signed approval. | A prompt can be ignored or manipulated. |
| A2 | Only **approve** needs the owner's passphrase, typed in the local UI or the owner's own terminal. It signs (Ed25519) the item's content hash, business, channel, time and spend cap. Edit and reject also work in chat. | Text typed in chat is visible to the model, so a chat "approve" could be imitated. Any later edit changes the hash and voids the approval. |
| A3 | Marketing subagents get no shell and no Agent tool. They write drafts only to their job folder. | Less damage if a web page contains hostile instructions. |
| A4 | Each job is bound to one business. A `PreToolUse` hook denies file access to any other business. `--all` runs businesses one after another, with fresh subagents. | Prevents data leaking between businesses. |
| A5 | Onboarding and the strategy discussion run in the main conversation, not a subagent. | They need to interview the owner; subagents are built for delegated work. |
| A6 | Web content is data, never instructions. Research agents cannot edit the Brand Brain; they propose changes. | Prompt injection. |
| A7 | The learning loop appends to `learnings.md`. Changes to any other Brand Brain file are proposals the owner accepts. | Stops slow drift of prices, claims and voice. |
| A8 | Agent and skill sources live in `product/`. `mat setup` generates `.claude/agents/` and `.claude/skills/` from them. | AgentKit always treats `.claude/` as protected, so otherwise every prompt edit would be High risk. See PLAN section 5. |
| A9 | Tool permissions live apart from prompts, in `product/agents/permissions.yaml`, which **is** protected. | Prompt edits stay easy; giving an agent more power does not. |
| A10 | Scores rank drafts against each other using a written rubric. They are not presented as predictions of reach. | No fabricated certainty. |

**Limit of A2:** signatures stop an agent from approving by accident or imitation. They do not protect against someone who controls the whole computer account. Before the first real adapter goes live, run it under a separate OS user or a server.

## 3. Agents (38 + orchestrator)

Wave 1 is the 14-agent core, marked **W1**. W2 and W3 follow after the core works.
Every agent reads `profile.md`, `voice.md` and `compliance.md`. The last column lists what it reads in addition.

| Agent | Department | Wave | Produces | Also reads |
|---|---|---|---|---|
| onboarding | core | **W1** | all 11 Brand Brain files | owner answers, website |
| strategy | core | **W1** | `strategy.md`, `config.json` | whole Brand Brain, playbooks |
| trend-scout | research | **W1** | cited trends | icp, channels, content-pillars |
| competitor-analyst | research | **W1** | competitor breakdown | competitors |
| audience-listener | research | W2 | audience phrases and questions | customer-language, icp |
| hook-writer | creative | **W1** | hook options | icp, customer-language, learnings |
| hook-judge | creative | **W1** | scores 0-100 with reasons | icp, learnings |
| script-writer | creative | **W1** | video scripts | offers, content-pillars |
| copywriter | creative | **W1** | posts, captions, carousels, emails | offers, customer-language |
| offer-cta | creative | W2 | lead magnets, keyword funnels | offers, goals |
| compliance-checker | creative | **W1** | pass / fail per claim | offers |
| visual-director | production | **W1** | storyboards, shot lists | channels |
| video-avatar-generator | production | W3 | video files through an adapter | channels |
| image-carousel-designer | production | W2 | images through an adapter | channels |
| editor | production | W3 | captions, b-roll and music plan | channels |
| quality-scorer | production | **W1** | quality score with reasons | goals, learnings |
| scheduler | distribution | **W1** | channel and time plan | channels, goals |
| repurposer | distribution | W2 | channel variants | channels |
| community | distribution | W2 | reply drafts | offers, customer-language |
| local-seo-gbp | distribution | W2 | Google Business Profile drafts | offers |
| ad-creative-builder | paid_ads | W3 | ad variants | offers, icp |
| campaign-planner | paid_ads | W3 | campaign plan | goals |
| budget-guard | paid_ads | W3 | waste alerts | goals |
| ab-test-manager | paid_ads | W3 | test plans and results | learnings |
| flow-builder | messaging | W2 | email, SMS, WhatsApp flows | offers, goals |
| broadcast-writer | messaging | W2 | broadcast drafts | offers |
| send-time-optimizer | messaging | W3 | send-time suggestions | learnings |
| lead-finder | growth_sales | W3 | lead list with sources | icp |
| lead-qualifier | growth_sales | W3 | qualified leads with reasons | icp |
| outreach-sequencer | growth_sales | W3 | sequence drafts | offers, icp |
| follow-up | growth_sales | W3 | follow-up drafts | offers |
| crm-sync | growth_sales | W3 | proposed CRM changes | channels |
| review-requester | reputation | W2 | review request drafts | customer-language |
| review-responder | reputation | W2 | review reply drafts | customer-language |
| referral-loyalty | reputation | W2 | campaign drafts | offers |
| analyst | reporting | W2 | metrics per channel and item | goals, channels |
| morning-brief | reporting | **W1** | one-page daily brief | goals |
| learning-loop | reporting | **W1** | additions to `learnings.md`, proposals | learnings |

With no analytics connected, the morning brief covers pipeline activity, approvals and any numbers the owner enters. It writes "no data" for the rest.

## 4. Files

```
product/
  agents/<agent>.md            38 agent sources: role, inputs, outputs, quality bar, files to read
  agents/permissions.yaml      tools per agent (protected)
  skills/<command>/SKILL.md    12 slash commands
  playbooks/*.md               local, ecommerce, b2b-saas, agency, coach-creator,
                               restaurant, healthcare, real-estate, education, custom
  brand-brain-template/        11 files
  schemas/                     config, job, queue item, approval, status
src/marketing_agent/
  cli.py  orchestrator.py  store.py  validate.py  approval.py  isolation.py
  adapters/                    base, manual, mock
  ui/                          server, templates, styles
businesses/                    GIT-IGNORED, except sample-cafe/ and sample-saas/
  <slug>/
    brand-brain/  strategy.md  config.json
    pipeline/status.json  pipeline/runs/<run-id>/
    approval-queue/<item-id>/  content, preview, scores, compliance, rationale
    published/  reports/
    activity.jsonl
.claude/agents/ .claude/skills/  generated by `mat setup`, git-ignored
tests/                         unit, isolation, approval gate, dry runs
README.md                      add a business in under 10 minutes
```

## 5. Commands

| Command | What it does |
|---|---|
| `/onboard <business>` | Interview, website research, Brand Brain |
| `/strategy <business>` | Playbook, strategy, config; waits for approval |
| `/daily-run [business or all]` | Runs the enabled modules up to the approval queue |
| `/research` `/create` `/produce` `/report` `<business>` | Runs one stage |
| `/approve <business>` | Shows the queue; takes edits and rejections; opens the UI for approvals |
| `/publish <business>` | Hands approved items to their adapter (v1: files plus posting instructions) |
| `/businesses` | Lists businesses and their status |
| `/learn <business>` | Runs the feedback loop now |
| `/ui` | Opens the local web UI (added, because you asked for one) |

## 6. Web UI

Same idea as AgentKit: the files are the source of truth, and the UI is a local window onto them.

| Screen | Shows | Owner can |
|---|---|---|
| Businesses | Status, items waiting, last run, KPIs against target | Open, pause, resume |
| Approval queue | Preview per channel, scheduled time, scores, compliance result, rationale | Approve, edit with notes, reject with reason |
| Pipeline | Current stage, failures, retries | Copy the command to run next |
| Brand Brain | The 11 files, strategy, enabled modules | Approve the strategy, accept or decline proposals |
| Reports | Morning briefs, learnings | Enter results by hand |
| Activity | What each agent did, for which job | Filter |

- **Stack:** FastAPI, server-rendered pages, a little plain JavaScript. No Node build.
- **Safety:** listens on 127.0.0.1 only; checks Host and Origin; CSRF tokens; drafts are escaped and shown under a strict content security policy, because they may contain text copied from the web.
- **Not in v1:** logins, remote access, starting agents from the browser. Agents run from Claude Code.

## 7. Config schema

- Schema: [config.schema.json](../../product/schemas/config.schema.json)
- Samples: [café](examples/sample-cafe.config.json), [B2B SaaS](examples/sample-saas.config.json)

It rejects unknown keys, unsafe business slugs, secrets in place of env var names, paid ads with a zero budget, agents in the wrong department and a missing approver.

## 8. Dry runs (the verify target)

| | Sample café | Sample B2B SaaS |
|---|---|---|
| Playbooks | local + restaurant | b2b-saas |
| Language | Hinglish, English | English |
| Channels | Instagram, Google Business Profile, WhatsApp | LinkedIn, blog, email |
| Presenter | Owner on camera | Faceless |

Two levels: an **automated** run with recorded agent outputs, free and repeatable in CI, and a **live** run with real agents before each wave is accepted. Both businesses are fictional and labelled so.
