# Architecture

Документ описывает текущую реализацию. Исторические phase reports и design proposals
сохранены отдельно в [HISTORICAL.md](HISTORICAL.md) и [PHASE3_ARCHITECTURE.md](PHASE3_ARCHITECTURE.md);
они не являются описанием реализованного поведения.

## Принцип

**Интеллект принадлежит агентам. Детерминированное исполнение, управление ресурсами и
безопасность принадлежат runtime.**

```mermaid
flowchart TB
    subgraph Control["Control plane"]
        TG[Telegram owner]
        H[Handlers]
        O[Orchestrator]
        S[Supervisor LLM]
        C[Context Engine]
        AR[Approval / Review / Acceptance]
    end
    subgraph Data["Data plane"]
        T[Task state + SQLite WAL]
        WM[WorkerManager]
        DSH[DeepSeek Harness]
        WT[Isolated git worktree]
        V[Validation + evidence manifest]
    end
    TG --> H --> O
    O --> C
    O --> S
    O --> T
    O --> WM --> DSH --> WT --> V
    V --> AR --> O
    S --> O
    O --- DB[(SQLite)]
```

## Компоненты

### Telegram и runtime

`Telegram handlers` проверяют owner/private chat и передают запросы в `Orchestrator`.
`RequestEnvelope` фиксирует request identity, deduplication key, provenance и original
request. Runtime хранит состояние в SQLite, создаёт context, вызывает providers, запускает
worker, собирает evidence, проводит validation, review, approval и acceptance.

### Supervisor LLM

Текущий default — Kimi. Supervisor:

- понимает intent;
- выбирает chat/task/clarification/blocked/deterministic;
- строит TaskSpec/план или прямо отвечает;
- анализирует evidence и выносит review.

В strategy-driven режиме используются отдельные classifier и planner. В experimental
instruction-driven режиме — один `submit_decision` и, при необходимости, один bounded
context request. Supervisor не имеет прямого доступа к shell, Git, файлам или approval API.

### Executor — DeepSeek Harness

`WorkerManager` запускает `DeepSeekHarness` в bwrap. Executor исследует репозиторий,
изменяет worktree, запускает tools/проверки и возвращает результат. Executor не выполняет
merge/push и не получает Kimi/Telegram credentials. Harness внутренне управляет своими
запросами/context; ai-supervisor видит только worker result и usage events.

### Python runtime

Runtime отвечает за:

- execution orchestration и state machine;
- provider abstraction/selection;
- Context Engine;
- usage accounting;
- permissions/approvals;
- validation, evidence, review gates;
- immutable Git SHA acceptance/publish;
- quota recovery.

## Instruction-driven request lifecycle

```mermaid
sequenceDiagram
    participant U as Owner
    participant O as Orchestrator
    participant C as ContextEngine
    participant S as Supervisor
    participant W as DSH Worker
    participant V as Validation/Review
    participant A as Acceptance
    U->>O: message
    O->>O: request dedup + provenance
    O->>C: role-aware bounded context
    O->>S: submit_decision
    alt chat
        S-->>O: response
        O-->>U: answer
    else task
        S-->>O: validated TaskSpec
        O->>W: execute in worktree
        W-->>O: result + logs
        O->>V: deterministic checks + evidence
        V-->>O: review/acceptance decision
        O-->>U: report + approval/acceptance
    else clarification/blocked
        S-->>O: question/blocker
        O-->>U: message
    end
```

## Strategy-driven lifecycle

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant S as Supervisor
    participant W as Worker
    O->>S: classify
    S-->>O: chat/task
    alt chat
        O->>S: chat response
    else task
        O->>S: plan / submit_task_spec
        S-->>O: TaskSpec
        O->>W: execute
        O->>S: review
    end
```

Strategy-driven остаётся default и compatibility baseline. Legacy strategies сохранены.

## Context Engine

```mermaid
flowchart LR
    P[Project metadata/files] --> CE[ContextEngine]
    H[Conversation history] --> CE
    M[Relevant memory] --> CE
    CE --> B[Role profile + aggregate budget]
    B --> D[Dedup + bounded blocks]
    D --> O[Supervisor/Planner request]
    D --> F[Snapshot fingerprint + metrics]
```

Профили: `supervisor`, `planner`, `reviewer`, `chat`. Бюджеты ограничивают project,
conversation, memory и общий размер. C.2 не выполняет дополнительный LLM-вызов для выбора
контекста. C.3 отдельно формирует compact reviewer payload; полный evidence остаётся в
SQLite/worktree.

## Delegation and review

```mermaid
flowchart LR
    D[Validated decision/TaskSpec] --> W[DSH executor]
    W --> E[Evidence]
    E --> G[Deterministic ReviewGate]
    G -->|validation fails| B[No LLM review / block or rework]
    G -->|passes| R[Independent reviewer]
    R --> M[Manifest/revision/review binding]
    M --> AC[Acceptance gate]
```

Review не авторизует merge/push. Acceptance требует approved review, валидный manifest,
совпадающий HEAD/branch/base и разрешённый approval. COMPOSITE publication дополнительно
проверяет validation stages, branch/SHA и remote.

## Git and publication

```mermaid
flowchart LR
    B[Base branch] --> W[Task worktree/branch]
    W --> E[Evidence + validated SHA]
    E --> A[Acceptance token / approval]
    A --> F[ff-only merge exact reviewed SHA]
    F --> P[Push through GitAuthManager]
    P --> V[Verify remote SHA]
```

Правила: без force, без автоматического reset --hard, branch должен всё ещё указывать на
reviewed SHA, base branch должна быть неизменна, уже выполненный push восстанавливается по
remote SHA.

## Provider abstraction

```mermaid
flowchart LR
    R[Role: supervisor/planner/reviewer/...] --> PR[ProviderRegistry]
    PR --> K[Kimi Chat Completions]
    PR --> OA[OpenAI Responses]
    PR --> OC[OpenAI-compatible]
    K --> N[Normalized ProviderResponse]
    OA --> N
    OC --> N
```

Provider выбирается заранее по роли; автоматического fallback на другой платный API нет.
Capabilities, structured output, tool choice, reasoning и cache различаются. Live
compatibility assumptions: [audits/PROVIDER_COMPATIBILITY.md](audits/PROVIDER_COMPATIBILITY.md).

## Security layer

Bwrap, allowed roots, owner checks, ApprovalService, redaction, GitAuthManager, egress,
revision immutability, manifests, acceptance tokens и publication guards являются
runtime-границами. Prompt-инструкции не заменяют их. Детали и ограничения:
[SECURITY.md](SECURITY.md).

## Что не реализовано

- Полная Budget Engine reservation model.
- Live A/B instruction-driven и provider matrix.
- Параллельный COMPOSITE DAG (Phase 3 proposal).
- Автоматическое удаление legacy strategies.
- Независимый security audit.
