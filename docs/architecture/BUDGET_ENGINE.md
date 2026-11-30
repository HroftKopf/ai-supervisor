# Budget engine

Current status: **partial / not a reservation engine**.

Implemented:

- usage_events with tokens, cache, reasoning, attempts, role/stage/mode and cost status;
- per-task request/token checks (`ensure_kimi_budget`);
- daily/global usage limits;
- provider quota isolation/recovery.

Not implemented:

- atomic reserve/dispatch/reconcile/release lifecycle;
- per-account/cost hard caps;
- preflight reservation before every provider attempt;
- unknown-usage reconciliation after crash.

No hard financial cap is claimed. Planned order: observability → Context Engine → reviewer
optimization → live measurements → reservation design.
