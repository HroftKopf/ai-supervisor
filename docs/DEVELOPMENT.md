# Development

## Структура

```text
src/ai_supervisor/
  agents/          supervisor, prompts, evaluation adapters
  providers/       Kimi/OpenAI/compatible adapters, registry, state
  core/            orchestrator, context, usage, validation, review, acceptance, Git
  memory/          SQLite, tasks, conversations, revisions, requests, memories
  telegram/        handlers, notifier, auth
  worker_runner.py bwrap-side DSH runner
tests/             unit/regression/integration tests
benchmarks/        offline infrastructure and instruction benchmarks
docs/              user/architecture/security/audits/history
config/            DSH patches
```

## Правила изменений

- Source of truth — код, schemas, CLI и tests, не старые phase reports.
- Не ослабляйте bwrap, allowed roots, approvals, redaction, GitAuthManager, egress,
  revision/evidence/acceptance guards.
- Не добавляйте автоматический fallback между платными providers.
- Не меняйте schema без migration + backup test.
- Не логируйте prompts/credentials/raw confidential command output.
- Documentation changes не должны менять поведение prompts/orchestration.

## Тесты

```bash
ruff check .
pytest -q
AI_SUPERVISOR_RUN_INTEGRATION=1 pytest -q tests/test_worker_integration.py
python benchmarks/instruction_driven_offline.py
python benchmarks/run_offline.py
python scripts/audit_secrets.py
ai-supervisor config-audit
```

Текущий baseline: **251 passed, 4 skipped**; coverage ~69% statements / 53% branches.
Coverage не является доказательством production correctness.

## Изменение prompts

Prompt files versioned в `src/ai_supervisor/prompts/manifest.json`. При изменении:

1. bump manifest version;
2. сохраните baseline;
3. обновите prompt tests/evaluation;
4. не смешивайте prompt change с security/runtime change в одном commit.

Documentation-only phase не изменяет active prompts.

## Schema changes

- migration additive или с явным планом;
- backup before migration;
- update `tests/test_migrations.py`;
- preserve legacy rows;
- не удаляйте user data автоматически.

## Provider changes

- реализуйте capability flags явно;
- distinguish measured/estimated/unavailable usage;
- preserve structured/tool/thinking behavior;
- no paid requests in tests;
- update [PROVIDERS.md](PROVIDERS.md) and compatibility assumptions if behavior changes.

## Docs

- README — обзор; USER_GUIDE — owner workflows; ARCHITECTURE/ORCHESTRATION — design;
  CONFIGURATION — parameters; SECURITY — threat model; TOKEN_EFFICIENCY — measurements.
- Historical phase reports and audits preserved in [HISTORICAL.md](HISTORICAL.md).
- Verify commands against `telegram/handlers.py` and `cli.py`; do not invent flags.
