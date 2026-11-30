# Offline benchmark

Run without network or paid APIs:

```bash
python benchmarks/run_offline.py
```

Measures synthetic infrastructure costs on a temporary SQLite database:

- message/memory search latency and result count;
- context-build latency and message count;
- task state-machine transition latency;
- scheduler latency for 20 no-op jobs;
- recovery latency and recovered task count;
- peak Python memory during context build.

It does not measure model quality or token savings.

Instruction-driven A/B/C offline benchmark:

```bash
python benchmarks/instruction_driven_offline.py
python benchmarks/instruction_driven_offline.py --json
```

It compares strategy-baseline, C.4 instruction-driven, and post-C.1–C.3 instruction-driven
serialized requests/context. Sizes are characters and `chars/4` estimates, not provider tokens.
No paid request is sent. Live benchmark plan:
`docs/audits/LIVE_AB_BENCHMARK_PLAN.md`.
