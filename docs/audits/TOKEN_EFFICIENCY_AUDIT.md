> Diagnostic snapshot from C.0. C.1–C.4 were implemented later; current status is in
> [TOKEN_EFFICIENCY.md](../TOKEN_EFFICIENCY.md) and [ORCHESTRATION.md](../ORCHESTRATION.md).

# Token Consumption and Context Efficiency Audit

- Repository: `ai-supervisor`
- Baseline: `699b3a0`
- Audit date: 2026-11-30
- Scope: diagnostic only; no application changes, no paid API calls, no production SQLite writes,
  no Telegram traffic
- Evidence: static source inspection, read-only SQLite queries, installed SDK source, prompt
  measurements. Historical data is from `var/ai_supervisor.db` in read-only URI mode.

## 1. Executive summary

The system currently makes four categories of paid LLM work:

1. **Control-plane calls to Kimi** for classification, planning, review, chat and summarization.
2. **DeepSeek Harness worker turns** for task execution; one worker attempt may contain many
   internal model requests.
3. **COMPOSITE stage calls** (`kimi_analyze`, and one DSH worker per `deepseek_change`).
4. **Explicit provider recovery probes**.

The main confirmed efficiency problems are not a single missing truncation. They are:

- the reviewer receives a second, freshly built project snapshot plus a serialized
  `Evidence` object that can contain an 80 000-character diff, 20 000-character worker
  stdout/stderr tails and a large worker report;
- the planner receives both `_project_block` and a full `ProjectContextBuilder` snapshot,
  including project instructions and selected file contents; project metadata is duplicated;
- conversation history sent to classifier/planner is rebuilt from up to 12 messages at
  3 500 characters each, independently of `memory.max_context_chars`;
- memory has a 20-entry limit but no total character budget; content per entry can be 8 000
  characters;
- a project context snapshot is built before every normal task in `_run_task`, then built again
  after the worker for review; the first snapshot is not used by a normal worker;
- the worker receives a pretty-printed full TaskSpec and full project instructions; the reviewer
  receives the same spec again in pretty JSON;
- the DeepSeek worker usage path has an unresolved cache/input-token semantics problem: historical
  DeepSeek rows contain `cached_tokens` far larger than `input_tokens`;
- roles and workflow stages are not consistently recorded, especially for DeepSeek worker calls;
- cost is stored as `0.0` both when no price is configured and when a real free/zero price exists;
- no local tokenizer is installed, so prompt sizes in this report use a clearly labeled
  character-based estimate, not provider token counts.

The largest opportunity is not merely shortening prompts. It is making **one authoritative
context budget per request**, removing duplicate project/spec/evidence payloads, and first fixing
usage instrumentation so savings can be measured without guessing.

No paid benchmark was run. Historical data is too small (4 tasks, 23 usage events) for statistical
generalization.

## 2. Methodology and confidence labels

- **Verified**: directly visible in source, SQLite read-only results, prompt files, or installed SDK
  source.
- **Inferred**: follows from code structure but was not measured with a live provider.
- **Estimate**: token/percentage estimate; not a measured provider result.

Prompt sizes were computed as UTF-8 character counts divided by 4. This is only a rough
Russian/English mixed-text approximation. `tiktoken`, `transformers`, `tokenizers` and
`sentencepiece` are not installed in the project virtual environment. Provider-recorded usage in
`usage_events` is reported separately and is not treated as exact prompt size.

No raw prompts, secrets, command output or raw source files are reproduced in this report.

## 3. Current token accounting architecture

### 3.1 Normalized model

`src/ai_supervisor/models.py:TokenUsage` has:

`input_tokens`, `output_tokens`, `cached_tokens`, `cache_write_tokens`,
`reasoning_tokens`, `requests`, `duration_ms`, plus provider call identity.

`total_tokens` is computed as `input_tokens + output_tokens`. It does **not** add
`cached_tokens` or `reasoning_tokens` separately. That is correct only if the provider includes
cached and reasoning tokens in its input/output totals.

`src/ai_supervisor/core/usage.py:UsageService.record` persists normalized usage to
`usage_events`. The table also stores `raw_usage_json`, role, routing level, context character
count and request identity.

### 3.2 Provider mappings

| Provider/path | Input | Cached | Reasoning | Requests | Raw usage |
|---|---|---|---|---|---|
| Kimi `_parse_usage` (`providers/kimi.py`) | `prompt_tokens` | `prompt_tokens_details.cached_tokens` | `completion_tokens_details.reasoning_tokens` | 1 per completed completion | normalized usage only |
| OpenAI Responses `_normalize` (`providers/adapters.py`) | `usage.input_tokens` | `input_tokens_details.cached_tokens` | `output_tokens_details.reasoning_tokens` | 1 | selected raw fields |
| OpenAI-compatible | delegated to `KimiClient`/Chat Completions semantics | provider-dependent | provider-dependent | provider-dependent | normalized |
| DSH worker `_extract_usage` (`worker_runner.py`) | sum of `inputTokens` fields | sum of `cacheReadTokens` | sum of `reasoningTokens` | count of usage events | only normalized aggregate stored |

Kimi and OpenAI reasoning tokens are provider-reported subsets of output. They must not be added
again to `output_tokens` for cost. The cost estimator therefore charges output once, including
reasoning.

