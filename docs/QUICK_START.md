# Quick Start

Краткий путь от чистого окружения до первой задачи. Полная установка и диагностика:
[INSTALL.md](INSTALL.md).

## Требования

- Linux с поддержкой user namespaces для bubblewrap.
- Python 3.12+.
- Git.
- SQLite с FTS5.
- `bubblewrap`.
- Telegram bot token и числовой owner ID.
- Kimi API key для supervisor (или другой настроенный control provider).
- DeepSeek Harness runtime, поставляемый SDK `deepseek-harness-sdk==0.2.2rc2`.

## Установка

```bash
sudo pacman -S --needed python git bubblewrap sqlite

cd ~/Projects/ai-supervisor
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
```

## Конфигурация

```bash
cp config.example.toml config.toml
cp .env.example .env
chmod 600 .env
$EDITOR config.toml
$EDITOR .env
```

В `.env`:

```env
TELEGRAM_BOT_TOKEN=
TELEGRAM_OWNER_ID=
KIMI_API_KEY=
DEEPSEEK_API_KEY=
# optional:
# GITHUB_TOKEN=
# OPENAI_API_KEY=
# OPENAI_COMPATIBLE_API_KEY=
```

Никогда не вставляйте реальные credentials в `config.toml`, README, issue или отчёты.
`TELEGRAM_OWNER_ID` — числовой ID, не username.

В `config.toml` проверьте:

```toml
[security]
allowed_project_roots = ["/home/youruser/Projects"]

[sandbox]
backend = "bwrap"
```

Не устанавливайте `sandbox.backend = "none"`. Режим без изоляции допустим только для
изолированного тестового окружения с явным `security.allow_unsafe_no_sandbox = true`.

## Первый запуск

```bash
ai-supervisor doctor
ai-supervisor run
```

`doctor` проверяет Python, SQLite FTS5, Git, bubblewrap, DSH runtime, права `.env`,
Telegram и доступность выбранных control providers. Он не выводит секреты.

`run` использует Telegram long polling; публичный IP и webhook не нужны.

Первая команда в личном чате владельца:

```text
/start
```

## Первый проект

```text
/project add demo /home/you/Projects/demo
/project test "python -m pytest -q"
/project build "python -m compileall -q ."
```

Проект должен быть Git-репозиторием внутри `allowed_project_roots` и не содержать
отслеживаемых секретов.

Проверка без изменений:

```text
Проведи аудит README и перечисли проблемы без изменения файлов.
```

Задача с изменениями:

```text
/task Добавь в README короткий раздел установки и проверь тесты
```

После отчёта:

```text
/diff 1
/logs 1
/report 1
```

Принять результат можно через `/accept 1` или кнопку с коротким acceptance token.

## Orchestration mode

По умолчанию:

```toml
[orchestration]
mode = "strategy-driven"
```

Экспериментальный unified decision:

```toml
[orchestration]
mode = "instruction-driven"
```

Instruction-driven прошёл offline regression tests, но не live A/B. Перед переключением
прочитайте [ORCHESTRATION.md](ORCHESTRATION.md) и [PROVIDERS.md](PROVIDERS.md).

## systemd

```bash
mkdir -p ~/.config/systemd/user
cp systemd/ai-supervisor.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ai-supervisor.service
loginctl enable-linger "$USER"
```

Логи: `journalctl --user -u ai-supervisor.service -f` и
`var/logs/ai-supervisor.log`.
