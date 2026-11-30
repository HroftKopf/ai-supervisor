# Context Engine

Implemented in `core/context_engine.py` (C.2).

- Role profiles: supervisor, planner, reviewer, chat.
- Aggregate project/conversation/memory char budgets.
- Relevant memory query; exact-content dedup.
- Bounded conversation blocks with newest-message priority.
- Project snapshot fingerprint from path/context/history/memory.
- Metrics: project/conversation/memory/total chars.
- No additional LLM call for context selection.

Instruction supervisor uses project metadata/file names without a second full file snapshot.
Planner uses centralized context. Reviewer uses C.3 compact `review_context.py`; full stored
evidence remains in SQLite/worktree. Profile values are heuristics pending live quality
validation. C.2 does not enforce tokenizer-level limits; sizes are character budgets.