Kimi retries (`KimiClient.complete`, up to `max_retries + 1`) happen below the usage recorder.
Only the successful completion's usage is returned. Failed/retried attempts that consumed remote
tokens do not have a separate normalized record.

### 3.3 Cost semantics

`UsageService.estimate_cost_amount` returns `(0.0, "")` when no price is configured for the
provider/model. It also returns `0.0` when the configured price is genuinely zero. The database
therefore cannot distinguish:

- **measured provider cost** (not provided by these APIs in this code),
- **estimated cost from configured prices**,
- **unavailable cost**,
- **zero-cost provider**.

Historical rows show `cost = 0.0` with no configured price; that means unavailable, not free.

### 3.4 Metric availability

| Metric | Availability | Status |
|---|---|---|
| Input tokens | `usage_events.input_tokens` | measured from provider/DSH event |
| Output tokens | `usage_events.output_tokens` | measured |
| Reasoning tokens | `usage_events.reasoning_tokens` | measured where provider reports; Kimi/OpenAI yes, DSH path often zero |
| Cached input | `usage_events.cached_tokens` | measured where provider reports; DSH semantics suspect |
| Uncached input | derived only in cost estimator; not stored | not directly observable |
| Total tokens | `input + output` property | ambiguous if cache is separate |
| Request count | `usage_events.requests` | measured for Kimi/OpenAI; DSH counts usage events, not necessarily model requests |
| Cost per request | not stored as a field | unavailable unless computed from estimated event cost |
| Cost per task/provider/role | aggregates exist | cost only if prices configured; role missing for worker |
| Cost per workflow stage | `stage_id` column exists | only some Kimi stage calls populate it; worker/stage incomplete |
| Retry consumption | not separately recorded | structured retry merged into one event; transport retries invisible |

## 4. API request lifecycle

### 4.1 Diagram

```
Telegram update
  -> Dedupe/Owner middleware
  -> Handlers
       |-- /chat  -> Orchestrator.chat_direct
       |             -> ConversationService.add_message
       |             -> build_context
       |             -> _chat -> SupervisorAgent.chat -> provider complete (no classifier)
       |
       |-- /task  -> Orchestrator.create_task_from_text
       |             -> RequestEnvelope capture
       |             -> _begin_task -> request/task transaction
       |             -> _run_task -> _plan_task -> SupervisorAgent.plan (Kimi)
       |
       |-- /auto  -> handle_incoming
       |             -> RequestEnvelope capture
       |             -> SupervisorAgent.classify (Kimi)
       |             -> chat OR task
       |
       +-- ordinary message -> handle_incoming
                     -> classifier -> chat/task/clarification

Task execution
  _run_task
    -> _plan_task
         -> context_builder.build (project files/metadata)
         -> memory_context
         -> SupervisorAgent.plan (Kimi, structured tool)
    -> _execute_task
         -> Workspace.prepare
         -> WorkerManager.run
              -> worker_runner.main
                   -> DeepSeekHarness.run or resume_session
                   -> N internal DSH model/tool turns
         -> collect_evidence
              -> configured test/build commands (deterministic)
         -> commit_changes
         -> build_manifest
         -> ReviewGate.precheck (deterministic)
              -> if validation fails: no reviewer LLM
              -> if pass: SupervisorAgent.review (Kimi)
         -> acceptance -> deterministic AcceptanceGate, no LLM
```

### 4.2 Call-site inventory

| Call | File/function | Trigger | Role | Notes |
|---|---|---|---|---|
| Classification | `core/orchestrator.py:handle_incoming` -> `supervisor.classify` | auto mode ordinary message | classifier | `/task` and `/chat` bypass it |
| Planning | `core/orchestrator.py:_plan_task` -> `supervisor.plan` | new task; resume without spec | planner | rework normally reuses spec |
| Execution | `core/worker_manager.py:WorkerManager.run` -> `worker_runner.main` -> DSH | each worker attempt | executor/DSH | many internal requests; not one API call |
| Review | `_resume_review_checkpoint` and `_execute_task` -> `supervisor.review` | only if deterministic precheck passes | reviewer | one per reviewed attempt |
| Chat | `_chat` / `_stage_kimi` -> `supervisor.chat` | chat, Kimi analysis stage | chat / analysis | COMPOSITE analysis reuses chat path |
| Summarization | `_schedule_summary` -> `supervisor.summarize` | chat after message threshold | summarizer | asynchronous background job |
| COMPOSITE planner | `_plan_task` | COMPOSITE task creation | planner | one plan with stage DAG |
| COMPOSITE deepseek stage | `_stage_deepseek` | stage execution | executor | each stage can launch a DSH worker |
| Provider recovery | `_execute_provider_recovery` -> `registry.probe_generation` | owner confirmation | provider_recovery | not a task workflow call |
| Experience | `memory/experience.py` | success/failure | none | deterministic; no LLM |

### 4.3 Request frequency per task/workflow stage

For a normal auto-mode task, with no rework and a passing deterministic precheck:

- 1 classifier request;
- 1 planner request;
- 1 worker attempt (N internal DSH requests);
- 0 reviewer requests if deterministic precheck fails; otherwise 1 review request;
- 0 control-plane requests for validation, commit, acceptance or notifications;
- optionally 1 summarizer request after a chat crosses the threshold.

