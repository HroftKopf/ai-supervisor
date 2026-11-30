> Historical snapshot. Current behavior and architecture are documented in the repository
> README, `docs/ARCHITECTURE.md` and current user/configuration docs. This report is preserved
> for traceability.

# Phase 2.9.3 progress

Baseline for this continuation: `800053c`.
Current state after this work: see final commit/report.

## Completed in this session

- Provider call identity is constructed before the request and carried on
  `ProviderResponse.identity`; usage carries request/provider/model/role/attempt/stage fields.
- Canonical roles and aliases; quota is provider-scoped instead of all-role.
- Provider quota state is persisted in `provider_states` and hydrated at startup. A persisted
  `QUOTA_EXHAUSTED` blocks only that provider.
- Request provenance: immutable `source_request`, request ID/revision/provenance; planner uses the
  original request.
- Review checkpoint uses persisted evidence and skips worker on resume.
- EvidenceManifest binds HEAD, index, tracked changes, untracked metadata, evidence/spec hashes,
  request revision. Modified worktree invalidates checkpoint.
- Reviewer context is built from the task worktree.
- Explicit `/chat`, `/task`, `/auto`; `/usage` menu/callback HTML fixed.
- Memory retrieval filters scope before limit and uses query relevance.
- Health/generation readiness separated; model listing does not clear quota.
- Owner-approved `/provider recover` with minimal generation probe, single-flight lock,
  provider/model/generation-bound approval, usage identity registration and atomic persisted
  AVAILABLE transition. Persistence is written before the in-memory block is cleared.
- No hidden structured-output token escalation.
- Owner amendments/revisions: `/amend`, `/revisions`, revision history, atomic activation,
  approval binding and artifact invalidation.
- Tests increased from 160 to 201; coverage remains ~68% statements / 51% branches.

## Not completed — do not claim Phase 2.9.3 accepted

- Budget Engine 2.0: no reservation table/lifecycle, no preflight reservation before dispatch, no
  atomic concurrent reservation, no unknown-usage reconciliation.
- Provider recovery is implemented offline with a mock provider: `/provider recover`, single-flight,
  approval binding and persisted clear. Live paid generation probe was not executed.
- Context Engine 2.0: typed fragments, per-role fragment budgets, mandatory retention,
  deduplication pipeline and diagnostics are not implemented. Only memory retrieval and reviewer
  worktree freshness are partial.
- Orchestrator decomposition: not started; orchestrator remains monolithic.
- Request ID is persisted on tasks/requests; stage/usage foreign-key linkage is still partial.
- Full fault-injection matrix, multi-process SQLite, disk-full, and live provider/Telegram tests are
  not complete.
- Learning chapters 12–18 and architecture docs CONTROL_PLANE/PROVIDER_LIFECYCLE/TASK_RECOVERY/
  CONTEXT_ENGINE/BUDGET_ENGINE are not complete.

## Request integrity / deduplication (B.1)

- Durable `requests` table with unique `dedup_key`.
- Dedup key is Telegram-derived: `telegram:<chat_id>:<message_id>:<mode>`.
- Request capture uses an atomic conditional reclaim (`status='captured' AND task_id IS NULL`);
  only the SQLite winner processes.
- Task insert, accepted event and request binding are one SQLite transaction.
- Existing task by `request_id` is discovered before creating a second task/event.
- `/task` and `/auto` both use the request gateway; `/task` preserves `source_message_id`.
- `recovery_reset()` returns crashed `processing` requests to `captured` only when no task was attached.
- Failure lifecycle: `retryable`, `rejected`, `cancelled`, `failed`, `chat`, `task`.
- `/request retry <request_id>` re-queues only retryable/failed/cancelled requests; no automatic paid retry.
- Original owner/project/conversation/request_id are preserved across reclaim and project switch.
- `source_request` remains immutable through normal `update_fields`.
- Original requests over 8000 chars are rejected, not truncated.
- Title hints and request records are redacted.

Regression tests: duplicate Telegram delivery, identical text with different message IDs, 20 concurrent
captures, 20 concurrent reclaims, reclaim keeps request_id/project, restart redelivery, `/task`
source id, transactional task/binding rollback, existing task discovery, classifier quota/network
lifecycle, cancellation, long-request rejection, redaction, immutable fields, owner authorization,
v9→v10 migration preserving tasks/memory.

Current full suite: **250 passed, 4 skipped**; coverage **69% statements / 53% branches**.

## Owner amendments / request revisions

- `request_revisions` stores revision number, previous revision, effective requirements,
  owner amendment, author, origin, fingerprint and timestamp.
