# Testing and Verification

## Базовые команды

```bash
cd ~/Projects/ai-supervisor
. .venv/bin/activate

ruff check .
pytest -q
python scripts/audit_secrets.py
ai-supervisor config-audit
```

## Текущий локальный результат

Дата фиксации: 2026-11-30.

| Проверка | Результат |
|---|---|
| `pytest -q` | **251 passed, 4 skipped** |
| Statement coverage | **69%** |
| Branch coverage | **53%** |
| Combined coverage | **65%** |
| `AI_SUPERVISOR_RUN_INTEGRATION=1 pytest -q tests/test_worker_integration.py` | **2 passed** |
| Ruff | без ошибок |
| Secret audit | `findings=0` |
| Config audit | без вывода credentials |

Coverage не доказывает production correctness. Telegram Bot API, production SQLite,
реальная GitHub-публикация и платный DeepSeek/Kimi endpoint в этом прогоне не использовались.

## Test isolation

`tests/conftest.py` создаёт временные `config.toml` и `.env` из `config.example.toml` с
synthetic credentials. Тесты не читают пользовательский `config.toml`, `.env` или
orchestration mode. Fixture явно использует `strategy-driven`; instruction-driven тесты
переключают режим локально. Полный suite проходит независимо от выбранного пользователем
режима, локальный config не перезаписывается.

Live Kimi tests запускаются только при `AI_SUPERVISOR_RUN_LIVE_KIMI=1` и требуют явный
`AI_SUPERVISOR_LIVE_CONFIG`; обычный suite их не запускает.

## Integration / mock

```bash
AI_SUPERVISOR_RUN_INTEGRATION=1 pytest -q tests/test_worker_integration.py
```

Локальный mock Messages API:

```bash
python scripts/mock_deepseek_api.py --port 8765 &
export DEEPSEEK_API_KEY=test
export DEEPSEEK_BASE_URL=http://127.0.0.1.nip.io:8765/v1
AI_SUPERVISOR_RUN_INTEGRATION=1 pytest -q tests/test_worker_integration.py
```

Это проверяет DSH runtime в bwrap, `sdk-minimal`, patch session-log upload, base URL, usage и
`completed`; модель не вызывается.

## Offline benchmarks

```bash
python benchmarks/run_offline.py
python benchmarks/instruction_driven_offline.py
python benchmarks/instruction_driven_offline.py --json
```

Оба benchmark не используют платные API. Instruction benchmark измеряет offline serialized
sizes/estimated tokens, а не quality или live cost.

## Coverage

```bash
coverage erase
coverage run --branch --source=src/ai_supervisor -m pytest -q
coverage report -m
coverage json -o coverage.json
```

## Documentation checks

- CLI commands проверяются по `src/ai_supervisor/cli.py`.
- Telegram commands проверяются по регистрации в `telegram/handlers.py`.
- Config keys — по `config.py`/`config.example.toml`.
- Внутренние Markdown links проверяются скриптом/вручную.
- Mermaid syntax проверяется доступным tooling; если CLI отсутствует, это указывается.
- Secret audit обязателен перед commit.

## Что покрыто тестами

- config migration/validation, redaction, path traversal, allowed roots;
- owner middleware/private chat/dedup;
- approvals/expiry/single-use/action binding;
- Kimi streaming/tool/reasoning/usage;
- orchestrator chat/task/rework/stop/accept/merge;
- COMPOSITE stages/approvals/recovery/publication guards;
- bwrap/egress/sandbox;
- SQLite migrations/WAL/FTS5/corruption/lifecycle;
- GitAuthManager and local Git integration;
- request dedup/idempotency, revision/amendment isolation;
- evidence manifests, acceptance gates, instruction-driven decision paths;
- C.1 usage attribution, C.2 context budgets, C.3 compact review;
- provider recovery and quota persistence.

## Not verified live

- real Telegram getMe/long polling/buttons;
- paid Kimi/OpenAI/DeepSeek generation;
- real GitHub publication against a user repository;
- provider-specific cache/billing semantics;
- cross-provider instruction-decision compatibility.

Historical live-Kimi notes (including quota 429) are records, not current guarantees.
