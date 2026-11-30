#!/usr/bin/env python3
"""Offline, free comparison of strategy-driven and instruction-driven prompts.

No provider is called. Sizes are UTF-8 character counts; token estimates are
characters/4 and are explicitly approximate. The script measures the fixed
supervisor request shapes, not model intelligence.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass

from ai_supervisor.agents.prompts import PromptRegistry
from ai_supervisor.agents.supervisor import (
    DECISION_TOOL,
    INTENT_TOOL,
    PROMPTS_DIR,
    REVIEW_TOOL,
    TASK_SPEC_TOOL,
)


@dataclass(frozen=True)
class Measurement:
    scenario: str
    mode: str
    logical_requests: int
    serialized_chars: int
    estimated_tokens: int
    duplicated_context_chars: int
    notes: str = ""


def _json_chars(value: object) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def _measure(mode: str, scenario: str) -> Measurement:
    registry = PromptRegistry(PROMPTS_DIR)
    common = registry.get("common").text
    # Representative fixed fixture, not a captured production prompt.
    project_block = "PROJECT\n" + "project metadata and instructions\n" * 50  # ~2.4k chars
    project_context = "PROJECT_CONTEXT\n" + "selected source file content\n" * 200  # ~6k
    history = "\n".join("USER/ASSISTANT: conversation turn\n" * 20 for _ in range(4))
    memory = "MEMORY\n" + "owner preference and verified experience\n" * 20
    latest = "Please implement the requested change with tests."
    summary = "conversation summary " * 100
    tool_intent = _json_chars(INTENT_TOOL)
    tool_spec = _json_chars(TASK_SPEC_TOOL)
    tool_review = _json_chars(REVIEW_TOOL)
    tool_decision = _json_chars(DECISION_TOOL)

    classifier = len(common) + len(registry.get("classifier").text)
    planner = len(common) + len(registry.get("planner").text)
    reviewer = len(common) + len(registry.get("reviewer").text)
    instructions = len(common) + len(registry.get("instructions").text)
    chat = len(registry.get("supervisor").text)

    strategy_classifier = classifier + len(project_block) + len(history) + len(latest) + tool_intent
    strategy_planner = (
        planner
        + len(project_block)
        + len(memory)
        + len(history)
        + len(latest)
        + len(project_context)
        + 1_235  # capability block
        + tool_spec
    )
    strategy_chat = chat + len(project_block) + len(memory) + len(summary) + len(history)
    strategy_review = (
        reviewer
        + len(project_block)
        + len(project_context)
        + 8_000  # representative spec/evidence JSON, not the 80k diff ceiling
        + tool_review
    )
    instruction_context = "PROJECT_METADATA\n" + "project metadata and file names\n" * 60
    instruction_decision = (
        instructions
        + len(instruction_context)
        + len(history)
        + len(memory)
        + len(latest)
        + 1_235
        + tool_decision
    )
    # C.3 compact reviewer: bounded diff, check summary, changed-file snippets,
    # manifest/revision. Full stored evidence is not transmitted.
    compact_review = reviewer + 9_000 + tool_review
    if scenario == "large_diff":
        strategy_review = (
            reviewer + len(project_block) + len(project_context) + 80_000 + tool_review
        )
        compact_review = reviewer + 24_000 + tool_review
    if scenario == "long_memory":
        strategy_planner += 100_000  # representative uncapped memory pressure
        instruction_decision += 4_000  # ContextEngine memory profile cap
    if scenario in {"simple_chat", "ambiguous"}:
        if mode == "strategy-baseline":
            total = strategy_classifier + strategy_chat
        else:
            total = instruction_decision
        return Measurement(
            scenario,
            mode,
            2 if mode == "strategy-baseline" else 1,
            total,
            total // 4,
            0,
        )
    if mode == "strategy-baseline":
        total = strategy_classifier + strategy_planner + strategy_review
        return Measurement(
            scenario,
            mode,
            3,
            total,
            total // 4,
            len(project_block) + len(history) + len(project_context),
        )
    review = strategy_review if mode == "instruction-c4" else compact_review
    total = instruction_decision + review
    return Measurement(scenario, mode, 2, total, total // 4, 0)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    scenarios = [
        "simple_chat",
        "simple_task",
        "bug_fix",
        "feature",
        "complex_architecture",
        "niri_publication",
        "ambiguous",
        "failed_recovery",
        "long_memory",
        "large_diff",
    ]
    rows: list[Measurement] = []
    for scenario in scenarios:
        rows.append(_measure("strategy-baseline", scenario))
        rows.append(_measure("instruction-c4", scenario))
        rows.append(_measure("instruction-c1-c3", scenario))
    if args.json:
        print(json.dumps([asdict(row) for row in rows], ensure_ascii=False, indent=2))
        return 0
    print(
        "scenario                         mode                requests  chars   est_tokens  duplicate"
    )
    for row in rows:
        print(
            f"{row.scenario:32} {row.mode:19} {row.logical_requests:8} "
            f"{row.serialized_chars:8} {row.estimated_tokens:11} {row.duplicated_context_chars:10}"
        )
    print("\nOffline estimate only. No provider request was sent.")
    print("Token estimates use chars/4 and are not provider-reported usage.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
