# User Guide

[English README](../README.md) | [Русский README](../README.ru.md)

Практическое руководство владельца. Технические детали находятся в
[ARCHITECTURE.md](ARCHITECTURE.md), [ORCHESTRATION.md](ORCHESTRATION.md) и
[CONFIGURATION.md](CONFIGURATION.md).

## Авторизация и режим работы

Бот обслуживает только владельца:

- `TELEGRAM_OWNER_ID` — numeric ID;
- private chat only;
- сообщения и callback от других пользователей отклоняются;
- owner approvals обязательны для опасных операций.

Свободный текст можно писать обычным языком. Явные команды дают предсказуемый путь и,
для известных операций, не требуют supervisor LLM.

## Проекты

```text
/projects
/project
/project add <имя> <абсолютный-путь>
/project use <имя>
/project list
/project check
/project create <имя> [стек]
/project remove <имя>
/project test <команда>
/project build <команда>
/project instructions <текст>
/project desc <текст>
/project stack <текст>
/project permissions
/project remote <url>
/project budget <токены>
/project max-rework <число>
/project extra-read <путь1,путь2>
/project permission <allow_git_push|allow_remote_change|allow_system_changes|allow_config_import> on|off
/project import-config <source> <relative-destination> [--overwrite]
```

Проект должен быть Git-репозиторием внутри `security.allowed_project_roots`. Регистрация
проекта не изменяет файлы на диске. `/project import-config` требует approval и разрешён
только из явно заданных `extra_read_paths`.

## Запросы и задачи

Поведение auto-запросов зависит от режима `[orchestration].mode`.

| Запрос | `strategy-driven` | `instruction-driven` |
|---|---|---|
| обычный текст | отдельная классификация, затем chat или planner | единое решение супервизора; отдельный classifier/planner для обычного auto-flow не требуется |
| `/auto [текст]` | отдельная классификация, затем обработка | единое решение супервизора |
| `/task <текст>` | явная задача через planner | явная задача через planner; путь сохранён |
| `/chat <текст>` | прямой ответ без классификации | прямой ответ без классификации |
| `/amend`, `/revisions`, `/status`, `/usage` и другие deterministic-команды | без LLM там, где операция реализована детерминированно | то же поведение |

`/auto` без текста выводит подсказку; обычные сообщения обрабатываются в auto-flow.

`/amend` задаёт **полную новую редакцию**, а не patch. Amendment недоступен для running,
COMPOSITE с существующими stages, completed/integrated и опубликованных задач.

## Отслеживание

```text
/tasks
/queue
/status [id]
/task_info [id]
/agents
/logs [id]
/diff [id]
/report [id]
/report full
```

`/report full` показывает подробный отчёт для последней задачи; `/report <id>` — обычный
отчёт конкретной задачи. Комбинированный синтаксис `/report <id> full` handler не
поддерживает.

## Остановка и восстановление

```text
/pause [id]
/resume [id]
/stop [id]
/cancel [id]
/retry [id]
/rollback [id]
```

- `/pause` безопасно приостанавливает.
- `/resume` продолжает приостановленную/заблокированную задачу, если нет другой активной
  задачи в проекте.
- `/retry` повторяет неудачную/заблокированную задачу; не заменяет `/resume` для ожидающей
  approval.
- `/rollback` требует подтверждения и сохраняет patch.
- `/request retry <request_id>` повторяет retryable request после provider/network failure.

## Review, acceptance, publication

После работы executor:

1. deterministic validation;
2. reviewer при наличии необходимого evidence;
3. отчёт и кнопки;
4. acceptance gate;
5. ff-only merge проверенного commit SHA.

```text
/accept <task_id>
/rework <task_id>
/approve [approval_id]
/reject [approval_id]
/push [task_id]
```

`/accept` без подтверждённого manifest/evidence блокируется. Старые callback tokens не
принимают новый результат. `/push` использует GitHub/Git policy и approval; push без force.
Уже выполненный merge/push не повторяется: проверяется фактический SHA.

## Usage

```text
/usage today
/usage week
/usage month
/usage task <id>
```

Показываются input/output/cached/reasoning, requests и стоимость, если заданы цены.
`cost_status=unavailable` и `cost=null` означают отсутствие цены, а не бесплатный запрос.
Cached/reasoning tokens не должны складываться с input/output повторно. DSH worker может
предоставлять неполные метрики; такие значения помечаются как unavailable/unknown, а не
подменяются нулём.

## Provider operations

```text
/models
/provider info
/provider test [role]
/provider select <role> <provider>
/provider recover <provider-or-role>
```

`/provider test` проверяет connectivity/model listing, но не подтверждает generation quota.
`/provider recover` требует owner approval, выполняет минимальный generation probe и имеет
single-flight защиту. `/provider select` действует на новые запросы и не применяется к уже
запущенным задачам.

## Память

```text
/memory [query]
/memory add <текст>
/memory edit <id> <текст>
/memory stale <id> on|off
/memory delete <id>
```

Память — SQLite FTS5/структурированные записи; она не является approval или фактом.
Резюме диалога помечается как сгенерированное моделью.

## GitHub

```text
/github info <owner> <repo>
/github create <name> [private|public]
```

`info` принимает owner и repo отдельными аргументами. GitHub token задаётся только в `.env`.
Операции записи требуют approval. COMPOSITE publication проверяет validation stages,
manifest, branch/SHA и remote перед push.

## Ошибки и ограничения

- При quota exhaustion задача приостанавливается; `/provider recover` доступен только после
  проверки причины.
- Telegram Bot API и production Telegram в текущем окружении live не проверялись.
- OpenAI-compatible endpoint может не поддерживать required tool choice, reasoning или cache.
- Instruction-driven режим не является default и не прошёл live A/B.
- Полный список: [TROUBLESHOOTING.md](TROUBLESHOOTING.md), [ROADMAP.md](ROADMAP.md).
