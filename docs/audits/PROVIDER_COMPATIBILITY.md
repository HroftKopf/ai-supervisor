# Supervisor Decision Provider Compatibility Audit

- Baseline: `699b3a0` plus C.1–C.3 working changes
- Scope: static inspection only; no paid provider requests
- Related: `agents/supervisor.py`, `providers/adapters.py`, `providers/kimi.py`,
  `providers/base.py`, `core/instructions`, `docs/audits/INSTRUCTION_DRIVEN_ORCHESTRATION.md`

## Decision protocol

The instruction-driven mode sends one `submit_decision` tool call containing:

- `action`: chat/task/clarification/blocked/deterministic/context_request;
- `response`, `clarification`, `context_query`, `reason`;
- `task_spec`: nested TaskSpec or null;
- `operation`, `operation_args`, `confidence`.

Pydantic `SupervisorDecision` validates the payload after tool-call parsing. Unknown/invalid
actions and missing required payloads fail closed. The orchestrator applies the existing
preflight contract, owner approval policy, revision checks, review and acceptance gates.

## Provider matrix

| Provider path | Structured output | Tool choice | Thinking/reasoning | Cache | Verified live? |
|---|---|---|---|---|---|
| Kimi (K3.1 Chat Completions) | native tool call, `submit_decision` | `required` with exactly one tool | `reasoning_effort` passed; thinking is not disabled | `prompt_cache_key` in `extra_body` | No |
| OpenAI Responses | function tools, strict schema | `required` mapped to tool choice | reasoning effort mapped; `max`→`high` | `prompt_cache_key` when capability enabled | No |
| OpenAI-compatible | delegated to Kimi Chat Completions client | same as Kimi | provider-dependent | provider-dependent | No |

## Verified compatibility findings

### Kimi

- `KimiClient.complete` rejects forced named `tool_choice` mappings and accepts
  `tool_choice="required"` only when exactly one tool is supplied. The decision path
  supplies one `submit_decision` tool; this matches the existing planner/reviewer pattern.
- Kimi tool-call validation requires returning the assistant message including
  `reasoning_content`; `SupervisorAgent._structured_call` preserves it on retry.
- Kimi stream parsing handles tool-call argument deltas, finish reason and usage.
- Thinking is not disabled for the decision path. No paid verification was run, so the
  K3.1 thinking + required-tool combination remains a live-verification item.

### OpenAI Responses

- System messages are moved to `instructions`; function tools are flattened.
- `strict=True` is applied to function schemas. The decision `task_spec` uses an `anyOf`
  of the TaskSpec schema and `null`. This is a **compatibility risk**: strict structured
  output providers may reject or weaken nested `anyOf` schemas. It must be verified with the
  selected OpenAI model before enabling instruction mode there.
- `reasoning` is only sent when capability allows; no reasoning setting was changed by C.4.
- OpenAI adapter maps `input_tokens_details.cached_tokens` and
  `output_tokens_details.reasoning_tokens`; these are subsets of input/output and are not
  added twice.
- OpenAI retries are disabled in the client (`max_retries=0`); structured retry remains
  bounded to two attempts in the supervisor.

### OpenAI-compatible

- Reuses `KimiClient` Chat Completions behavior. A server may not support required tool
  choice, `reasoning_effort`, streaming usage or prompt caching. Capability flags are not
  enforced by `SupervisorAgent` before sending the decision; unsupported endpoints must be
  excluded by configuration or verified separately.

### DeepSeek Harness worker

- Not a supervisor decision provider. Its internal tool/thinking/caching behavior is
  controlled by Harness and is not modified by C.4.
- Worker usage remains recorded separately; no attempt is made to fabricate Harness
  per-request structured-output semantics.

## Failure/recovery behavior

- Invalid structured decision → `SupervisorError`/validation failure; bounded two-attempt
  structured retry; then the request is marked retryable/failed, without classifier/planner
  fallback and without repeated side effects.
- A second context request → explicit failure; no loop.
- Unsupported deterministic operation → `SupervisorError`, request failed; no arbitrary
  operation execution.
- Missing/CRITICAL TaskSpec permissions → existing preflight blocks before worker.
- Provider errors → request retryable, no legacy fallback duplicate.

## Assumptions requiring live verification

1. K3.1 thinking + `tool_choice="required"` + one tool works for `submit_decision`.
2. Kimi accepts the nested `task_spec` `anyOf` schema and returns complete TaskSpec JSON.
3. OpenAI strict mode accepts the nested `anyOf` decision schema.
4. OpenAI-compatible endpoints support required tool choice and usage details.
5. Provider cache keys provide the expected prefix reuse with the instruction prompt.
6. Structured retry does not trigger duplicate side effects (there are no side effects in
   the decision call itself; task execution starts only after validation).

No paid request was made to verify these assumptions.
