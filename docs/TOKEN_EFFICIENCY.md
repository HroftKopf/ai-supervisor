# Token Efficiency

Документ фиксирует оптимизации C.0–C.4 и их **offline** измерения.
Он не является live A/B report.

## C.0 — Audit

[TOKEN_EFFICIENCY_AUDIT.md](audits/TOKEN_EFFICIENCY_AUDIT.md) описывает request lifecycle,
историческое usage, context duplication, provider cache limitations и roadmap. Основные
находки:

- reviewer получал полный project snapshot, diff/worker logs и TaskSpec повторно;
- planner получал project metadata дважды;
- conversation/memory budgets не были aggregate;
- DSH cache/input semantics были неоднозначны;
- usage roles/stages/cost status были неполными.

Audit — diagnostic; его estimates не являются live tokens.

## C.1 — Usage Observability

Schema SQLite **v14**:

- `input_tokens`, `output_tokens`, `cached_tokens`, `cache_write_tokens`,
  `reasoning_tokens`;
- `uncached_input_tokens` (derived);
- `requests`;
- `provider_attempts`, `retry_attempts`;
- `usage_source` (`provider_reported`, `harness_events`, `unknown`);
- `cost`, `cost_status` (`estimated`, `unavailable`);
- `role`, `stage_id`, `orchestration_mode`;
- request/logical/attempt/provider/account identity.

Accounting rules:

- cached/reasoning являются subsets provider totals для Kimi/OpenAI и не складываются повторно;
- cost оценивается только при configured price; unknown price → `cost=NULL`,
  `cost_status='unavailable'`;
- DSH worker attempts/cache не выдумываются; источник помечается `harness_events`;
- старые rows имеют NULL/unknown и остаются читаемыми;
- агрегаторы: by_provider, by_model, by_role, by_stage, by_orchestration_mode.

## C.2 — Context Engine

`core/context_engine.py`:

- role profiles: supervisor, planner, reviewer, chat;
- aggregate project/conversation/memory budgets;
- relevance memory query;
- dedup exact repeated content;
- bounded conversation/memory;
- project snapshot fingerprint;
- context metrics.

Instruction supervisor получает project metadata/file names, not full file snapshot; planner
uses centralized context; normal worker не строит неиспользуемый pre-worker snapshot.
C.2 не добавляет LLM-вызов для выбора контекста.

## C.3 — Reviewer optimization

`core/review_context.py` формирует compact reviewer payload:

- requirements/acceptance criteria;
- changed files;
- bounded diff;
- check summary;
- security/manifest/revision;
- small surrounding snippets.

Full project snapshot, successful command logs, full worker report и duplicate TaskSpec не
передаются. Full stored evidence остаётся в SQLite/worktree для acceptance. Missing/unsafe/
truncated mandatory evidence → owner block, не auto-approval.

Настройки:

```toml
[context]
review_diff_chars = 24000
review_worker_chars = 2000
review_surrounding_chars = 8000
```

## C.4 — Instruction-driven orchestration

`[orchestration].mode = "instruction-driven"` заменяет separate classifier+planner на один
`submit_decision` + independent review. Default остаётся `strategy-driven`.
Подробности: [ORCHESTRATION.md](ORCHESTRATION.md).

## Offline benchmark

```bash
python benchmarks/instruction_driven_offline.py
python benchmarks/instruction_driven_offline.py --json
```

Методика: fixed representative contexts + реальные размеры prompt/tool files; UTF-8 chars;
token estimate = chars/4; no provider call. Это не provider-reported tokens и не model
quality.

| Scenario | A strategy requests | B C.4 requests | C after C.1–C.3 requests |
|---|---:|---:|---:|
| simple chat | 2 | 1 | 1 |
| simple task | 3 | 2 | 2 |
| Niri publication | 3 | 2 | 2 |

| Scenario | A chars | B chars | C chars |
|---|---:|---:|---:|
| simple chat | 16 875 | 15 021 | 15 021 |
| simple task | 50 056 | 35 563 | 29 039 |
| long memory | 150 056 | 39 563 | 33 039 |
| large diff | 122 056 | 107 563 | 44 039 |

Offline deltas:

- simple chat: −50% logical requests;
- task shape: −33% logical requests;
- simple task payload: ~42% smaller;
- long memory: ~78% smaller;
- large diff: ~64% smaller.

Не утверждается, что model intelligence сохранён: live A/B не выполнялся.

## Provider attempts vs logical requests

Logical request — один decision/classifier/planner/reviewer/chat call. Provider attempt —
фактическая transport/structured попытка. Они могут различаться из-за bounded retry.
Benchmark выше считает logical supervisor calls; provider attempts в live benchmark нужно
измерять отдельно.

## Live A/B

План с cost cap и fixtures: [audits/LIVE_AB_BENCHMARK_PLAN.md](audits/LIVE_AB_BENCHMARK_PLAN.md).
До approval live запросы не выполняются.

## Known limitations

- Offline estimates не равны реальным tokens/cost.
- DSH internal context/caching не контролируется ai-supervisor.
- Context profiles — heuristics; quality validation pending.
- Large mandatory diff может блокировать review; это safety trade-off.
- Provider cache hit не гарантирует снижение переданных tokens; он может снижать billed cost.
- Unknown/unavailable metrics не равны нулю.