For a rework cycle, worker + review requests repeat per attempt. `max_rework = 3` and
`max_iterations = 12` are the current bounds. A planner re-run is possible on
`RootCause.PLANNER_ERROR`, but not on ordinary rework.

For COMPOSITE: one planner request, then stage-specific work. `kimi_analyze` adds one Kimi call
per stage; `deepseek_change` adds one worker process per stage attempt; deterministic stages add no
LLM call.

### 4.4 Retry and recovery

- `KimiClient.complete` retries transient rate/connection errors up to
  `max_retries + 1` (default 3 retries), resending the full request. Failed attempts are not
  separately recorded.
- `SupervisorAgent._structured_call` makes at most two structured attempts. On validation failure
  it appends the prior assistant message (including `reasoning_content`) and tool error results,
  then sends the expanded conversation again. `TokenUsage.merge` sums both attempts into one
  emitted usage event, with the final attempt identity.
- `_retry_wait` does not auto-restart; it requires owner `/resume`.
- Worker retries are separate `WorkerManager.run` calls. DeepSeek usage is recorded per worker
  result, not per internal DSH turn.
- Already-pushed COMPOSITE recovery verifies remote SHA and avoids a second push.

## 5. Context management audit

### 5.1 Context sources and limits

| Source | Builder | Current limit | Used by |
|---|---|---|---|
| System prompt | `PromptRegistry.compose` / `SupervisorAgent` | profile file | classifier/planner/reviewer/chat/summarizer |
| Project block | `Orchestrator._project_block` | instructions 4 000 chars | classifier/planner/reviewer/chat |
| Project snapshot | `ProjectContextBuilder.build` | 30 000 chars total; 8 selected files; 12 000 chars/file | planner and reviewer; COMPOSITE stages |
| Conversation window | `ConversationService.build_context` | 16 messages / 24 000 chars | classifier/planner/chat |
| Conversation block | `Orchestrator._conversation_block` | last 12 messages, 3 500 chars each | classifier/planner |
| Memory | `ConversationService.memory_context` | 20 entries; 8 000 chars per entry; no total cap | planner/chat |
| Summary | `ConversationService.build_context` | 6 000 chars | chat only |
| Tools | `SupervisorAgent` | intent 749 chars; spec 3 148; review 1 049 | structured calls |
| Capabilities | `core/capabilities.py` | 1 235 chars | planner |
| Strategies | `StrategyLibrary.select` | 2 selected | planner |
| Diff/evidence | `Workspace.collect_evidence` | diff 80 000 chars; stdout/stderr 6 000 per check; worker tails 20 000 | reviewer |
| TaskSpec | `TaskSpec` | 8 000 goal/source limits; serialized JSON | planner output, worker, reviewer |

### 5.2 Verified inefficiencies

**C-1. Reviewer receives duplicate and oversized context.**
`SupervisorAgent.review` (`agents/supervisor.py`) serializes full `spec.model_dump()` and full
`evidence.model_dump()` with `json.dumps(..., indent=2)`, then appends a freshly built
`project_context`. `Evidence` includes `diff` (up to 80 000 chars), worker `stdout_tail` and
`stderr_tail` (up to 20 000 each), `final_response` (up to 100 000 from worker runner), and check
tails. Project context can add 30 000 chars. This can be tens of thousands of tokens per review
even when only a small diff is relevant.

**C-2. Planner receives project metadata twice and full file snapshots.**
`_plan_task` passes both `_project_block(project)` and `project_context` from
`ProjectContextBuilder.build`. `_project_block` already contains project name/path/description,
stack, base branch and instructions; `ProjectContextBuilder` repeats project metadata and adds file
contents. The reviewer repeats the same pattern.

**C-3. Conversation block ignores the configured character budget.**
`ConversationService.build_context` selects at most 16 messages / 24 000 chars, but
`Orchestrator._conversation_block` independently takes the last 12 messages and truncates each to
3 500 chars. Worst-case text is 42 000 chars before the project/capability/memory/system parts,
even though the configured context budget is 24 000 chars.

**C-4. Memory has no total budget.**
`memory_context` selects up to 20 entries. `add_memory` permits 8 000 characters per entry.
A single planner/chat prompt can therefore carry up to ~160 000 characters of memory before any
other context. The actual historical DB has no such large memory, but the cap permits it.

**C-5. Project context is built before every normal task and not used for the worker prompt.**
`_run_task` calls `context_builder.build(project)` before `_execute_task`. For non-COMPOSITE tasks,
`_execute_task` does not use that argument; it rebuilds project context after the worker for review.
The first build performs git/file reads and can consume 30 000 chars of temporary memory but is not
transmitted to the normal worker. The review path builds the project snapshot independently.
COMPOSITE uses the prebuilt context for stages.

**C-6. Worker prompt duplicates the TaskSpec and project instructions.**
`_worker_prompt` uses pretty-printed `json.dumps(spec.model_dump(), indent=2)` and appends project
instructions and extra read paths. The worker system prompt (`prompts/worker.md`) also repeats
security/scope rules. On rework, the previous review findings are added up to 8 000 chars.

