from __future__ import annotations

import asyncio

import pytest

from ai_supervisor.core.interfaces import IncomingMessage
from ai_supervisor.models import SupervisorAction, SupervisorDecision
from ai_supervisor.providers.base import ProviderConnectionError


async def _drain(orch) -> None:
    await asyncio.sleep(0)
    for job in list(orch._jobs.values()):
        await job


def _instruction_mode(settings):
    settings.orchestration = settings.orchestration.model_copy(
        update={"mode": "instruction-driven"}
    )
    return settings


@pytest.mark.asyncio
async def test_instruction_chat_uses_one_supervisor_decision(
    orchestrator, project, settings
) -> None:
    orch, supervisor, _workers, notifier, _projects, tasks = orchestrator
    _instruction_mode(settings)
    supervisor.decision = SupervisorDecision(
        action=SupervisorAction.CHAT, response="Короткий ответ supervisor."
    )
    await orch.handle_incoming(
        IncomingMessage(chat_id=424242, user_id=424242, text="Что это значит?")
    )
    assert supervisor.decide_calls == 1
    assert supervisor.chat_calls == 0
    assert len(supervisor.plan_calls) == 0
    assert "Короткий ответ supervisor." in notifier.messages[-1][1]
    assert await tasks.active() == []
    row = await orch.tasks.db.fetchone("SELECT status FROM requests ORDER BY id DESC LIMIT 1")
    assert row is not None and row["status"] == "chat"


@pytest.mark.asyncio
async def test_instruction_task_skips_separate_classifier_and_planner(
    orchestrator, project, settings
) -> None:
    orch, supervisor, workers, _notifier, _projects, tasks = orchestrator
    _instruction_mode(settings)
    supervisor.decision = SupervisorDecision(
        action=SupervisorAction.TASK,
        task_spec=supervisor.plan_spec,
    )
    await orch.handle_incoming(
        IncomingMessage(chat_id=424242, user_id=424242, text="Добавь строку в README")
    )
    await _drain(orch)
    assert supervisor.decide_calls == 1
    assert len(supervisor.plan_calls) == 0
    task = await tasks.get(1)
    assert workers.calls == 1
    assert task.spec is not None
    assert task.spec.request_revision == task.request_revision


@pytest.mark.asyncio
async def test_instruction_deterministic_operation_has_no_extra_llm(orchestrator, settings) -> None:
    orch, supervisor, _workers, notifier, _projects, tasks = orchestrator
    _instruction_mode(settings)
    supervisor.decision = SupervisorDecision(
        action=SupervisorAction.DETERMINISTIC, operation="status"
    )
    await orch.handle_incoming(
        IncomingMessage(chat_id=424242, user_id=424242, text="Покажи статус")
    )
    assert supervisor.decide_calls == 1
    assert "AI Supervisor" in notifier.messages[-1][1]
    assert await tasks.active() == []


@pytest.mark.asyncio
async def test_instruction_provider_failure_does_not_fallback_to_legacy(
    orchestrator, settings
) -> None:
    orch, supervisor, _workers, _notifier, _projects, _tasks = orchestrator
    _instruction_mode(settings)

    async def fail(**kwargs):
        raise ProviderConnectionError("offline")

    async def fail_and_count(**kwargs):
        supervisor.decide_calls += 1
        raise ProviderConnectionError("offline")

    supervisor.decide = fail_and_count  # type: ignore[method-assign]
    await orch.handle_incoming(
        IncomingMessage(chat_id=424242, user_id=424242, text="Сделай задачу")
    )
    assert supervisor.decide_calls == 1
    assert len(supervisor.plan_calls) == 0
    row = await orch.tasks.db.fetchone("SELECT status FROM requests ORDER BY id DESC LIMIT 1")
    assert row is not None and row["status"] == "retryable"


@pytest.mark.asyncio
async def test_instruction_mode_uses_single_project_context_not_project_block(
    orchestrator, settings, monkeypatch
) -> None:
    orch, supervisor, _workers, _notifier, _projects, _tasks = orchestrator
    _instruction_mode(settings)
    seen: list[dict[str, object]] = []
    original = supervisor.decide

    async def capture(**kwargs):
        seen.append(dict(kwargs))
        return await original(**kwargs)

    supervisor.decide = capture  # type: ignore[method-assign]
    await orch.handle_incoming(
        IncomingMessage(chat_id=424242, user_id=424242, text="Ответь кратко")
    )
    assert seen
    assert "project_block" not in seen[0]
    assert "project_context" in seen[0]


@pytest.mark.asyncio
async def test_strategy_mode_remains_default_and_uses_classifier(orchestrator, settings) -> None:
    orch, supervisor, _workers, _notifier, _projects, _tasks = orchestrator
    assert settings.orchestration.mode == "strategy-driven"
    supervisor.intent = __import__("ai_supervisor.models", fromlist=["IntentKind"]).IntentKind.CHAT
    await orch.handle_incoming(IncomingMessage(chat_id=424242, user_id=424242, text="Обсудим идею"))
    assert supervisor.decide_calls == 0
    assert supervisor.chat_calls == 1


def test_invalid_supervisor_decision_is_rejected() -> None:
    with pytest.raises(ValueError):
        SupervisorDecision(action=SupervisorAction.TASK)
    with pytest.raises(ValueError):
        SupervisorDecision(action=SupervisorAction.CHAT, response="")


