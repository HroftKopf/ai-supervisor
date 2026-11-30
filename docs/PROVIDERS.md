# Providers

## Роли

Supervisor, planner, reviewer, summarizer, classifier, analysis, chat, experience и
executor имеют явные роли. Control roles маршрутизируются через `ProviderRegistry`;
executor — DeepSeek Harness. Автоматического fallback между платными API нет.

```toml
[agent_roles]
default_provider = "kimi"
supervisor = "kimi"
chat = "kimi"
classifier = "kimi"
planner = "kimi"
reviewer = "kimi"
summarizer = "kimi"
experience = "kimi"
analysis = "kimi"
```

## Kimi

- Chat Completions streaming.
- Tools, structured output, reasoning effort.
- `prompt_cache_key` через `extra_body`.
- `reasoning_content` сохраняется и возвращается в assistant messages при tool calling.
- Kimi Code и Moonshot endpoints/keys/model IDs не взаимозаменяемы.

Текущий default supervisor: Kimi. Live-проверка K3.1 thinking + required tool не входит в
offline phase.

## OpenAI Responses

- System сообщения → `instructions`, function tools, strict schema.
- Reasoning effort передаётся только при capability.
- Cached/reasoning tokens нормализуются как subsets input/output.
- `task_spec` decision schema использует nested `anyOf`; strict OpenAI compatibility требует
  live verification.

## OpenAI-compatible

Chat Completions endpoint. Поддержка tools/reasoning/cache/usage зависит от сервера.
Capability flags следует включать только после проверки endpoint. Нет гарантии required
tool choice или prompt cache.

## DeepSeek Harness

Executor, не control provider. SDK `deepseek-harness-sdk==0.2.2rc2`; bwrap; отдельный
DSH_HOME. Harness управляет внутренними запросами/context/caching. ai-supervisor не
фабрикует неизвестные Harness attempts/cache metrics.

## Structured output and retries

- `submit_task_spec`, `submit_review`, `submit_decision` — tool calls.
- Kimi: `tool_choice="required"` с одним tool.
- Structured validation failure → до двух attempts; assistant message/reasoning/tool errors
  сохраняются для корректного protocol; usage attempts суммируются.
- Provider transport retries учитываются в provider attempts; failed remote responses могут
  не иметь usage, поэтому нулевые значения не выдумываются.

## Compatibility matrix

| Capability | Kimi | OpenAI Responses | OpenAI-compatible | DSH |
|---|---|---|---|---|
| Tools | yes | yes | endpoint-dependent | internal |
| Structured output | yes | strict risk | endpoint-dependent | internal |
| Reasoning effort | low/high/max | mapped | endpoint-dependent | config |
| Prompt cache | key | capability flag | endpoint-dependent | internal |
| Usage details | yes | yes | endpoint-dependent | event aggregate |

Live validation assumptions and risks: [audits/PROVIDER_COMPATIBILITY.md](audits/PROVIDER_COMPATIBILITY.md).

## Quota and recovery

`/provider test` проверяет connectivity/model list, но не generation readiness.
`/provider recover <provider-or-role>` требует owner approval, минимальный probe и
single-flight; persisted state в SQLite. `/provider select` меняет роль только для новых
запросов.

## Credentials

Только `.env`, mode 600. Не вставляйте значения в config, docs, issue, логи. Worker не
получает Kimi/Telegram credentials. GitHub token используется GitAuthManager.
