from __future__ import annotations

import pytest

from ai_supervisor.core.evidence_manifest import build_manifest
from ai_supervisor.core.review_context import build_review_context
from ai_supervisor.models import CheckResult, Evidence, TaskSpec, WorkerResult


def _spec() -> TaskSpec:
    return TaskSpec(
        title="review me",
        goal="review a bounded implementation result",
        acceptance_criteria=["tests pass"],
        allowed_paths=["."],
    )


def _evidence(task_id: int, diff: str) -> Evidence:
    return Evidence(
        task_id=task_id,
        diff=diff,
        changed_files=["README.md"],
        checks=[
            CheckResult(
                name="test",
                command="pytest",
                exit_code=0,
                stdout_tail="SECRET-LOG-TAIL" * 1000,
            )
        ],
        worker=WorkerResult(
            session_id="s",
            final_response="worker report " * 1000,
            finish_reason="completed",
            return_code=0,
            stdout_tail="WORKER-STDOUT" * 1000,
            stderr_tail="WORKER-STDERR" * 1000,
        ),
    )


@pytest.mark.asyncio
async def test_review_context_is_compact_and_keeps_requirements(
    orchestrator, project, repo
) -> None:
    orch, _supervisor, _workers, _notifier, _projects, tasks = orchestrator
    conversation = await orch.conversations.get_or_create_conversation(424242, project.id)
    task = await tasks.create(project.id, conversation.id, "review me", max_rework=1)
    spec = _spec()
    evidence = _evidence(task.id, "diff --git a/README.md b/README.md\n+new line\n")
    manifest = await build_manifest(
        project=project, task=task, worktree=repo, evidence=evidence, spec=spec
    )
    bundle = build_review_context(
        project=project,
        spec=spec,
        evidence=evidence,
        manifest=manifest,
        worktree=repo,
        redactor=orch.redactor,
    )
    assert bundle.escalation_required is False
    assert "acceptance_criteria" in bundle.text
    assert "README.md" in bundle.text
    assert "SECRET-LOG-TAIL" not in bundle.text
    assert "WORKER-STDOUT" not in bundle.text
    assert "WORKER-STDERR" not in bundle.text
    assert bundle.metrics is not None and bundle.metrics["total_chars"] > 0


@pytest.mark.asyncio
async def test_review_context_escalates_when_diff_is_truncated(orchestrator, project, repo) -> None:
    orch, _supervisor, _workers, _notifier, _projects, tasks = orchestrator
    conversation = await orch.conversations.get_or_create_conversation(424242, project.id)
    task = await tasks.create(project.id, conversation.id, "large review", max_rework=1)
    spec = _spec()
    evidence = _evidence(task.id, "x" * 30_000)
    manifest = await build_manifest(
        project=project, task=task, worktree=repo, evidence=evidence, spec=spec
    )
    bundle = build_review_context(
        project=project,
        spec=spec,
        evidence=evidence,
        manifest=manifest,
        worktree=repo,
        redactor=orch.redactor,
        max_diff_chars=1000,
    )
    assert bundle.escalation_required is True
    assert "diff_truncated" in bundle.escalation_reason
