# AI Supervisor

**English** | [Русский](README.ru.md)

A security-first, provider-agnostic multi-agent environment for autonomous software engineering,
controlled from a private Telegram chat.

AI Supervisor gives an AI supervisor the information and tools to understand a request, choose
an approach, delegate engineering work, and evaluate the result. The Python runtime owns the
deterministic boundaries: execution isolation, context construction, resource limits,
authorization, validation, evidence, review and publication safety.

> **Status:** Phase 2.9.3. `strategy-driven` orchestration remains the default.
> `instruction-driven` orchestration is **experimental**: offline regression tests pass, but live
> A/B quality and cost validation is pending. Legacy strategies remain available.

## Philosophy

> **Intelligence belongs to the agents. Deterministic execution, resource management, and
> security belong to the runtime.**

The supervisor is not a fixed strategy executor. It interprets intent autonomously and decides
whether to answer, ask for clarification, delegate work, request bounded context, or stop.
Prompts guide that judgment; they are not a security boundary. Python and the operating system
enforce the rules that protect the host, repository, credentials and owner.

## What it does

- Owner-only Telegram interface with long polling and request deduplication.
- Natural-language conversation and delegated engineering tasks.
- Isolated Git worktree and `bwrap` sandbox for each task.
- DeepSeek Harness executor with a task-local `DSH_HOME`.
- Provider-independent control roles: Kimi, OpenAI Responses API, OpenAI-compatible endpoints.
- Deterministic task state, rework limits, pause/resume/recovery and immutable request revisions.
- COMPOSITE stage graph: config import, commit, validation, GitHub, publication, analysis and
  delegated code changes.
- Independent reviewer, deterministic validation, evidence manifest, approval gates and
  acceptance tokens.
- Context Engine with role-aware budgets; compact reviewer evidence separated from stored proof.
- Usage attribution by provider, model, role, stage and orchestration mode, including explicit
  unavailable/unknown states.
- Offline benchmarks and evaluation that require no paid API call.

## Architecture

```mermaid
flowchart LR
    U[Owner in Telegram]:::external --> H[Telegram handlers]:::runtime
    H --> O[Orchestrator and Python runtime]:::runtime
    O --> S[Supervisor LLM]:::agent
    S -->|decision / chat / TaskSpec| O
    O --> C[Context Engine]:::runtime
    O --> DB[(SQLite WAL)]:::state
    O --> W[DeepSeek Harness executor]:::external
    W --> B[bubblewrap + isolated worktree]:::security
    B --> V[Validation and evidence]:::deterministic
    V --> R[Independent reviewer]:::agent
    V --> A[Acceptance and approvals]:::security
    A --> G[Git integration and publication]:::deterministic

    classDef agent fill:#e8f0fe,stroke:#3367d6,color:#173a75;
    classDef runtime fill:#eef7ee,stroke:#188038,color:#0b4d1e;
    classDef deterministic fill:#fff4e5,stroke:#b06000,color:#5c3300;
    classDef security fill:#fce8e6,stroke:#c5221f,color:#6b1412;
    classDef state fill:#f3e8fd,stroke:#8430ce,color:#42146b;
    classDef external fill:#f1f3f4,stroke:#5f6368,color:#202124;
```

| Component | Responsibility | Not responsible for |
|---|---|---|
| Supervisor LLM | intent, approach, decomposition, delegation, evidence review | shell access, approvals, sandbox policy |
| DeepSeek Harness | repository inspection, implementation, debugging, tools | merge/push, owner approval, security policy |
| Python runtime | state, context, permissions, validation, usage, Git safety | choosing the intellectual approach |
| Context Engine | role profiles, aggregate budgets, deduplication, fingerprints | reasoning or proof |
| Security layer | isolation, authorization, redaction, manifests, publication guards | trusting prompt instructions |

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Orchestration modes

```toml
[orchestration]
mode = "strategy-driven" # default
# mode = "instruction-driven" # experimental
```

