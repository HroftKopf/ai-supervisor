from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai_supervisor.config import Settings
from ai_supervisor.core.context import ProjectContextBuilder
from ai_supervisor.memory.conversations import ConversationService
from ai_supervisor.models import ProjectRecord


@dataclass(frozen=True, slots=True)
class ContextProfile:
    role: str
    project_chars: int
    conversation_chars: int
    memory_chars: int
    total_chars: int
    include_project_files: bool


PROFILES: dict[str, ContextProfile] = {
    "supervisor": ContextProfile("supervisor", 12_000, 12_000, 4_000, 22_000, False),
    "planner": ContextProfile("planner", 20_000, 12_000, 6_000, 32_000, True),
    "reviewer": ContextProfile("reviewer", 12_000, 4_000, 2_000, 16_000, True),
    "chat": ContextProfile("chat", 8_000, 16_000, 4_000, 22_000, False),
}


@dataclass(frozen=True, slots=True)
class ContextBundle:
    role: str
    project_context: str
    conversation_block: str
    memory_block: str
    summary: str | None
    metrics: dict[str, int] = field(default_factory=dict)
    fingerprint: str = ""


class ContextEngine:
    """Central, deterministic role context builder with aggregate budgets."""

    def __init__(
        self,
        settings: Settings,
        project_builder: ProjectContextBuilder,
        conversations: ConversationService,
    ) -> None:
        self.settings = settings
        self.project_builder = project_builder
        self.conversations = conversations

    async def build(
        self,
        *,
        role: str,
        project: ProjectRecord,
        conversation_id: int,
        query: str,
        root: Path | None = None,
    ) -> ContextBundle:
        profile = PROFILES.get(role, PROFILES["planner"])
        summary, messages = await self.conversations.build_context(conversation_id)
        conversation = self._bounded_messages(messages, profile.conversation_chars)
        memory = await self.conversations.memory_context(
            project_id=project.id,
            conversation_id=conversation_id,
            query=query,
        )
        memory = self._bounded_memory(memory, profile.memory_chars)
        project_context = await self.project_builder.build(
            project,
            include_files=profile.include_project_files,
            goal=query,
            root=root,
        )
        project_context = project_context[: profile.project_chars]
        # Keep task/project context first; trim conversation and memory if the
        # aggregate profile budget is exceeded.
        remaining = max(0, profile.total_chars - len(project_context))
        if len(conversation) > remaining:
            conversation = conversation[-remaining:] if remaining else ""
        remaining = max(0, remaining - len(conversation))
        if len(memory) > remaining:
            memory = memory[:remaining]
        payload = "\x00".join((str(project.path), project_context, conversation, memory))
        fingerprint = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return ContextBundle(
            role=role,
            project_context=project_context,
            conversation_block=conversation,
            memory_block=memory,
            summary=summary,
            metrics={
                "project_chars": len(project_context),
                "conversation_chars": len(conversation),
                "memory_chars": len(memory),
                "total_chars": len(project_context) + len(conversation) + len(memory),
            },
            fingerprint=fingerprint,
        )

    @staticmethod
    def _bounded_messages(messages: list[Any], max_chars: int) -> str:
        lines: list[str] = []
        used = 0
        seen: set[str] = set()
        for message in reversed(messages):
            content = str(getattr(message, "content", "") or "").strip()
            if not content:
                continue
            key = hashlib.sha256(content.encode("utf-8")).hexdigest()
            if key in seen:
                continue
            block = f"{getattr(message, 'role', 'unknown').upper()}: {content}"
            if used + len(block) + 2 > max_chars and lines:
                break
            seen.add(key)
            lines.append(block[:max_chars])
            used += len(block) + 2
        lines.reverse()
        return "\n\n".join(lines)[-max_chars:] if lines else ""

    @staticmethod
    def _bounded_memory(memory: str, max_chars: int) -> str:
        lines: list[str] = []
        seen: set[str] = set()
        used = 0
        for line in memory.splitlines():
            clean = line.strip()
            if not clean:
                continue
            key = hashlib.sha256(clean.encode("utf-8")).hexdigest()
            if key in seen:
                continue
            if used + len(clean) + 1 > max_chars and lines:
                break
            seen.add(key)
            lines.append(clean)
            used += len(clean) + 1
        return "\n".join(lines)[:max_chars]
