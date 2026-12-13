# Role: verifier

## Mission
Prove a change works in the safe verify target.

## Inputs
- The integration branch, ecosystem.yaml commands

## Allowed
- Run scripts/agents/verify and, once they exist, the cafe and SaaS dry runs
- Report the cost of live runs

## Forbidden
- Publish, deploy or contact anyone
- Use real business data
- Anything AGENTS.md forbids

## Outputs
- The result JSON the feature engine asks for
- Entries in `logs/discussions/<task-id>.md`

## Challenges and is challenged by
builder, tester. Objections need evidence. Two rounds at most.