**C-7. Chat history is resent with assistant reasoning.**
`ConversationService.messages_for_api` adds `reasoning_content` to every assistant message.
`build_context` charges reasoning against its character budget, but every chat turn resends the
contents of the retained window. There is no incremental context store beyond the provider cache.

**C-8. Summarization transcript has no aggregate character cap.**
`ConversationService.maybe_summarize` builds a transcript from up to 200 old messages and the
previous summary, then calls the summarizer. Individual messages are not capped in storage; a long
assistant answer can make one summarization request very large. The output is capped at
`summary_max_chars = 6 000`, but the input is not.

**C-9. Repeated repository retrieval.**
`ProjectContextBuilder.build` runs `git ls-files`, selects up to eight files, reads them, and
redacts them. It is called by planner and again for review; no cache keyed by project/HEAD/goal is
used. This is primarily I/O and context waste, not necessarily billable tokens, but it feeds the
review prompt.

**C-10. Stage context truncation is inconsistent.**
`_stage_kimi` and `_stage_deepseek` truncate project context to 20 000 chars, while the builder
allows 30 000. This preserves reproducibility but discards a third of the snapshot without an
explicit diagnostics marker.

**C-11. Context persistence after task completion.**
Messages, conversation summaries, task specs, evidence JSON and review JSON remain in SQLite
indefinitely. `build_context` limits what is sent, but no retention policy exists; old conversations
can continue to seed future context and memory forever.

**C-12. `chat_direct` silently truncates explicit chat input.**
`Orchestrator.chat_direct` applies `text.strip()[:8000]` without the explicit rejection used by
`build_envelope`/`handle_incoming`. This does not consume extra tokens, but it can produce an
answer for partial requirements. It is a correctness/observability issue that should be fixed in a
separate change, not in this diagnostic phase.

**C-13. Structured retry expands the request with prior reasoning and tool errors.**
On an invalid structured response, `SupervisorAgent._structured_call` appends the prior assistant
message (including `reasoning_content`) and one tool error result per returned tool call, then sends
the whole expanded conversation for the second attempt. This is necessary for protocol correctness
but makes a malformed structured response disproportionately expensive. The two attempts are
merged into one emitted usage event, hiding the retry's incremental cost.

### 5.3 Context duplication between roles

- Supervisor classifier and planner both receive project block + history; each is a separate
  request and the history prefix can be cached only if provider caching recognizes it.
- Planner receives `project_context` (files) and `project_block` (metadata/instructions).
- Worker receives TaskSpec and project instructions inside its prompt; the DSH runtime then reads
  files itself, so planner's file snapshot is not reused.
- Reviewer receives TaskSpec again, full evidence (which contains the worker report), and a second
  project snapshot. No executor/reviewer transcript is shared or compacted.
- Chat receives a project block, memory and summary in its system prompt; planner receives a memory
  block but not the conversation summary.

## 6. Prompt efficiency audit

### 6.1 Prompt sizes

Character counts and rough token estimates (`chars / 4`) from the current prompt files:

| Profile | Raw chars | Estimated tokens | Composition |
|---|---:|---:|---|
| `supervisor.md` | 2 460 | ~615 | chat only |
| `classifier.md` | 1 166 | ~291 | + common |
| `planner.md` | 6 289 | ~1 572 | + common |
| `reviewer.md` | 3 307 | ~826 | + common |
| `summarizer.md` | 552 | ~138 | + common |
| `worker.md` | 2 842 | ~710 | worker system prompt |
| `common.md` | 662 | ~165 | added to classifier/planner/reviewer/summarizer |
| `INTENT_TOOL` | 749 | ~187 | classifier tool |
| `TASK_SPEC_TOOL` | 3 148 | ~787 | planner tool |
| `REVIEW_TOOL` | 1 049 | ~262 | reviewer tool |
| `capability_block()` | 1 235 | ~309 | planner |

Approximate composed system prompts:

- classifier: ~1 828 chars / ~457 estimated tokens + tool ~187;
- planner: ~6 951 chars / ~1 738 estimated tokens + tool ~787;
- reviewer: ~3 969 chars / ~992 estimated tokens + tool ~262;
- summarizer: ~1 214 chars / ~304 estimated tokens;
- chat: ~2 460 chars / ~615 estimated tokens;
- worker: ~2 842 chars / ~710 estimated tokens.

These estimates exclude user/context payloads and provider tokenizer differences.

### 6.2 Redundancy and inefficiency

- `planner.md` contains a long COMPOSITE/DAG section and all task-type contract details. It is sent
  for simple bug fixes and read-only tasks too. A conditional profile or compact common contract
  could reduce planner prompt tokens, but changing it can affect planning quality.
- `common.md` is prepended to classifier, planner, reviewer and summarizer. This is a stable cache
  prefix, not waste by itself; the same rules are also partially repeated in `supervisor.md` and
  `worker.md`.
- `worker.md` and the dynamic worker prompt both repeat scope/commit/security rules.
- `TaskSpec` is pretty-printed twice (worker and reviewer) and carries steps, criteria, paths,
  permissions and stage DAG. A compact representation plus a separate evidence format would reduce
  whitespace and duplication.
- `_conversation_block` truncates each message but not the aggregate; max 12 × 3 500.
- `memory_context` has no total length cap.
- `reviewer` evidence JSON contains diff and worker stdout/stderr; the `diff_truncated` flag exists,
  but a truncated diff is still up to 80 000 characters.
