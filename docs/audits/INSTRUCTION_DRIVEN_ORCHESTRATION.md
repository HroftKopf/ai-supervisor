# Instruction-Driven Orchestration

- Baseline: `699b3a0`
- Status: implemented as an experimental, configurable mode
- Default remains `strategy-driven`
- Legacy strategies, classifier, planner and all security gates remain intact
- Paid API benchmark: not run

## 1. Implemented change

A new orchestration mode is selected in `config.toml`:

```toml
[orchestration]
mode = "strategy-driven" # or "instruction-driven"
```

`strategy-driven` is the default and preserves the existing lifecycle.
`instruction-driven` uses one validated `submit_decision` request from the
supervisor instead of a separate classifier and planner.

The instruction-driven flow uses:

- `prompts/supervisor_instructions.md` (versioned through `prompts/manifest.json`);
- `SupervisorDecision` / `SupervisorAction` validated models;
- `SupervisorAgent.decide()` using the existing structured tool-call mechanism;
- existing provider registry role `supervisor`;
- existing TaskSpec and orchestration/review/acceptance machinery.

No security mechanism was moved into a prompt. Approval, sandbox, allowed roots,
Git authorization, revision protection, evidence manifests, acceptance tokens and
COMPOSITE publication guards remain Python-enforced.

## 2. Before and after

### strategy-driven

```
user request
  -> classifier LLM (intent)
  -> chat LLM                    (if chat)
  OR planner LLM -> TaskSpec     (if task)
  -> DSH worker
  -> deterministic validation
  -> reviewer LLM (when precheck passes)
  -> acceptance gate -> merge
```

A conversational request normally consumes **2 supervisor LLM calls**.
A task normally consumes **classifier + planner (+ reviewer)**.

### instruction-driven

```
explicit deterministic command
  -> existing Python handler, no supervisor LLM

ordinary request
  -> bounded supervisor context
  -> one supervisor decision LLM
       chat            -> direct response
       clarification   -> one question
       deterministic   -> registered Python operation
       task            -> validated TaskSpec
       context_request -> one bounded context fetch + one follow-up decision
       blocked         -> safe stop
  -> task: DSH worker -> validation -> reviewer (when required) -> acceptance
```

A conversational request normally consumes **1 supervisor LLM call**.
A task normally consumes **1 supervisor decision + independent reviewer**, not
classifier + planner + reviewer.

## 3. Decision protocol

`SupervisorDecision` is an `extra="forbid"` Pydantic model with actions:

- `chat` — direct response, with non-empty `response`;
- `task` — delegation with a validated `TaskSpec`;
- `clarification` — one bounded question;
- `blocked` — explicit blocker, no execution;
- `deterministic` — only registered operations `status`, `tasks`, `usage`;
- `context_request` — a bounded additional-history/memory request.

Decision payloads are untrusted model input. The orchestrator validates the
action, requires TaskSpec fields through Pydantic, applies the existing
preflight contract (unknown tools, CRITICAL permissions, unsupported types,
approval requirements), and never executes an operation outside the registered
allowlist.

The decision cannot authorize acceptance, merge, push, or publication. Those
remain separate reviewers/approvals/gates.

## 4. Context behavior

Instruction mode deliberately does **not** build a second project block and
does not include full project file contents for the decision:

- project metadata and file names only (`ProjectContextBuilder(include_files=False)`);
- bounded conversation block;
- relevant memory;
- capabilities/constraints;
- user request.

The executor reads files itself. This avoids the strategy-mode duplication of
project block + full ProjectContextBuilder snapshot before execution.
The reviewer continues to receive evidence and a worktree context independently.

A supervisor may request additional context once. The orchestrator searches
bounded conversation fragments and relevant memory, caps the added text at
8,000 characters, records the second supervisor usage event, and rejects a
second context request. It does not silently fall back to the legacy workflow.

## 5. Deterministic fast paths

Existing explicit commands (`/tasks`, `/usage`, `/projects`, `/status`,
`/help`, `/models`, `/provider`, `/settings`, etc.) are still handled by the
deterministic Python handlers without an LLM call.

In instruction mode the supervisor may also select the registered operations
`status`, `tasks`, or `usage`. These are read-only and are executed by existing
orchestrator methods, not arbitrary model code.

## 6. Observability

`usage_events.orchestration_mode` records the active mode (schema v14).
Supervisor decision calls use role `supervisor`; worker calls use role
`executor`; Kimi analysis uses `analysis`; review uses `review`; planning/chat/
classification/summarization retain their existing roles.

The decision flow records context character counts and uses the existing usage
recording for provider/model/token fields. It does not log raw prompts or
credentials.

## 7. Security invariants

Unchanged and still authoritative:

