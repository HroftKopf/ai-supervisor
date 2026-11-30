# Orchestration

## Режимы

```toml
[orchestration]
mode = "strategy-driven" # default
# mode = "instruction-driven"
```

Оба режима используют один runtime, approvals, validation, review, evidence и acceptance
gates. Legacy strategies не удалены.

### strategy-driven

- classifier определяет chat/task;
- chat вызывает отдельный chat completion;
- task вызывает planner, который возвращает TaskSpec;
- reviewer вызывается после worker, если deterministic precheck прошёл.

Это default и compatibility/benchmark baseline.

### instruction-driven (experimental)

Один вызов `submit_decision` определяет:

- intent;
- chat/clarification/task/blocked/deterministic/context_request;
- необходимость делегации;
- TaskSpec для executor;
- acceptance criteria и ограничения.

Для task-shaped workflow это обычно **один supervisor decision + reviewer**, без отдельных
classifier+planner. Simple chat обрабатывается одним decision. Explicit `/task` сохраняет
planner path, поскольку intent уже задан. Explicit commands (например `/usage`, `/status`)
остаются deterministic Python fast paths без LLM.

Instruction-driven прошёл offline regression tests, но **не завершил live A/B** и не является
default.

## Decision protocol

`SupervisorDecision` (`models.py`) — validated Pydantic model. Action:

| Action | Смысл | Обязательное поле |
|---|---|---|
| `chat` | прямой ответ | `response` |
| `task` | делегировать executor | `task_spec` |
| `clarification` | один вопрос владельцу | `clarification` |
| `blocked` | безопасная остановка | `reason` |
| `deterministic` | `status`/`tasks`/`usage` | `operation` |
| `context_request` | один bounded context request | `context_query` |

Unknown/invalid actions отклоняются. Model-generated TaskSpec проходит существующий
preflight: unknown tools, CRITICAL permissions, unsupported SYSTEM/EXTERNAL типы, approval
requirements. Deterministic operations ограничены allowlist; произвольный код не исполняется.

Context request:

- не более одного дополнительного decision;
- поиск по ограниченной истории и памяти;
- добавленный текст ограничен;
- повторный request → безопасная ошибка;
- usage обоих decisions записывается отдельными событиями.

## Runtime authority

Supervisor может предложить действие, но не авторизовать его. Runtime остаётся authoritative
для:

- bwrap и allowed roots;
- owner/private chat;
- approval policy;
- validation/evidence;
- independent review;
- acceptance token/manifest/HEAD/branch/base;
- immutable SHA merge;
- COMPOSITE publication;
- provider quota.

Planning decision не означает acceptance. Review не означает merge. Acceptance не означает
push/publish.

## Context

Instruction decision получает project metadata/file names, bounded history, relevant memory
и capabilities; полный project snapshot не дублируется. C.2 ContextEngine применяет role
profiles и aggregate budgets. C.3 reviewer payload отделён от полного evidence.
Подробнее: [TOKEN_EFFICIENCY.md](TOKEN_EFFICIENCY.md).

## Failure handling

- invalid structured decision → bounded two-attempt structured retry, затем retryable/failed;
- unsupported action/capability → fail closed;
- provider failure → error, без legacy fallback, который мог бы повторить side effect;
- second context request → failure;
- repeated planner/reviewer loops ограничены task limits;
- no automatic worker restart после review/acceptance failure.

## Benchmark

```bash
python benchmarks/instruction_driven_offline.py
```

Offline A/B/C показывает request counts и serialized sizes, но не model quality и не live
token consumption. Live A/B plan: [audits/LIVE_AB_BENCHMARK_PLAN.md](audits/LIVE_AB_BENCHMARK_PLAN.md).
Implementation notes: [audits/INSTRUCTION_DRIVEN_ORCHESTRATION.md](audits/INSTRUCTION_DRIVEN_ORCHESTRATION.md).

## Rollback

```toml
[orchestration]
mode = "strategy-driven"
```

или `git revert` соответствующего C.4 commit. Schema v14 additive; downgrade не требуется.