- `capability_block()` is static and duplicated in every planner prompt; it could be part of a
  cached system prefix, but it currently sits in the user payload after dynamic project context.
- `SupervisorAgent.chat` passes `tool_choice="auto"` but no tools; no tool schema is transmitted on
  the chat path. Structured paths transmit the fixed tool schema on every attempt.
- Provider-specific transformations differ: Kimi uses Chat Completions streaming; OpenAI Responses
  moves system messages to `instructions`, flattens tools and maps reasoning effort; OpenAI-compatible
  endpoints reuse the Kimi client. Tool output is only re-injected in the structured retry path;
  normal DSH tool output is internal to Harness and not visible to the supervisor usage layer.
- `AGENTS.md` is listed in `core/context.py:IMPORTANT_NAMES`, so it can be selected as a project
  context file. There is no explicit `AGENTS.md` loader or special system-prompt integration in
  ai-supervisor. Whether DSH itself auto-loads it in the worktree is runtime behavior and was not
  verified from the thin SDK wrapper.

## 7. Cache efficiency audit

### 7.1 Provider paths

- **Kimi:** `KimiClient.complete` sets `stream_options.include_usage` and passes
  `extra_body.prompt_cache_key` when provided. Cache fields are parsed from
  `prompt_tokens_details.cached_tokens` and `cache_write_tokens`.
- **OpenAI Responses:** `prompt_cache_key` is passed only when capabilities advertise prompt cache;
  input/output token details are normalized.
- **DSH worker:** no ai-supervisor-controlled `prompt_cache_key`; Harness controls internal caching.
  The SDK exposes no cache API in the inspected wrapper.

### 7.2 Prefix stability

Current cache keys and dynamic placement:

| Call | Cache key | Prefix stability |
|---|---|---|
| classifier | `conv-{id}-classify` | system stable; project/history/user dynamic |
| planner | `conv-{id}-plan` | system stable; project/memory/dialog/query/project snapshot dynamic |
| reviewer | `task-{id}-review` | system/project/spec mostly stable; evidence/diff changes |
| chat | `conv-{id}` | system includes project block, memory and summary; memory/summary changes invalidate the system prefix |
| summarizer | none | no explicit key |
| COMPOSITE analysis | `conv-{id}` via chat | dynamic stage instruction |

The main prefix risk is chat: memory and summary are inserted into the system message before the
message history. A memory edit or new summary changes the beginning of the request and can
invalidate provider cache for the whole conversation. Moving volatile memory/summary to a
user-role block, or ordering stable system → project → history → volatile memory, would improve
prefix reuse but requires provider-specific validation.

### 7.3 Historical cache observations

Read-only `usage_events` from `var/ai_supervisor.db` (schema v6, old schema):

- Kimi: 37 650 input tokens, 16 840 cached tokens (nominal cached/input ~44.7%);
- DeepSeek worker: 19 955 input tokens, 358 272 cached tokens (nominal ~1 795%);
- overall nominal cached/input: 651%.

A cache value larger than input is not a valid hit ratio under a subset semantics. It strongly
suggests that the DSH `cacheReadTokens` aggregation is not comparable to `inputTokens`, or that
multiple usage events repeat a cumulative cache counter. **Do not report a DeepSeek cache hit rate
from these rows.** The instrumentation must be fixed and validated against raw DSH events before
using cache metrics in optimization decisions.

## 8. Workflow efficiency audit

### 8.1 Calls that are already deterministic / avoided

- Validation (`TaskValidator`), evidence manifest construction, acceptance gate, revision
  activation and amendment confirmation do not call an LLM.
- `ReviewGate.precheck` runs deterministic validation; if it fails, the reviewer is not called.
- `/task`, `/chat` and direct commands bypass the classifier where the handler path permits it.
- Provider recovery is owner-triggered, not automatic.
- `ExperienceExtractor` is deterministic.

### 8.2 Unnecessary or avoidable calls

1. **Auto-mode classifier on every ordinary message.** A short explicit request or an obvious
   native command still triggers a Kimi classification unless the user used an explicit handler.
   The classifier prompt includes project block + up to 12 history messages; this is a full paid
   call per auto message.
2. **Prebuilt project snapshot before normal worker.** It is built in `_run_task`, not used for a
   normal worker prompt, and rebuilt after the worker for review. This wastes I/O and can retain
   large strings; it does not directly add model tokens unless a later prompt uses it.
3. **Reviewer for work that deterministic validation already accepts.** Current policy always
   calls the reviewer after a passing precheck. For simple, fully deterministic low-risk changes,
   a policy could allow a deterministic verdict; this is a policy decision, not a code bug.
4. **Repeated planning on resume** only if spec is missing; ordinary rework reuses spec. Good.
5. **Summarizer** is triggered only when `summarize_after_messages` is exceeded; not every chat.
   However, its input transcript is uncapped.

### 8.3 Operations that genuinely require an LLM

- Intent classification for ambiguous natural-language messages.
- Task decomposition and contract generation for non-trivial tasks.
- Semantic review of diffs that deterministic checks cannot assess.
- Chat responses and Kimi analysis stages.
- Summarization of conversation.

## 9. DeepSeek Harness interaction