- Initial revision is created atomically for new tasks; legacy tasks get a lazy initial revision
  with `author_id=NULL` and origin `initial` (no invented provenance).
- `/amend <task_id> <full new requirements>` shows task/current revision/new text/invalidations and
  requests owner approval. `/amend` is a full replacement, not a model-generated patch.
- `/revisions <task_id>` reads SQLite only; no LLM call.
- Atomic activation updates task active revision, clears TaskSpec/review/evidence pointers, revokes
  pending task approvals, writes an audit event and preserves worktree/commits/logs as historical.
- Approval is bound to task, expected revision and content fingerprint; stale/concurrent approvals
  fail.
- Planner uses active revision and records `TaskSpec.request_revision`; resume invalidates stale
  specs. Amendment never starts a worker automatically.
- Allowed amendment states: paused, interrupted, blocked, retry_wait, waiting_input,
  waiting_approval, failed. Running/reviewing/completed tasks are rejected.

Revision isolation:

- COMPOSITE with existing executable stages rejects amendment; stages are preserved untouched.
- Completed/partially completed/published/merged tasks reject amendment.
- Amendment records old session, DSH home, worktree, branch, logs and diff references in
  `task_sessions`, then clears active references. Old files are not deleted.
- New revision uses `task-<id>-r<revision>` worktree/branch, so previous worktree is not reused.
- Amendment activation rechecks status and job under the per-task action lock; the SQLite update
  itself requires an allowed status and expected revision.
- Pending and approved-but-unconsumed approvals are revoked; consume also verifies
  `request_revision` against the current task.
- Documentation and Telegram help state COMPOSITE/completed/published limits and full-revision
  semantics.

Regression tests: original preserved, revision provenance, planner effective text, running/
completed rejection, unauthorized owner, old approval rejection, concurrent amendments,
spec/review/evidence invalidation, old approval revocation, SQLite rollback, restart persistence,
legacy initial revision, `/revisions` without LLM, no automatic worker, COMPOSITE stages,
published/merged rejection, session/worktree retirement and preservation, status-change rejection.

## Evidence integrity / acceptance gate (B.3)

- `EvidenceManifest` format v2 includes canonical worktree, base ref/commit, HEAD, index, tracked
  diff, recursive untracked content hashes, content-tree hash, validation hash, task/project/revision,
  spec fingerprint and explicit unsafe-path list.
- Untracked directories are traversed recursively; Git NUL paths are parsed; ordering is sorted.
- Sensitive files and symlinks are never read; they are recorded as `unsafe_paths` and block
  acceptance. External symlinks are not followed.
- Validation content is hashed before and after checks; a change aborts validation.
- Worktree content is checked again immediately before and after commit; stale test results are
  rejected.
- ReviewResult is bound to task, revision, spec hash, manifest hash and reviewed commit.
- Evidence is recomputed after the reviewer call; changes during review block acceptance.
- `AcceptanceGate` verifies task status, active revision, spec, evidence/manifest integrity, review
  binding/verdict, HEAD, branch SHA, base branch and permission policy.
- Acceptance buttons use a short `acpt:<approval_id>` token; Telegram `callback_data` is bounded
  to 64 UTF-8 bytes by the `Button` type. The token is stored in `approvals` with task, owner,
  revision, manifest fingerprint, reviewed commit, expiry and single-use status.
- Old `acc:*` callbacks are rejected. `/accept <task_id>` remains an explicit owner command and
  runs the same current-evidence gate.
- Merge approvals include revision/manifest/commit binding.
- `Workspace.apply` verifies the task branch still points at the reviewed SHA and merges that
  immutable SHA with `--ff-only`, never the mutable branch name.
- COMPOSITE publish requires completed validation stages, a matching manifest/HEAD, branch SHA,
  remote/branch/SHA-bound approval and an intact worktree. Final COMPOSITE evidence is manifest-bound.
  Already-pushed remote equality is recovered without a second push.
- Already-completed merge recovery verifies the reviewed commit/manifest without requiring the
  worktree to still exist.

Regression tests: unchanged acceptance, dirty worktree, moved branch/base, untracked same-size/
same-mtime change, nested untracked artifact, external symlink, validation configuration change,
validation/commit mutation, worktree mutation during reviewer call, stale review revision,
corrupt/missing manifest, short callback size, mock Telegram adapter, stale/reused/unauthorized
tokens, COMPOSITE missing validation evidence, post-validation/post-approval SHA move, deterministic
COMPOSITE workflow, already-pushed recovery, READ_MODIFY/COMPOSITE existing workflows.

## Instruction-driven orchestration (C.4)

- `[orchestration].mode` supports `strategy-driven` (default) and experimental
  `instruction-driven`.