@pytest.mark.asyncio
async def test_instruction_clarification_creates_no_task(orchestrator, settings) -> None:
    orch, supervisor, _workers, notifier, _projects, tasks = orchestrator
    _instruction_mode(settings)
    supervisor.decision = SupervisorDecision(
        action=SupervisorAction.CLARIFICATION,
        clarification="Уточните проект и ожидаемый результат.",
    )
    await orch.handle_incoming(IncomingMessage(chat_id=424242, user_id=424242, text="Сделай лучше"))
    assert await tasks.active() == []
    assert "Уточните" in notifier.messages[-1][1]
    row = await orch.tasks.db.fetchone("SELECT status FROM requests ORDER BY id DESC LIMIT 1")
    assert row is not None and row["status"] == "clarification"


@pytest.mark.asyncio
async def test_instruction_critical_contract_is_blocked_before_worker(
    orchestrator, settings
) -> None:
    from ai_supervisor.models import RiskLevel, TaskSpec

    orch, supervisor, workers, _notifier, _projects, tasks = orchestrator
    _instruction_mode(settings)
    critical = TaskSpec(
        title="privileged",
        goal="attempt privileged work",
        acceptance_criteria=["blocked"],
        required_permissions=[RiskLevel.CRITICAL],
    )
    supervisor.decision = SupervisorDecision(action=SupervisorAction.TASK, task_spec=critical)
    await orch.handle_incoming(
        IncomingMessage(chat_id=424242, user_id=424242, text="Сделай привилегированную задачу")
    )
    await _drain(orch)
    task = await tasks.get(1)
    assert (
        task.status
        is __import__("ai_supervisor.models", fromlist=["TaskStatus"]).TaskStatus.BLOCKED
    )
    assert workers.calls == 0


@pytest.mark.asyncio
async def test_instruction_mode_can_roll_back_to_strategy(orchestrator, settings) -> None:
    orch, supervisor, _workers, _notifier, _projects, _tasks = orchestrator
    settings.orchestration = settings.orchestration.model_copy(
        update={"mode": "instruction-driven"}
    )
    await orch.handle_incoming(
        IncomingMessage(chat_id=424242, user_id=424242, text="Покажи статус")
    )
    assert supervisor.decide_calls == 1
    settings.orchestration = settings.orchestration.model_copy(update={"mode": "strategy-driven"})
    supervisor.intent = __import__("ai_supervisor.models", fromlist=["IntentKind"]).IntentKind.CHAT
    before = supervisor.decide_calls
    await orch.handle_incoming(IncomingMessage(chat_id=424242, user_id=424242, text="Обсудим идею"))
    assert supervisor.decide_calls == before
    assert supervisor.chat_calls == 1


def test_instruction_prompt_is_versioned_and_loaded() -> None:
    from ai_supervisor.agents.prompts import PromptRegistry
    from ai_supervisor.agents.supervisor import PROMPTS_DIR

    registry = PromptRegistry(PROMPTS_DIR)
    assert registry.version == "2.7.0"
    assert "Adaptive Complexity" in registry.get("instructions").text
    assert "submit_decision" not in registry.get("instructions").text


def test_orchestration_mode_default_and_validation(settings) -> None:
    assert settings.orchestration.mode in {"strategy-driven", "instruction-driven"}
    assert settings.orchestration.mode == "strategy-driven"


@pytest.mark.asyncio
async def test_instruction_context_request_is_bounded(orchestrator, settings) -> None:
    orch, supervisor, _workers, _notifier, _projects, _tasks = orchestrator
    _instruction_mode(settings)
    calls = {"n": 0}

    async def decide_with_context(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return (
                SupervisorDecision(
                    action=SupervisorAction.CONTEXT_REQUEST,
                    context_query="README",
                ),
                __import__("ai_supervisor.models", fromlist=["TokenUsage"]).TokenUsage(
                    input_tokens=1, output_tokens=1, requests=1
                ),
            )
        return (
            SupervisorDecision(action=SupervisorAction.CHAT, response="Ответ после контекста."),
            __import__("ai_supervisor.models", fromlist=["TokenUsage"]).TokenUsage(
                input_tokens=1, output_tokens=1, requests=1
            ),
        )

    supervisor.decide = decide_with_context  # type: ignore[method-assign]
    await orch.handle_incoming(
        IncomingMessage(chat_id=424242, user_id=424242, text="Что в README?")
    )
    assert calls["n"] == 2


@pytest.mark.asyncio
async def test_instruction_repeated_context_request_is_rejected(orchestrator, settings) -> None:
    orch, supervisor, _workers, _notifier, _projects, _tasks = orchestrator
    _instruction_mode(settings)

    async def repeat_context(**kwargs):
        return (
            SupervisorDecision(action=SupervisorAction.CONTEXT_REQUEST, context_query="again"),
            __import__("ai_supervisor.models", fromlist=["TokenUsage"]).TokenUsage(
                input_tokens=1, output_tokens=1, requests=1
            ),
        )

    supervisor.decide = repeat_context  # type: ignore[method-assign]
    await orch.handle_incoming(
        IncomingMessage(chat_id=424242, user_id=424242, text="Нужен контекст")
    )
    row = await orch.tasks.db.fetchone("SELECT status FROM requests ORDER BY id DESC LIMIT 1")
    assert row is not None and row["status"] == "failed"
