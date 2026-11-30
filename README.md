# AI Supervisor

AI Supervisor — security-first, provider-agnostic multi-agent environment для автономной
разработки через Telegram. Управляющие модели принимают интеллектуальные решения; Python
runtime отвечает за детерминированное исполнение, контекст, ресурсы, approvals и проверку
результата.

> **Статус:** Phase 2.9.3. Instruction-driven orchestration реализован как
> **экспериментальный** режим. По умолчанию используется `strategy-driven`. Offline
> regression tests пройдены; live A/B-проверка качества и token consumption ещё не выполнялась.

## Философия

**Интеллект принадлежит агентам. Детерминированное исполнение, управление ресурсами и
безопасность принадлежат runtime.**

- Supervisor понимает намерение, выбирает подход, декомпозирует задачу и оценивает evidence.
- Executor исследует репозиторий и выполняет инженерную работу.
- Python runtime создаёт контекст, управляет состоянием, permissions, approvals и
  validation, считает usage и обеспечивает безопасную интеграцию.
- Prompt не является границей безопасности: sandbox, approvals и Git-политика проверяются кодом.

AI Supervisor не является «обёрткой над Telegram» и не пытается воспроизвести reasoning
модели набором жёстких стратегий. Legacy strategy-driven режим сохранён для совместимости и
сравнения.

## Возможности

- Telegram long polling, owner-only private chat, дедупликация update.
- Natural-language chat и delegate-to-executor workflow.
- DeepSeek Harness в отдельном bwrap sandbox с изолированным worktree и DSH_HOME.
- Provider-agnostic supervisory roles: Kimi, OpenAI Responses API, OpenAI-compatible endpoint.
- Deterministic task state machine, worktree lifecycle, Git commits, ff-only integration.
- COMPOSITE stage DAG: config import, commit, validation, GitHub, publish, Kimi analysis,
  DeepSeek change.
- Independent reviewer, deterministic validation, evidence manifest и acceptance gate.
- Owner amendments с revision history; approvals для внешних/опасных операций.
- Request deduplication на уровне SQLite, immutable original request.
- Команды `/chat`, `/task`, `/auto`, `/accept`, `/amend`, `/revisions`, `/request retry` и
  диагностика `/usage`, `/provider`, `/doctor`.
- Context Engine с role-aware бюджетами и compact reviewer payload.
- Usage accounting с provider/model/role/stage/mode attribution; unknown pricing явно
  обозначается как unavailable.
- Offline benchmark и evaluation без обязательных платных запросов.

## Архитектура

```mermaid
flowchart LR
    U[Owner in Telegram] --> T[Telegram handlers]
    T --> R[Python runtime / Orchestrator]

    R --> S[Supervisor LLM]
    S -->|chat / clarification / TaskSpec| R
    R --> Q[Task queue and state]
    Q --> E[DeepSeek Harness executor]
    E --> W[Isolated worktree + bwrap]
    W --> V[Deterministic validation + evidence]
    V --> S
    V --> A[Acceptance gate + approvals]
    A --> G[Git integration / publication]

    R --- DB[(SQLite WAL)]
    R --- C[Context Engine]
    R --- U2[Usage accounting]
    R --- SEC[Security controls]
```

Подробнее: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

### Ответственности

| Компонент | Отвечает за | Не отвечает за |
|---|---|---|
| Supervisor LLM | intent, approach, decomposition, delegation, review | исполнение команд, approvals, sandbox |
| DeepSeek Harness | исследование репозитория, код, tools, debugging | merge/push, owner approvals, security policy |
| Python runtime | state, context, permissions, validation, usage, Git safety | интеллектуальный выбор решения |
| Context Engine | role-aware budgets, dedup, snapshot fingerprint | reasoning модели |
| Security layer | bwrap, allowed roots, approvals, redaction, Git policy | доверие prompt-инструкциям |

## Режимы orchestration

```toml
[orchestration]
mode = "strategy-driven" # default
# mode = "instruction-driven"
```

| Режим | Поведение | Статус |
|---|---|---|
| `strategy-driven` | отдельные classifier и planner, существующие strategies | default, compatibility baseline |
| `instruction-driven` | один validated `submit_decision` для intent + approach + TaskSpec | experimental, offline regression passed |

Instruction-driven не является default. Он не отменяет legacy strategies и не заменяет
independent review или acceptance. Подробности, provider compatibility и ограничения:
[docs/ORCHESTRATION.md](docs/ORCHESTRATION.md).

## Безопасность

Защита обеспечивается runtime-механизмами, а не только инструкциями в prompt:

- bubblewrap: read-only `/usr`, минимальный `/etc`, отдельные PID/IPC/UTS/network namespaces;
- строгие `allowed_project_roots`, запрет `/`, `$HOME` и выхода за root;
- owner-only numeric Telegram ID и private chat;
- `ApprovalService`: TTL, single-use, action/revision binding;
- redaction секретов в логах, отчётах, diff, Telegram и памяти;
- GitAuthManager: токен только через временный askpass, host allowlist, без force;
- egress allowlist через Unix-socket proxy;
- immutable request revision и evidence manifests;
- deterministic validation, independent reviewer, acceptance tokens;
- ff-only merge конкретного проверенного SHA;
- COMPOSITE publication guards и remote SHA verification.

Известные ограничения и threat model: [docs/SECURITY.md](docs/SECURITY.md).
Система не заявляет абсолютную защиту и не проходила независимый security audit.

## Контекст и token efficiency

