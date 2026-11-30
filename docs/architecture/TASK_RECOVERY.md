# Task recovery

Task status is the state machine; durable request/evidence checkpoints are separate.

- Request capture is atomic and idempotent; duplicate delivery returns the existing task.
- Task creation, accepted event and request binding are one transaction.
- Evidence checkpoints verify request revision, spec hash, worktree manifest, HEAD/index/
  tracked/untracked content.
- Stale evidence blocks for owner decision; worker is not automatically rerun.
- C.3 review evidence truncation/missing manifest blocks acceptance.
- COMPOSITE resumes from persisted stages; completed stages are preserved.
- Publish verifies remote SHA before repeating; already published is recovered without push.
- COMPOSITE amendment is rejected when executable stages already exist.
- Startup recovery marks interrupted active tasks consistently; full checkpoint parity for every
  crash boundary remains partial.
