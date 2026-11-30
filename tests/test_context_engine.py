from __future__ import annotations

import pytest

from ai_supervisor.core.context_engine import PROFILES


@pytest.mark.asyncio
async def test_context_engine_enforces_aggregate_budgets_and_dedup(orchestrator, project) -> None:
    orch, _supervisor, _workers, _notifier, _projects, _tasks = orchestrator
    conversation = await orch.conversations.get_or_create_conversation(424242, project.id)
    for index in range(20):
        await orch.conversations.add_message(
            conversation.id,
            "user",
            f"message {index} " + ("x" * 1500),
        )
    await orch.conversations.add_memory(
        "project", "duplicate memory content " + "y" * 3000, project_id=project.id, key="a"
    )
    await orch.conversations.add_memory(
        "project", "duplicate memory content " + "y" * 3000, project_id=project.id, key="b"
    )
    bundle = await orch.context_engine.build(
        role="supervisor",
        project=project,
        conversation_id=conversation.id,
        query="message",
    )
    profile = PROFILES["supervisor"]
    assert len(bundle.project_context) <= profile.project_chars
    assert len(bundle.conversation_block) <= profile.conversation_chars
    assert len(bundle.memory_block) <= profile.memory_chars
    assert bundle.metrics["total_chars"] <= profile.total_chars
    assert bundle.memory_block.count("duplicate memory content") <= 1
    assert bundle.fingerprint


@pytest.mark.asyncio
async def test_context_snapshot_fingerprint_changes_with_project_state(
    orchestrator, project
) -> None:
    orch, _supervisor, _workers, _notifier, _projects, _tasks = orchestrator
    conversation = await orch.conversations.get_or_create_conversation(424242, project.id)
    first = await orch.context_engine.build(
        role="supervisor",
        project=project,
        conversation_id=conversation.id,
        query="status",
    )
    updated = await orch.projects.update_instructions(project.id, instructions="new instructions")
    second = await orch.context_engine.build(
        role="supervisor",
        project=updated,
        conversation_id=conversation.id,
        query="status",
    )
    assert first.fingerprint != second.fingerprint
    assert "new instructions" in second.project_context


@pytest.mark.asyncio
async def test_context_engine_role_profiles_differ(orchestrator, project) -> None:
    orch, _supervisor, _workers, _notifier, _projects, _tasks = orchestrator
    conversation = await orch.conversations.get_or_create_conversation(424242, project.id)
    supervisor = await orch.context_engine.build(
        role="supervisor", project=project, conversation_id=conversation.id, query="status"
    )
    planner = await orch.context_engine.build(
        role="planner", project=project, conversation_id=conversation.id, query="status"
    )
    assert supervisor.metrics["total_chars"] <= PROFILES["supervisor"].total_chars
    assert planner.metrics["total_chars"] <= PROFILES["planner"].total_chars