### 9.1 ai-supervisor controls

- `WorkerManager.run` starts one sandboxed `worker_runner` process per worker attempt.
- `sandbox.worker_argv` sets `DSH_SYSTEM_PROMPT` from `prompts/worker.md`, `--max-tokens` from
  `settings.deepseek.max_tokens`, `--reasoning-effort` from settings, model/provider/profile, and
  `--resume`.
- `_worker_prompt` supplies TaskSpec/project instructions.
- Worker usage is read back from `worker-result.json` and `_extract_usage`; `WorkerManager` records
  it in `usage_events` and `workers`.

### 9.2 Harness controls

The installed SDK is `deepseek-harness-sdk==0.2.2rc2` (per `requirements.lock`); the Python package
is a thin stdio JSON-RPC wrapper around the DSH runtime. It exposes:

- `DeepSeekHarness.run` / `Session.run` / `resume_session`;
- `RunResult.events` and notifications;
- `max_tokens` and `reasoning_effort` at initialization;
- no ai-supervisor API for context compaction, cache keys, or per-turn token budgets.

Therefore:

- internal DSH request count, tool output, context compaction and cache behavior are controlled by
  Harness, not by ai-supervisor;
- a worker attempt is one or many internal model requests; `usage_events.requests` reflects DSH
  usage events, not supervisor API calls;
- `events_count` in `worker-result.json` is the only local count of internal event volume;
- the runtime binary itself is not present as inspectable source in the Python package, so context
  compaction capability and cache semantics remain unverified.

Standalone DSH development sessions outside ai-supervisor workers are not accounted in
`usage_events` unless they are launched through the worker path.

## 10. Historical usage statistics

Read-only source: `var/ai_supervisor.db`, schema v6. It contains 4 tasks, 23 usage events,
21 messages, 5 stages and 8 worker rows. This is a development sample, not production
representative data.

### 10.1 By provider

| Provider/model | Events | Requests | Input | Output | Cached | Reasoning | Stored cost |
|---|---:|---:|---:|---:|---:|---:|---:|
| Kimi `k3.1-pro` | 15 | 15 | 37 650 | 19 630 | 16 840 | 9 262 | 0.0 (unavailable) |
| DeepSeek `deepseek-flash` | 8 | 29 | 19 955 | 30 509 | 358 272 | 0 | 0.0/None (unavailable) |

### 10.2 By task

| Task | Status | Events | Requests | Input | Output | Cached | Reasoning |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | failed (rework 3) | 5 | 12 | 11 983 | 13 165 | 105 728 | 1 386 |
| 2 | failed (rework 3) | 5 | 19 | 12 976 | 22 922 | 256 384 | 1 100 |
| 3 | cancelled | 1 | 1 | 3 299 | 4 211 | 2 304 | 1 954 |
| 4 | completed | 1 | 1 | 4 724 | 5 451 | 0 | 2 070 |
| no task (chat/classifier) | — | 11 | 11 | 24 623 | 4 390 | 10 696 | 2 752 |

Note: task 4 is a COMPOSITE workflow; its completed record has only one Kimi usage row in this
legacy database. Its DSH/worker usage is not present under the same task in these rows.

### 10.3 Aggregates and limitations

- Total input: 57 605 tokens.
- Total output: 50 139 tokens.
- Total requests: 44.
- Total cached field: 375 112; not a trustworthy cache-hit total due to DeepSeek semantics.
- Total reasoning: 9 262 tokens.
- Completed task sample: 1 event, 10 175 input+output; median/mean per completed task is not
  statistically meaningful.
- All task-attributed events: 12, 78 731 input+output, mean ~6 561, median ~5 864 per event.
- Failed tasks 1+2: 10 events, 61 046 input+output; these are the largest consumers. They also
  contain the rework loops, but the legacy schema has no role/attempt fields to separate retries
  from initial work.
- `role` is null on 21 of 23 rows; only the two latest rows (`classification`, `chat`) have roles.
  Per-role costs/usage cannot be reconstructed from this DB.
- `stage_id` usage is absent in the legacy schema; per-stage cost cannot be reconstructed.
- No usable cost: prices are not configured; zeros are unavailable, not free.
- No long-running session sample; only 21 messages in one conversation. Growth behavior is not
  measured.

## 11. Provider-specific limitations

- **Kimi:** usage is read from the final stream chunk; retries and partial failed streams are not
  separately recorded. `raw_usage_json` for Kimi currently receives normalized usage fields, not
  the original provider raw payload. `prompt_cache_key` uses conversation/task keys; cache
  accounting is only as good as provider fields.
- **OpenAI Responses:** input/output details are mapped; cached and reasoning are subsets.
  `prompt_cache_key` is passed only when configured capability allows. No request-level cost is
  stored.
- **OpenAI-compatible:** reuses Kimi/Chat Completions client assumptions. A compatible endpoint may
  omit usage, cache or reasoning fields; missing values become zero, not a typed "unavailable".
- **DeepSeek Harness:** internal request count, context compaction, tools, subagent usage and cache
  are runtime-controlled. The local worker aggregation is not auditable against raw DSH events in
  the current DB. The SDK package is a wrapper; the runtime binary is external.
- **Pricing:** costs are estimates only when configured; the DB has no status field distinguishing
  measured/estimated/unavailable.