- Context Engine: role profiles, aggregate budgets, deduplication, snapshot fingerprint.
- Reviewer получает compact evidence payload; полный evidence хранится в SQLite/worktree.
- Instruction-driven режим убирает отдельный classifier для auto-flow.
- Usage storage различает provider-reported, derived и unavailable значения.
- Unknown pricing не считается бесплатным вызовом.

Offline benchmark (не live API): task-shaped workflow 3 → 2 supervisor requests, simple chat
2 → 1. Serialized payload в synthetic fixtures уменьшается, но model quality и live token
savings не подтверждены. Методика и ограничения:
[docs/TOKEN_EFFICIENCY.md](docs/TOKEN_EFFICIENCY.md).

## Быстрый старт

Требования: Linux, Python 3.12+, Git, bubblewrap, SQLite с FTS5.

```bash
sudo pacman -S --needed python git bubblewrap sqlite

cd ~/Projects/ai-supervisor
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'

cp config.example.toml config.toml
$EDITOR config.toml
cp .env.example .env
chmod 600 .env
$EDITOR .env

ai-supervisor doctor
ai-supervisor run
```

Подробная установка: [docs/QUICK_START.md](docs/QUICK_START.md) и
[docs/INSTALL.md](docs/INSTALL.md).

## Конфигурация

- `config.toml` — non-secret settings.
- `.env` — credentials и personal IDs; mode `600`, не в Git.
- `AI_SUPERVISOR_CONFIG` — альтернативный config path.

Основные секции:

```toml
[orchestration]
mode = "strategy-driven"

[scheduler]
max_workers = 3

[task_limits]
max_rework = 3
max_task_minutes = 45

[context]
max_project_context_chars = 30000
max_diff_chars = 80000
review_diff_chars = 24000

[sandbox]
backend = "bwrap"
memory_mb = 4096
```

Полный справочник: [docs/CONFIGURATION.md](docs/CONFIGURATION.md). Не включайте реальные
credentials в примеры и отчёты.

## Примеры

Обычный вопрос:

```text
Объясни, чем отличаются эти два подхода?
```

Явный чат без classifier:

```text
/chat Объясни текущую архитектуру проекта
```

Задача через planner:

```text
/task Добавь в README раздел про установку и проверь тесты
```

Auto-режим:

```text
/auto Проверь, почему падает тест, и исправь причину
```

Проверка результата:

```text
/diff 1
/logs 1
/report 1
/accept 1
```

Полный command reference: [docs/USER_GUIDE.md](docs/USER_GUIDE.md).

## Провайдеры

- **Kimi** — текущий supervisor по умолчанию; Chat Completions, tools, reasoning.
- **OpenAI** — Responses API adapter; strict structured output, reasoning effort.
- **OpenAI-compatible** — Chat Completions endpoint; capabilities зависят от сервера.
- **DeepSeek Harness** — executor, не control-provider.

No automatic fallback между платными API. Provider capability matrix, cache/tool assumptions
и live-validation gaps: [docs/PROVIDERS.md](docs/PROVIDERS.md).

## Документация

- [QUICK_START.md](docs/QUICK_START.md) — установка и первый запуск.
- [USER_GUIDE.md](docs/USER_GUIDE.md) — проекты, задачи, команды, Git, usage.
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — компоненты и lifecycle.
- [ORCHESTRATION.md](docs/ORCHESTRATION.md) — стратегии, instruction-driven, decision protocol.
- [PROVIDERS.md](docs/PROVIDERS.md) — provider abstraction и ограничения.
- [CONFIGURATION.md](docs/CONFIGURATION.md) — все настройки.
- [SECURITY.md](docs/SECURITY.md) — threat model и контроли.
- [TOKEN_EFFICIENCY.md](docs/TOKEN_EFFICIENCY.md) — C.1–C.4 и offline benchmark.
- [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) — диагностика.
- [DEVELOPMENT.md](docs/DEVELOPMENT.md) — тесты, структура, правила изменений.
- [ROADMAP.md](docs/ROADMAP.md) — статус и следующие шаги.
- [docs/audits](docs/audits/) — исторические аудиты и compatibility reports.
- [docs/HISTORICAL.md](docs/HISTORICAL.md) — индекс старых phase reports.

## Разработка и проверки

```bash
ruff check .
pytest -q
python benchmarks/instruction_driven_offline.py
python benchmarks/run_offline.py
python scripts/audit_secrets.py
ai-supervisor config-audit
```

Текущая локальная проверка: **250 passed, 4 skipped**. Coverage и ограничения:
[docs/TESTING.md](docs/TESTING.md). Интеграционный DSH/bwrap тест:

```bash
AI_SUPERVISOR_RUN_INTEGRATION=1 pytest -q tests/test_worker_integration.py
```

## Статус и ограничения

Реализовано и покрыто offline tests:

- request deduplication, immutable source request, revisions/amendments;
- provider-scoped quota и owner-approved recovery;
- evidence manifest, acceptance gate, immutable SHA merge;
- C.1 usage observability, C.2 Context Engine, C.3 reviewer optimization;
- C.4 experimental instruction-driven orchestration.

Не завершено или не подтверждено live:

- instruction-driven live A/B и provider compatibility (Kimi thinking/tool schema,
  OpenAI strict `anyOf`);
- полная Budget Engine reservation model;
- live Telegram Bot API и платный DeepSeek endpoint;
- независимый security audit;
- legacy strategy removal (не гарантирована).

## Roadmap

Ближайшие направления:

1. C.4 live validation и provider matrix.
2. Prompt/cache/context monitoring по реальным usage данным.
3. Budget Engine reservations и unknown-usage reconciliation.
4. Live A/B с явным cost cap.
5. Возможное упрощение orchestrator только после measurements.

Подробно: [docs/ROADMAP.md](docs/ROADMAP.md).
