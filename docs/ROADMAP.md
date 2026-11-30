# Roadmap

Roadmap reflects current repository state, not aspirational parity with other platforms.

## Completed implementation, pending live verification

- **C.0** Token Consumption Audit.
- **C.1** Usage Observability: schema v14, role/stage/mode attribution, attempts, cost status.
- **C.2** Context Engine: role profiles, aggregate budgets, dedup, fingerprints.
- **C.3** Reviewer Optimization: compact evidence payload, surrounding changes, safe escalation.
- **C.4** Instruction-Driven Orchestration: experimental unified decision, default remains
  strategy-driven.

These components passed offline regression/evaluation where noted. Live API quality, cost and
provider compatibility are not yet validated.

## Pending

1. Live A/B benchmark with explicit cost cap and provider matrix.
2. Prompt/cache optimization based on measured provider data.
3. Budget Engine reservations and unknown-usage reconciliation.
4. Provider compatibility verification (Kimi thinking/tool choice, OpenAI strict `anyOf`,
   OpenAI-compatible capabilities).
5. Context profile quality validation; tune without weakening evidence.
6. Potential legacy strategy removal **only after** live quality/cost measurements; not assumed.
7. Further orchestration simplification and observability improvements.

## Explicit non-goals for now

- No automatic paid fallback between providers.
- No weakening of bwrap/approvals/validation/acceptance.
- No claim of superiority over other platforms.
- No production Telegram/DB modifications without owner approval.
- No live paid benchmark without approval.

## References

- [TOKEN_EFFICIENCY.md](TOKEN_EFFICIENCY.md)
- [audits/LIVE_AB_BENCHMARK_PLAN.md](audits/LIVE_AB_BENCHMARK_PLAN.md)
- [audits/INSTRUCTION_DRIVEN_ORCHESTRATION.md](audits/INSTRUCTION_DRIVEN_ORCHESTRATION.md)
- [audits/PROVIDER_COMPATIBILITY.md](audits/PROVIDER_COMPATIBILITY.md)