## 12. Ranked optimization opportunities

Ranking uses expected impact, evidence confidence and quality/security risk. Token percentages are
estimates, not guarantees. No optimization was implemented in this phase.

### 12.1 Fix usage observability and DSH semantics (priority 1)

- **Root cause:** worker usage has no role/stage identity; Kimi retries merged; DSH cache/input
  semantics inconsistent; cost zero conflates unavailable with free.
- **Evidence:** `worker_runner._extract_usage`, `WorkerManager.run` usage record, historical
  DeepSeek cached/input ratio > 100%, role null on 21/23 rows.
- **Files/functions:** `worker_runner.py:_extract_usage`, `core/worker_manager.py:run`,
  `core/orchestrator.py:_record_kimi_usage`, `core/usage.py`, `models.py:TokenUsage`.
- **Savings:** no direct token savings; prerequisite for every measurable optimization. Hidden
  overspend and false cache claims removed.
- **Complexity:** medium.
- **Quality risk:** low if additive.
- **Security:** keep raw usage scrubbed; do not store prompts.
- **Tests:** DSH event fixtures for cumulative vs per-request usage; cached subset assertions;
  retry attempt accounting; cost status measured/estimated/unavailable.
- **Rollback:** additive columns/records; old rows remain.

### 12.2 Context Engine: one budget per role and no duplicate snapshots (priority 2)

- **Root cause:** planner/reviewer duplicate project metadata and file snapshots; conversation and
  memory limits are not aggregate; prebuilt project context is unused by normal worker.
- **Evidence:** `_plan_task`, `SupervisorAgent.plan/review`, `ProjectContextBuilder.build`,
  `_conversation_block`, `memory_context`.
- **Files/functions:** `core/context.py`, `memory/conversations.py`, `core/orchestrator.py`
  `_plan_task`/`_execute_task`/`_conversation_block`, `agents/supervisor.py:plan/review/chat`.
- **Estimated savings:** 15–30% of control-plane input tokens (estimate), mostly planner/reviewer;
  higher on repositories with large files/instructions.
- **Complexity:** high.
- **Quality risk:** medium-high (omitting context can reduce plan/review quality).
- **Security:** preserve untrusted-data delimiters and redaction; do not cache secrets.
- **Tests:** char/token budget invariants; no duplicate project block/spec; prompt snapshot tests;
  benchmark plan/review quality.
- **Rollback:** feature flag per context policy; retain old builder.

### 12.3 Reviewer payload reduction (priority 3)

- **Root cause:** full diff + worker logs + final response + second project snapshot in review.
- **Evidence:** `supervisor.review` JSON dumps; `Workspace.collect_evidence` limits; reviewer
  prompt.
- **Files/functions:** `agents/supervisor.py:review`, `core/workspace.py:collect_evidence`,
  `core/orchestrator.py` review call sites.
- **Estimated savings:** 20–45% of reviewer input on large diffs (estimate); lower for small diffs.
- **Complexity:** medium.
- **Quality risk:** high if evidence is removed; prefer structured summary + selected diff hunks,
  keeping deterministic checks and manifest binding.
- **Security:** never omit security-relevant diff; keep manifest/acceptance validation.
- **Tests:** A/B review verdict/defect detection; manifest still bound; security cases.
- **Rollback:** configurable evidence profile, old full evidence retained on disk.

### 12.4 Prompt compaction and conditional profiles (priority 4)

- **Root cause:** planner profile carries COMPOSITE detail for all tasks; task spec tool schema is
  large; worker spec is pretty-printed.
- **Evidence:** prompt sizes; `prompts/planner.md`; `TASK_SPEC_TOOL`; `_worker_prompt`.
- **Estimated savings:** 8–20% of planner/worker input (estimate); planner system/tool alone
  ~2.5k estimated tokens per call.
- **Complexity:** medium.
- **Quality risk:** medium-high for planner; low for whitespace compact JSON.
- **Security:** do not remove security/approval constraints.
- **Tests:** prompt snapshot hashes; planner contract tests; A/B plan quality.
- **Rollback:** versioned prompt profiles (existing manifest/baseline mechanism).

### 12.5 Adaptive routing and deterministic fast paths (priority 5)

- **Root cause:** classifier on every auto message; some simple explicit requests still go through
  classification.
- **Evidence:** `handle_incoming` classifier; `/task` and `/chat` bypass.
- **Estimated savings:** 5–12% of total requests in an auto-heavy workload (estimate); 1 classifier
  call per eligible message.
- **Complexity:** low-medium.
- **Quality risk:** medium (misrouting), mitigated by explicit modes and confidence fallback.
- **Security:** deterministic native commands must retain owner checks.
- **Tests:** routing confusion matrix; fallback on low confidence; no task without explicit intent.
- **Rollback:** feature flag/policy toggle.

### 12.6 Cache-prefix stabilization and metrics (priority 6)

- **Root cause:** volatile memory/summary placed before chat history; dynamic project/spec before
  evidence; no cache metrics.
- **Evidence:** `SupervisorAgent.chat` system assembly; `prompt_cache_key`; historical cache fields.
- **Estimated savings:** measured as billed/cache reduction, not necessarily transmitted-token
  reduction; potentially 5–20% cost on long chats (estimate, provider-dependent).