| Mode | Behavior | Status |
|---|---|---|
| `strategy-driven` | separate classification and planning, existing strategies | default, compatibility baseline |
| `instruction-driven` | one validated `submit_decision` for intent, approach and TaskSpec | experimental, offline regression passed |

Instruction-driven mode does not replace independent review, validation or acceptance. It does
not make legacy strategies obsolete by assertion. See [docs/ORCHESTRATION.md](docs/ORCHESTRATION.md).

### Request lifecycle

```mermaid
sequenceDiagram
    participant U as Owner
    participant O as Python runtime
    participant S as Supervisor LLM
    participant W as Executor
    participant V as Validation/review
    U->>O: request
    O->>O: capture, deduplicate, persist
    O->>S: bounded context + decision request
    alt answer or clarification
        S-->>O: response
        O-->>U: reply
    else delegated task
        S-->>O: validated TaskSpec
        O->>W: execute in isolated worktree
        W-->>O: result and evidence
        O->>V: deterministic checks + independent review
        V-->>O: review and acceptance state
        O-->>U: report, then merge/publish require approval
    end
```

## Security

Security is enforced by runtime and OS controls, not by asking the model to behave.

| Category | Enforced by | Representative controls |
|---|---|---|
| Execution isolation | OS + Python | `bwrap`, namespaces, read-only system mounts, rlimits, timeouts |
| Access control | Python | owner/private chat checks, strict allowed project roots |
| Authorization | Python | `ApprovalService`, TTL, single-use, action/revision binding |
| Credential protection | Python + OS | `.env` permissions, redaction, isolated worker environment |
| Network restrictions | OS + Python | unshared worker network, allowlisted egress proxy |
| Repository integrity | Python | isolated worktrees, immutable revisions, evidence manifests |
| Validation and acceptance | Python | deterministic checks, independent review, acceptance tokens |
| Safe publication | Python + Git | no force, reviewed SHA, ff-only merge, remote SHA verification |
| Resource protection | OS + Python | memory/CPU/file/process limits, provider quotas |

The threat model and the limits of these controls are documented in [docs/SECURITY.md](docs/SECURITY.md).
AI Supervisor does not claim absolute security or independent security certification.

## Context and token efficiency

C.1–C.4 add usage observability, a role-aware Context Engine, compact reviewer payloads and an
experimental unified decision path.

| Scenario | Baseline | Optimized |
|---|---:|---:|
| Simple chat supervisor requests | 2 | 1 |
| Standard task supervisor requests | 3 | 2 |
| Standard task serialized payload | 50,056 | 29,039 |
| Long-memory serialized payload | 150,056 | 33,039 |
| Large-diff serialized payload | 122,056 | 44,039 |

These are **offline synthetic measurements**. Payload size is in characters and is not measured
token consumption. Character reduction is not equivalent to token or financial savings. Live
provider savings and equivalent model intelligence have not been established.

Method and limitations: [docs/TOKEN_EFFICIENCY.md](docs/TOKEN_EFFICIENCY.md).

## Quick start

Requirements: Linux, Python 3.12+, Git, bubblewrap, SQLite with FTS5, and a Telegram owner ID.

```bash
sudo pacman -S --needed python git bubblewrap sqlite

cd ~/Projects/ai-supervisor
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'

cp config.example.toml config.toml
cp .env.example .env
chmod 600 .env
# edit config.toml and .env with synthetic placeholders first

ai-supervisor doctor
ai-supervisor run
```

Never commit credentials. Start with `doctor`, then write `/start` to the bot from the owner's
private chat.

Detailed installation: [docs/QUICK_START.md](docs/QUICK_START.md) and [docs/INSTALL.md](docs/INSTALL.md).

## Configuration overview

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

- `config.toml` contains non-secret settings.
- `.env` contains credentials and personal IDs, with mode `600`.
- `AI_SUPERVISOR_CONFIG` can select another config path.
- Do not place credentials in configuration examples, reports, issues or logs.