- Instruction mode uses one validated `submit_decision` call for intent, delegation,
  clarification, deterministic operations and TaskSpec; it does not run classifier+planner.
- `SupervisorDecision` rejects invalid task/chat/clarification payloads; deterministic
  operations are limited to `status`, `tasks`, `usage`; context requests are bounded to one.
- The decision context uses project metadata/file names without a second full file snapshot;
  executor/reviewer/acceptance security paths are unchanged.
- `usage_events.orchestration_mode` (schema v14) records mode; worker usage now records
  `executor` role and stage ID where applicable.
- Existing explicit handlers remain LLM-free fast paths; legacy strategies and mode remain.
- Versioned global instructions: `prompts/supervisor_instructions.md`; offline benchmark:
  `benchmarks/instruction_driven_offline.py`.
- Regression suite: **250 passed, 4 skipped**; instruction fixtures show 2→1 supervisor
  requests for chat and 3→2 for task-shaped workflows (offline estimates, not live usage).

## Usage observability (C.1)

- `usage_events` schema v14 stores derived uncached input, provider attempts, retry
  attempts, usage source and explicit cost status.
- Kimi transport attempts are attributed; structured retries merge attempt counts.
- Unknown pricing is stored as `cost=NULL`, `cost_status='unavailable'`; configured pricing
  is `estimated`.
- `by_role`, `by_provider`, `by_model`, `by_stage` and `by_orchestration_mode` expose
  attribution; legacy rows remain compatible with null/unknown values.
- Worker usage records `executor`, stage ID where available and `usage_source='harness_events'`;
  unavailable Harness attempts are not fabricated.

C.1 tests: `tests/test_usage_observability.py` (4 cases). Full suite **250 passed, 4 skipped**.

## Context Engine (C.2)

- Added `core/context_engine.py` with role profiles and aggregate project/conversation/memory
  budgets.
- Conversation and memory blocks are deduplicated and bounded; long history no longer exceeds
  the configured aggregate budget through `_conversation_block`.
- Planner and instruction-mode supervisor use the centralized engine; the instruction decision
  no longer builds a duplicate preliminary context snapshot.
- Normal tasks no longer pre-build an unused project context before the worker; COMPOSITE keeps the
  required shared context.
- Context bundles expose component sizes and a snapshot fingerprint; project instruction changes
  invalidate the fingerprint.
- No extra LLM call is used for context selection.

C.2 tests: `tests/test_context_engine.py` (3 cases). Full suite **250 passed, 4 skipped**.

## Reviewer optimization (C.3)

- Added `core/review_context.py`: reviewer receives task requirements, acceptance criteria,
  changed files, bounded diff, check summaries, security/manifest fields and small snippets of
  surrounding changed code.
- Full project snapshots, full successful command logs, full worker reports and duplicate
  TaskSpec/project metadata are no longer sent to the reviewer LLM.
- Complete evidence remains stored in SQLite/worktree; acceptance/manifest checks still use it.
- Missing/unsafe/truncated mandatory evidence triggers a safe block for owner review instead of
  an unsupported approval.
- Reviewer context is size-limited by `context.review_diff_chars`, `review_worker_chars`,
  `review_surrounding_chars`.

C.3 tests: `tests/test_review_context.py` (2 cases). Full suite **250 passed, 4 skipped**.

## Provider recovery test matrix

| Test | Result |
|---|---|
| models.list does not clear quota | PASS |
| successful probe clears persisted block | PASS |
| restart after successful recovery keeps AVAILABLE | PASS |
| failed probe keeps block | PASS |
| network error does not confirm recovery | PASS (direct probe failure/block retained) |
| probe without approval | PASS (no provider call before approval) |
| repeated approval cannot generate twice | PASS |
| concurrent probes are single-flight | PASS |
| usage belongs to fake provider | PASS |
| changed provider config invalidates approval | PASS |
| two approvals for one block → one probe | PASS |
| stale approval from prior generation → no probe | PASS |
| concurrent approvals → one probe | PASS |
| SQLite persistence failure retains block | PASS |
| unknown quota identity does not block planner | PASS |
| independent provider quota isolation | PASS |

Live generation probe: NOT RUN (no paid API authorization).

## Exact next step

Implement Milestone C in a new change set:

1. Add `budget_reservations` schema and atomic SQLite reservation service.
2. Wire preflight `reserve → dispatch → reconcile/release` around every Supervisor LLM call.
3. Add concurrent reservation tests and unknown-usage tests.
4. Then decompose Orchestrator into request/planning/execution/review/recovery facades with
   characterization tests before moving code.

No live API calls or production SQLite changes should be made for these steps.
