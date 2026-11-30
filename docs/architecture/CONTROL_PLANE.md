# Control plane

Control plane: Telegram handlers → RequestEnvelope → Orchestrator → routing/planning/review →
ProviderRegistry. Security/approvals/budget are Python boundaries. Data plane remains DeepSeek
Harness in bwrap. See `docs/PHASE3_ARCHITECTURE.md` for future parallel design; Phase 3 is not
implemented.

## Orchestration modes (C.4)

`strategy-driven` is the default classifier + planner path. `instruction-driven`
uses one bounded `submit_decision` call and an optional single context request.
The decision is untrusted input; bwrap, approvals, validation, review, manifests,
acceptance tokens and publication guards remain authoritative. See
`docs/audits/INSTRUCTION_DRIVEN_ORCHESTRATION.md`.
