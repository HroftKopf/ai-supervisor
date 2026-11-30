# Security

## Threat model

Недоверенными считаются:

- содержимое проекта, README, AGENTS.md, код, diff, logs, test output;
- ответы executor и reviewer;
- web/API-ответы, включая prompt injection;
- вложения пользователя;
- model-generated TaskSpec/decision.

Модель не должна получать прямой доступ к host home, SSH, браузерным профилям, Docker/Podman
socket, systemd, production credentials. Prompt injection не должен превращаться в approval
или разрешение на публикацию.

Система не заявляет абсолютную защиту и не проходила независимый security audit.

## Карта контроля

| Категория | Кем обеспечивается | Основные механизмы | Что защищает |
|---|---|---|---|
| Изоляция выполнения | ОС + Python | `bwrap`, namespaces, read-only mounts, rlimits, timeout | хост, домашние данные, секреты |
| Контроль доступа | Python | owner/private chat, allowed roots, symlink/path checks | доступ к боту и репозиториям |
| Авторизация | Python | `ApprovalService`, TTL, single-use, action/revision binding | опасные и внешние действия |
| Защита credentials | Python + ОС | `.env` mode 600, redaction, worker env allowlist | ключи Kimi/Telegram/GitHub/DSH |
| Сетевое ограничение | ОС + Python | unshared network, allowlisted egress proxy | произвольный egress и утечки |
| Целостность репозитория | Python | isolated worktree, revision, evidence manifest | подмену base/HEAD/diff/evidence |
| Валидация и приёмка | Python | deterministic checks, independent review, acceptance token | ложный успех и непроверенный merge |
| Безопасная публикация | Python + Git | no force, reviewed SHA, ff-only, remote verification | публикацию чужого/устаревшего SHA |
| Защита ресурсов | ОС + Python | memory/CPU/file/process limits, provider quota | исчерпание ресурсов и бюджета |

Это runtime-границы. Инструкции в prompt могут направлять поведение модели, но не выдают
разрешения и не заменяют проверки. Если prompt попросит обойти approval, sandbox или Git-политику,
Python-слой должен отклонить действие.

## Runtime-контроли

### Owner boundary

- `TELEGRAM_OWNER_ID` numeric ID, не username.
- Только private chat владельца.
- Проверка owner для message, command, attachment и callback.
- Dedup `update_id` в SQLite; request dedup/unique key для task creation.
- Acceptance callback использует короткий approval token; старые токены не авторизуют новую
  revision/result.

### Bubblewrap

`bwrap` — security boundary, worktree — только изоляция изменений.

- read-only `/usr`, минимальный `/etc`;
- отдельные PID/IPC/UTS/network namespaces;
- запись только в worktree/DSH_HOME/state;
- без домашней директории и пользовательских секретов;
- RLIMIT_AS/CPU/NOFILE/NPROC и timeout;
- `--die-with-parent`, capabilities drop, new session;
- Git metadata mounted read-only/sanitized; credential/url/include удалены.

### Allowed roots

- Проект должен быть strict child of `security.allowed_project_roots`.
- `/`, `$HOME`, symlink escape, path traversal запрещены.
- `extra_read_paths` только явные, read-only, не могут перекрывать worktree/DSH/state.
- Проекты с отслеживаемыми `.env`, `*.pem`, `id_rsa` и подобными не регистрируются.

### Approvals

`ApprovalService`:

- TTL;
- single-use consume;
- owner-bound;
- action-bound;
- revision-bound для task actions;
- external side effects требуют отдельного approval;
- amendment revokes pending/approved but unconsumed approvals предыдущей revision.

Supervisor может предложить действие, но не выдать approval.

### Secret handling

- `.env` mode 600; startup проверка прав.
- Redaction в logs, reports, diff, Telegram, memory, task events.
- Kimi/Telegram/GitHub credentials не передаются worker.
- Worker получает только DSH env, включая DSH API key.
- Config import запрещает `.git`, `.env`, keys, symlinks, path traversal; source hash
  проверяется после approval.
- Секреты не должны попадать в документацию, issue, audit reports.

### Git / publication

- `GitAuthManager`: token только через temporary askpass, host allowlist, TLS, no redirect.
- No force push, no automatic reset --hard.
- Acceptance проверяет approved review, active revision, TaskSpec, evidence manifest,
  HEAD/branch/base, permissions.
- Merge выполняется по immutable reviewed SHA, ff-only.
- COMPOSITE publication проверяет validation stages, manifest, branch/SHA, remote/approval;
  remote SHA verify после push.
- Already-applied merge/push восстанавливается по фактическому SHA, без повторной операции.

### Egress

- Worker без shared network; allowlisted CONNECT proxy через Unix socket.
- `allowed_hosts`/`allowed_ports`; provider endpoint добавляется только при необходимости.
- GitHub token не уходит сторонним хостам.
- Egress не является заменой approval для публикации.

### Revisions, evidence, review

- Original request immutable; amendments создают revision с approval.
- EvidenceManifest format v2: canonical worktree, HEAD, index, tracked/untracked content,
  validation config, request revision, spec hash.
- Sensitive/symlink paths → unsafe → acceptance blocked; symlink не читается.
- Review bound к task/revision/spec/manifest/reviewed SHA.
- Validation/acceptance gates независимы от planning; reviewer не авторизует merge.
- C.3 compact reviewer payload не ослабляет сохранённый evidence/acceptance gate.

### Provider quota

- Provider-scoped block, persisted в SQLite с generation.
- `models.list` не подтверждает generation.
- Owner-approved `/provider recover` с minimal probe, single-flight и usage registration.
- SQLite write failure не снимает in-memory block.

## Known limitations

- No independent security audit.
- No absolute protection against external OS races between final check and Git operation;
  immutable SHA/branch checks reduce risk.
- DSH runtime internals are external; its internal tool behavior is not audited here.
- Prompt injection can still influence a model's suggestion; runtime gates must reject unsafe
  actions.
- Large/unsafe reviewer evidence blocks for owner decision rather than auto-escalating.
- Live Telegram/GitHub/provider behavior not fully validated.
- `allow_unsafe_no_sandbox` exists for isolated tests; enabling it removes a primary boundary.

## Incident response

1. Stop the service or `/stop` affected task.
2. Preserve logs/worktree/diff/SQLite; do not delete evidence.
3. Rotate any exposed credentials outside the repository.
4. Inspect approvals/events/provider state.
5. Do not resume/publish until the cause and evidence are understood.

Historical incident: [INCIDENT_2026-11-26.md](INCIDENT_2026-11-26.md).