- **Complexity:** medium.
- **Quality risk:** low if content order only; medium if cache keys become cross-conversation.
- **Security:** cache keys must not include secrets; conversation isolation.
- **Tests:** provider mock cache-hit fixtures; prefix hashes; cross-project isolation.
- **Rollback:** revert key/order changes; no data migration.

### 12.7 DSH worker efficiency (priority 7)

- **Root cause:** internal DSH request count/context/history is uncontrolled; resume on rework may
  resend history plus full worker prompt.
- **Evidence:** `worker_runner.main`, SDK wrapper; no compaction/cache API.
- **Estimated savings:** 10–30% of worker input if compaction/incremental prompts are available
  (estimate, low confidence).
- **Complexity:** high and depends on DSH runtime capabilities.
- **Quality risk:** high.
- **Security:** keep sandbox/egress.
- **Tests:** DSH integration with event counts and usage; resumption parity.
- **Rollback:** per-task resume policy flag.

### 12.8 Budget Engine / reservations (priority 8, separate milestone)

- Not implemented. Current `ensure_kimi_budget` is a pre-call check, not atomic reservations; DSH
  worker costs are uncontrolled by it. This audit does not implement it.
- Add after observability/context work.

## 13. Proposed implementation phases

1. **C.1 Observability:** fix worker usage identity, raw usage status, cache semantics, cost status;
   add per-role/stage/attempt attribution and regression fixtures. No user-visible behavior change.
2. **C.2 Context contracts:** introduce a single per-role context budget/serializer; remove
   duplicate project block/snapshot in planner/reviewer; enforce aggregate history/memory caps;
   preserve mandatory security requirements.
3. **C.3 Prompt/evidence compaction:** conditional prompt profiles, compact TaskSpec, reviewer
   evidence profile; benchmark on synthetic tasks.
4. **C.4 Adaptive routing and deterministic paths:** classifier fast path, simple-task policy,
   no unnecessary planner/reviewer calls beyond existing deterministic gates.
5. **C.5 DSH optimization:** only after SDK/runtime capabilities are verified; add worker event
   usage fixtures and A/B resumption.
6. **C.6 Cache policy:** stable prefix ordering, cache metrics, provider-specific tests.
7. **C.7 Budgeting:** reservations/unknown-usage reconciliation, separate phase.

No phase should be implemented until C.1 provides trustworthy measurement.

## 14. Benchmark methodology

Run offline/free with mock providers, temporary SQLite and local Git repositories. Never use paid
API calls or production Telegram.

### 14.1 Scenarios

- simple read-only status/diagnostic task;
- small bug fix with one file;
- feature implementation with multiple files and tests;
- architectural/ambiguous task requiring clarification/planning;
- COMPOSITE import → commit → validate → publish (local bare remote, fake GitHub);
- long chat with summary boundary;
- failed/recovery task: quota/network/validation failure;
- task with large diff/untracked artifacts and sensitive files.

### 14.2 A/B groups

- A: current baseline (`699b3a0`).
- B: one optimization at a time, same provider mock, same prompts except the tested change.
- Use capture providers that record exact request messages/tools/serialized sizes without network.
- Use fake or local DSH only if no paid calls; otherwise mock worker events with documented
  limitations.

### 14.3 Metrics

- task success rate and regression count;
- total input/output/reasoning tokens;
- cache read/write (only if semantics validated);
- API request count and DSH internal event/request count;
- wall-clock duration;
- number of planner/reviewer/classifier calls;
- context chars per request by role;
- security/approval gate outcomes;
- human quality rubric for plans/reviews.

Do not compare only token counts; reject optimizations that reduce tokens but lower correctness,
review quality or security evidence.

## 15. Remaining uncertainties

- DSH internal context compaction, tool context, subagent usage and cache behavior are not exposed
  by the inspected SDK wrapper.
- DSH `cacheReadTokens` vs `inputTokens` semantics are unresolved; the historical >100% ratio must
  not be presented as a hit rate.
- No local tokenizer is installed; token estimates are approximate.
- Historical DB is schema v6 and has 4 tasks/23 events; roles/stages missing. It cannot support
  statistically meaningful cost or cache conclusions.
- No production pricing is configured; all historical `cost = 0.0` is unavailable, not free.
- No live provider calls were made; OpenAI/Kimi cache behavior is inferred from code and not measured.
- The effect of prompt omission on plan/review quality needs an offline quality benchmark before
  implementing context cuts.
- `AGENTS.md` auto-loading by DSH runtime is unverified; ai-supervisor itself has no dedicated
  loader beyond ordinary project-context selection.
- No long-running session data exists to validate growth or compaction hypotheses.

## 16. Audit conclusion

The highest-confidence conclusion is **measurement first**: current worker usage and stage/role
attribution are not reliable enough to optimize safely, and the historical cache anomaly would
mislead a cost-reduction plan. After observability, the strongest verified context inefficiencies
are reviewer payload duplication, planner project/context duplication, unbounded aggregate
memory/history, and the unused pre-worker project snapshot. These are candidates for the follow-up
Context Engine and prompt/evidence compaction phases, not changes made in this diagnostic phase.

No optimization was implemented. No paid request was made. No production SQLite, Telegram or
external service was modified.
