from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from ai_supervisor.models import (
    StageExecutor,
    StageOperation,
    StageSpec,
    StageStatus,
    TaskSpec,
    TaskStatus,
    TaskType,
)


def _spec(*, with_validation: bool, with_publish: bool = True) -> TaskSpec:
    stages = (
        [
            StageSpec(
                id="validate",
                operation=StageOperation.VALIDATE,
                goal="run deterministic validation",
                executor=StageExecutor.VALIDATOR,
                acceptance_criteria=["valid"],
            )
        ]
        if with_validation
        else []
    )
    if with_publish:
        stages.append(
            StageSpec(
                id="publish",
                operation=StageOperation.PUBLISH,
                goal="publish the verified branch",
                executor=StageExecutor.GIT,
                acceptance_criteria=["remote sha"],
                merge=False,
            )
        )
    return TaskSpec(
        title="publish safety",
        goal="publish only validated immutable content",
        task_type=TaskType.COMPOSITE,
        acceptance_criteria=["validated"],
        stages=stages,
    )


async def _task_with_spec(orchestrator, project, spec):
    orch, _supervisor, _workers, _notifier, _projects, tasks = orchestrator
    conversation = await orch.conversations.get_or_create_conversation(424242, project.id)
    task = await tasks.create(project.id, conversation.id, "publish safety", max_rework=1)
    task = await tasks.save_spec(task.id, spec)
    task = await tasks.transition(task.id, TaskStatus.PLANNING)
    task = await tasks.transition(task.id, TaskStatus.QUEUED)
    return orch, tasks, task


@pytest.mark.asyncio
async def test_publish_without_validation_stage_is_blocked(orchestrator, project) -> None:
    orch, _tasks, task = await _task_with_spec(orchestrator, project, _spec(with_validation=False))
    await orch.stages.ensure(task.id, _spec(with_validation=False).stages)
    publish = next(
        stage
        for stage in await orch.stages.list(task.id)
        if stage.operation is StageOperation.PUBLISH
    )
    reason = await orch._publication_guard(task, project, publish, Path(project.path))
    assert reason is not None and "validation" in reason


@pytest.mark.asyncio
async def test_publish_branch_sha_change_after_validation_is_blocked(orchestrator, project) -> None:
    spec = _spec(with_validation=True)
    orch, tasks, task = await _task_with_spec(orchestrator, project, spec)
    prepared = await orch.workspace.prepare(task, project)
    head = (
        await __import__("ai_supervisor.core.git_utils", fromlist=["git_output"]).git_output(
            Path(prepared["worktree_path"]), "rev-parse", "HEAD"
        )
    ).strip()
    task = await tasks.update_fields(
        task.id,
        worktree_path=prepared["worktree_path"],
        branch=prepared["branch"],
        base_ref=prepared["base_ref"],
        base_commit=prepared["base_commit"],
        head_commit=head,
    )
    await orch.stages.ensure(task.id, spec.stages)
    stages = await orch.stages.list(task.id)
    validate = next(stage for stage in stages if stage.operation is StageOperation.VALIDATE)
    await orch.stages.update(
        validate.id,
        status=StageStatus.COMPLETED,
        result_json=__import__("json").dumps({"head_commit": head}),
    )
    publish = next(stage for stage in stages if stage.operation is StageOperation.PUBLISH)
    worktree = Path(prepared["worktree_path"])
    (worktree / "README.md").write_text("branch moved\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(worktree), "add", "README.md"], check=True)
    subprocess.run(
        ["git", "-C", str(worktree), "commit", "-m", "move branch"],
        check=True,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "test",
            "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "test",
            "GIT_COMMITTER_EMAIL": "test@example.invalid",
        },
    )
    reason = await orch._publication_guard(await tasks.get(task.id), project, publish, worktree)
    assert reason is not None and "SHA" in reason


@pytest.mark.asyncio
async def test_approval_payload_sha_mismatch_is_blocked(orchestrator, project) -> None:
    orch, tasks, task = await _task_with_spec(orchestrator, project, _spec(with_validation=True))
    await orch.stages.ensure(task.id, _spec(with_validation=True).stages)
    stages = await orch.stages.list(task.id)
    validate = next(stage for stage in stages if stage.operation is StageOperation.VALIDATE)
    publish = next(stage for stage in stages if stage.operation is StageOperation.PUBLISH)
    await orch.stages.update(
        validate.id,
        status=StageStatus.COMPLETED,
        result_json=__import__("json").dumps({"head_commit": "a"}),
    )
    payload = {"commit": "different", "branch": "main", "remote": "origin", "remote_url": ""}
    reason = await orch._stage_binding_error(await tasks.get(task.id), project, publish, payload)
    assert reason is not None and "коммит" in reason


@pytest.mark.asyncio
async def test_already_pushed_remote_sha_is_recovered_without_push(
    orchestrator, project, tmp_path: Path
) -> None:
    import subprocess

    from ai_supervisor.core import orchestrator as orchestrator_module

    orch, tasks, task = await _task_with_spec(orchestrator, project, _spec(with_validation=True))
    prepared = await orch.workspace.prepare(task, project)
    worktree = Path(prepared["worktree_path"])
    (worktree / "published.txt").write_text("published\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(worktree), "add", "published.txt"], check=True)
    subprocess.run(
        ["git", "-C", str(worktree), "commit", "-m", "publish me"],
        check=True,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "test",
            "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "test",
            "GIT_COMMITTER_EMAIL": "test@example.invalid",
        },
    )
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    subprocess.run(
        ["git", "-C", str(project.path), "remote", "add", "origin", str(remote)], check=True
    )
    subprocess.run(["git", "-C", str(worktree), "push", "origin", prepared["branch"]], check=True)
    head = subprocess.check_output(
        ["git", "-C", str(worktree), "rev-parse", "HEAD"], text=True
    ).strip()
    task = await tasks.update_fields(
        task.id,
        worktree_path=str(worktree),
        branch=prepared["branch"],
        base_ref=prepared["base_ref"],
        base_commit=prepared["base_commit"],
        head_commit=head,
    )
    spec = _spec(with_validation=True)
    await orch.stages.ensure(task.id, spec.stages)
    publish_spec = next(s for s in spec.stages if s.operation is StageOperation.PUBLISH)
    publish_spec = publish_spec.model_copy(update={"branch": prepared["branch"], "merge": False})
    await orch.stages.ensure(task.id, [publish_spec])
    stage = next(
        s for s in await orch.stages.list(task.id) if s.operation is StageOperation.PUBLISH
    )

    async def forbidden_push(*args, **kwargs):
        raise AssertionError("already published branch must not be pushed again")

    monkeypatch = __import__("pytest").MonkeyPatch()
    monkeypatch.setattr(orchestrator_module, "push_branch", forbidden_push)
    monkeypatch.setattr(orch, "_publication_guard", _allow)
    try:
        result = await orch._stage_publish(await tasks.get(task.id), project, stage)
    finally:
        monkeypatch.undo()
    assert result["already_published"] is True


async def _allow(*args, **kwargs):
    return None
