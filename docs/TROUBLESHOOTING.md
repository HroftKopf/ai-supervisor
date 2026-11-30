# Troubleshooting

## Сначала собрать факты

```bash
ai-supervisor doctor
ai-supervisor config-audit
journalctl --user -u ai-supervisor.service -n 200 --no-pager
tail -n 200 var/logs/ai-supervisor.log
```

`config-audit` не печатает секреты. Не вставляйте `.env`, токены и полные prompts в issue.

## Configuration

**`configuration error` / unknown setting**
Сверьте ключи с [CONFIGURATION.md](CONFIGURATION.md) и `config.example.toml`. Старые/удалённые
ключи не угадывайте: удалите их или используйте поддерживаемое имя.

**`.env` permissions**
`require_env_mode_600=true` требует `chmod 600 .env`. Не используйте `chmod 777`.

**Нет проекта**
`/project add <name> <absolute-path>`; путь должен быть Git-репозиторием внутри
`security.allowed_project_roots`.

## Credentials and providers

**401/403 Kimi**
Проверьте, что ключ и base URL относятся к одной платформе (Kimi Code vs Moonshot).
Модель не подменяется автоматически.

**Kimi quota exhausted**
Провайдер помечен `QUOTA_EXHAUSTED`. `/provider test` не снимает блок. Используйте
`/provider recover <provider-or-role>` после проверки причины; recovery требует approval и
может выполнить минимальный платный probe.

**Structured-output failure**
Проверьте provider/model capability и `/models`. Kimi требует required tool choice с одним
tool; OpenAI strict schema может не принимать nested `anyOf`. Смотрите
[PROVIDERS.md](PROVIDERS.md) и [audits/PROVIDER_COMPATIBILITY.md](audits/PROVIDER_COMPATIBILITY.md).

**OpenAI-compatible endpoint**
Не все endpoint поддерживают required tools, reasoning, cache, usage. Уменьшите capabilities
или используйте проверенный endpoint.

## Sandbox / DSH

**Bubblewrap не найден**
Установите `bubblewrap`; `sandbox.backend="none"` не является production fallback.

**Worker не стартует**
Проверьте:

```bash
bwrap --version
.venv/bin/python -c 'import sys; print(sys.prefix, sys.base_prefix)'
test -f config/dsh/disable-session-log-upload.yml && echo ok
```

Смотрите `var/logs/task-NNNN/attempt-N/worker.stderr.log`.

**DSH endpoint**
`providers.deepseek.base_url` пустой → официальный endpoint SDK. Заданный URL должен быть
Messages-совместимым. Worker egress allowlist должен включать host/port.

## Telegram

**Бот не отвечает**
Проверьте `TELEGRAM_BOT_TOKEN`, `TELEGRAM_OWNER_ID` (numeric), long polling и логи.
Webhook не требуется.

**Отказ авторизации**
Другой user/group chat отклоняется. Owner ID должен быть вашим numeric ID; username не
подходит.

**Повторная доставка**
Update dedup в SQLite и request dedup/unique key; повторный запрос не должен создавать
вторую задачу. Диагностика: `/status`, `/tasks`.

## Tasks / approvals

**Approval expired / already processed**
Approvals single-use и имеют TTL. Запросите действие заново; старый callback не повторяйте.

**Task waiting approval**
Проверьте `/report <id>`, `/diff <id>`, `/logs <id>`. Принять можно `/accept <id>` или
коротким acceptance token из актуального отчёта.

**Task blocked / rework limit**
Смотрите `/task_info <id>` и `/logs <id>`. `/rollback <id>` сохраняет patch и требует
approval; не удаляйте worktree вручную до разбора.

**Stale evidence / manifest**
Если worktree/HEAD/base изменились, acceptance блокируется. Не переписывайте SQLite и не
обходите manifest; восстановите состояние или создайте новую задачу.

**Large review evidence**
C.3 блокирует review, если diff/manifest evidence превышает безопасный payload. Полный
evidence сохранён; владелец должен принять решение, а не снижать лимит вслепую.

## Git / GitHub

**Git authentication failed**
Проверьте `GITHUB_TOKEN`, remote host в `github.push_hosts`, HTTPS/SSH настройки.
Токен не должен быть в remote URL.

**Merge rejected**
Проверьте чистоту основной копии, base branch, branch SHA, approval и reviewed commit.
No force, no automatic reset --hard.

**Publication blocked**
COMPOSITE publish требует completed validation stages, valid manifest/evidence, approval,
точный branch/SHA и remote. Уже выполненный remote SHA восстанавливается без повторного push.

## SQLite / migrations

При старте создаётся backup `var/backups/pre-migration-v14-*.db`. Не удаляйте backup и не
редактируйте SQLite вручную. `database schema version newer than supported` означает
несовместимый downgrade: используйте backup/совместимый код.

## Usage / costs

`cost_status=unavailable` или `cost=null` означает отсутствие цены, не бесплатный вызов.
Reasoning/cache tokens — subsets provider totals; не складывайте их повторно. Неизвестные DSH
метрики не равны нулю.

## Orchestration

Если instruction-driven решение не подходит, вернитесь на проверенный default:

```toml
[orchestration]
mode = "strategy-driven"
```

Instruction-driven experimental; live A/B и provider compatibility ещё не завершены.