Full reference: [docs/CONFIGURATION.md](docs/CONFIGURATION.md).

## Example workflows

Ask a question:

```text
Explain the trade-offs between these two approaches.
```

Start a conversation without classification:

```text
/chat Explain the current project architecture.
```

Delegate a task through the planner:

```text
/task Add an installation section to the README and run the tests.
```

Use automatic routing:

```text
/auto Find out why the test fails and fix the cause.
```

Inspect and accept a result:

```text
/diff 1
/logs 1
/report 1
/accept 1
```

See [docs/USER_GUIDE.md](docs/USER_GUIDE.md) for the complete, verified command reference.

## Providers

- **Kimi** — current default supervisor; Chat Completions, tools, reasoning and prompt cache.
- **OpenAI** — Responses API adapter with strict structured output and reasoning support.
- **OpenAI-compatible** — Chat Completions endpoint; capabilities depend on the server.
- **DeepSeek Harness** — execution backend, not a control provider.

There is no automatic fallback between paid providers. Provider capabilities and live-validation
gaps: [docs/PROVIDERS.md](docs/PROVIDERS.md).

## Screenshots

No authentic Telegram screenshots are currently included. The repository contains a capture and
redaction guide at [docs/assets/screenshots/README.md](docs/assets/screenshots/README.md).
Screenshots must be captured from a real configured bot and must never expose tokens, owner IDs,
usernames, private paths, prompts or repository data.

## Documentation

- [docs/README.md](docs/README.md) — documentation map.
- [docs/QUICK_START.md](docs/QUICK_START.md) — installation and first launch.
- [docs/USER_GUIDE.md](docs/USER_GUIDE.md) — projects, tasks, commands, Git and usage.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — components, modes and diagrams.
- [docs/ORCHESTRATION.md](docs/ORCHESTRATION.md) — decision protocol and mode differences.
- [docs/PROVIDERS.md](docs/PROVIDERS.md) — provider abstraction and limitations.
- [docs/CONFIGURATION.md](docs/CONFIGURATION.md) — settings reference.
- [docs/SECURITY.md](docs/SECURITY.md) — threat model and controls.
- [docs/TOKEN_EFFICIENCY.md](docs/TOKEN_EFFICIENCY.md) — C.1–C.4 measurements.
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) — diagnostic playbook.
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — development and testing.
- [docs/ROADMAP.md](docs/ROADMAP.md) — status and next steps.
- [docs/HISTORICAL.md](docs/HISTORICAL.md) — historical reports and audits.

The detailed technical documentation is currently maintained in Russian; both README versions
describe the same implementation and status.

## Development status

**Implemented and tested offline**

- deterministic task lifecycle, worktrees, validation, evidence, approvals and acceptance;
- durable requests, revisions/amendments, deduplication and recovery;
- C.1 usage observability, C.2 Context Engine and C.3 reviewer optimization;
- C.4 unified decision path as an experimental mode;
- provider-scoped quota and owner-approved recovery.

**Experimental**

- `instruction-driven` orchestration. It passes offline regression tests but is not the default
  and has not completed live provider compatibility or A/B quality validation.

**Pending**

- live Kimi/OpenAI compatibility and cost validation;
- live A/B benchmark with an explicit budget;
- full Budget Engine reservation/reconciliation;
- independent security audit;
- possible legacy strategy removal, which is not assumed.

## Roadmap

1. Complete live instruction-driven validation and the provider compatibility matrix.
2. Tune prompts/cache/context using measured provider data.
3. Design Budget Engine reservations and unknown-usage reconciliation.
4. Publish a measured A/B quality and cost report.
5. Simplify the orchestrator only after evidence supports it.

See [docs/ROADMAP.md](docs/ROADMAP.md). Historical reports are preserved; they may describe older
behavior and are explicitly labeled historical.

## Contributing

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). Security-sensitive changes must preserve the
runtime boundaries described in [docs/SECURITY.md](docs/SECURITY.md).