- bwrap isolation and allowed roots;
- owner ID/private chat middleware;
- ApprovalService, including revision binding and single-use consume;
- secret redaction;
- GitAuthManager and egress;
- revision immutability and amendment isolation;
- evidence manifests and fingerprints;
- deterministic validation;
- independent review;
- acceptance tokens and immutable SHA merge;
- COMPOSITE publication guards;
- provider quota controls.

The supervisor decision is a proposal, not an authorization.

## 8. Tests

`tests/test_instruction_flow.py` covers:

| Scenario | Test |
|---|---|
| simple conversation, one decision | `test_instruction_chat_uses_one_supervisor_decision` |
| task delegation without classifier/planner | `test_instruction_task_skips_separate_classifier_and_planner` |
| deterministic operation | `test_instruction_deterministic_operation_has_no_extra_llm` |
| provider failure does not fall back | `test_instruction_provider_failure_does_not_fallback_to_legacy` |
| single project context / no project block | `test_instruction_mode_uses_single_project_context_not_project_block` |
| default/legacy mode | `test_strategy_mode_remains_default_and_uses_classifier` |
| invalid decision rejected | `test_invalid_supervisor_decision_is_rejected` |
| clarification without task | `test_instruction_clarification_creates_no_task` |
| critical contract blocked before worker | `test_instruction_critical_contract_is_blocked_before_worker` |
| rollback between modes | `test_instruction_mode_can_roll_back_to_strategy` |
| versioned instructions | `test_instruction_prompt_is_versioned_and_loaded` |
| config default/validation | `test_orchestration_mode_default_and_validation` |
| bounded context request | `test_instruction_context_request_is_bounded` |
| repeated context request rejected | `test_instruction_repeated_context_request_is_rejected` |

The complete existing suite continues to run, including strategy-driven,
request deduplication, revision isolation, evidence/acceptance, COMPOSITE,
provider recovery, approvals and security tests. Current result:
**250 passed, 4 skipped**; coverage is approximately **69% statements / 53% branches**.
No paid calls were made.

## 9. Offline benchmark

Run:

```bash
python benchmarks/instruction_driven_offline.py
python benchmarks/instruction_driven_offline.py --json
```

The benchmark uses fixed representative contexts and actual prompt/tool file
sizes. It sends no provider request. Token estimates are `characters / 4`, not
provider-reported usage.

Representative output (characters and estimated tokens):

| Scenario | A strategy baseline | B instruction C.4 | C instruction after C.1–C.3 |
|---|---:|---:|---:|
| simple chat requests | 2 | 1 | 1 |
| simple chat serialized chars | 16 875 | 15 021 | 15 021 |
| simple task requests | 3 | 2 | 2 |
| simple task serialized chars | 50 056 | 35 563 | 29 039 |
| Niri publication requests | 3 | 2 | 2 |
| Niri publication serialized chars | 50 056 | 35 563 | 29 039 |
| long-memory requests | 3 | 2 | 2 |
| long-memory serialized chars | 150 056 | 39 563 | 33 039 |
| large-diff requests | 3 | 2 | 2 |
| large-diff serialized chars | 122 056 | 107 563 | 44 039 |

Offline fixture deltas:

- simple chat: 2 → 1 supervisor request (−50%);
- task-shaped workflows: 3 → 2 supervisor requests (−33%);
- task payload after C.1–C.3: ~42% fewer serialized characters than baseline;
- long-memory payload: ~78% fewer serialized characters than baseline;
- large-diff payload: ~64% fewer serialized characters than baseline;
- the C.3 reviewer profile transmits no full project snapshot or successful command logs;
  large/truncated mandatory evidence triggers owner escalation instead of approval.

These are serialization estimates, not live token or quality measurements.
The Niri publication stages remain deterministic/unchanged; only the
classification/planning shape changes. C.1–C.3 values are modeled from the implemented
compact reviewer/context profiles and are not measured provider tokens.

## 10. Limitations

- The C.2 Context Engine is implemented as `core/context_engine.py` with role profiles,
  aggregate budgets and deduplication. Live model-quality validation of those profiles is still
  pending.
- No live A/B model-intelligence comparison was run. The default remains
  `strategy-driven`.
- Instruction decisions use the existing structured-output retry mechanism;
  the extra retry is bounded to two attempts.
- Explicit `/task` still uses the existing planner path (one planner request,
  no classifier); it is not forced through the unified decision because the
  intent is already explicit.
- Image-bearing messages fall back to the existing chat path because the text
  decision schema does not safely represent images.
- Additional context requests are limited to one and use conversation/memory
  retrieval, not arbitrary file reads.
- The benchmark covers prompt shapes, not model quality, defect detection, or
  real provider cache/cost behavior.
- No paid API, production Telegram or production SQLite changes were made.

## 11. Rollback

Set:

```toml
[orchestration]
mode = "strategy-driven"
```

or revert the C.4 commit. Legacy classifier/planner/strategy code was not
removed. The `orchestration_mode` column is additive; old code ignores it.
No schema downgrade is required.
