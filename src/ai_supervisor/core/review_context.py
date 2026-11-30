from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ai_supervisor.core.evidence_manifest import EvidenceManifest
from ai_supervisor.core.redaction import SecretRedactor
from ai_supervisor.models import Evidence, ProjectRecord, TaskSpec


@dataclass(frozen=True, slots=True)
class ReviewContextBundle:
    text: str
    escalation_required: bool = False
    escalation_reason: str = ""
    metrics: dict[str, int] | None = None


def build_review_context(
    *,
    project: ProjectRecord,
    spec: TaskSpec,
    evidence: Evidence,
    manifest: EvidenceManifest | None,
    worktree: Path | None,
    redactor: SecretRedactor,
    max_diff_chars: int = 24_000,
    max_worker_chars: int = 2_000,
    max_surrounding_chars: int = 8_000,
) -> ReviewContextBundle:
    """Build a compact reviewer payload; full evidence stays in SQLite/worktree."""
    escalation: list[str] = []
    if manifest is None:
        escalation.append("manifest_missing")
    if manifest is not None and manifest.unsafe_paths:
        escalation.append("unsafe_manifest_paths")
    diff = evidence.diff
    diff_truncated = len(diff) > max_diff_chars or evidence.diff_truncated
    if diff_truncated:
        diff = diff[:max_diff_chars]
        escalation.append("diff_truncated")
    worker_report = (evidence.worker.final_response or "")[:max_worker_chars]
    checks = [
        {
            "name": check.name,
            "passed": check.passed,
            "exit_code": check.exit_code,
            "timed_out": check.timed_out,
        }
        for check in evidence.checks
    ]
    surrounding: list[dict[str, str]] = []
    if worktree is not None:
        budget = max_surrounding_chars
        for raw in evidence.changed_files[:20]:
            path = (worktree / raw).resolve()
            try:
                path.relative_to(worktree.resolve())
            except ValueError:
                continue
            if path.name.startswith(".env") or path.suffix.lower() in {
                ".pem",
                ".key",
                ".p12",
                ".pfx",
            }:
                continue
            if not path.is_file():
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            snippet = redactor.redact(content[: min(4_000, budget)])
            surrounding.append({"path": raw, "snippet": snippet})
            budget -= len(snippet)
            if budget <= 0:
                break
    payload = {
        "task": {
            "id": evidence.task_id,
            "revision": manifest.request_revision if manifest else None,
            "title": spec.title,
            "goal": spec.goal,
            "task_type": spec.task_type.value,
            "acceptance_criteria": spec.acceptance_criteria,
            "constraints": spec.constraints,
            "allowed_paths": spec.allowed_paths,
        },
        "project": {"name": project.name, "base_branch": project.base_branch},
        "changed_files": evidence.changed_files[:100],
        "diff": diff,
        "diff_truncated": diff_truncated,
        "worker_report": worker_report,
        "checks": checks,
        "surrounding_code": surrounding,
        "manifest": {
            "fingerprint": manifest.manifest_hash if manifest else "",
            "head_sha": manifest.head_sha if manifest else evidence.head_commit,
            "request_revision": manifest.request_revision if manifest else None,
            "unsafe_paths": manifest.unsafe_paths if manifest else [],
            "format_version": manifest.format_version if manifest else None,
        },
        "escalation_required": bool(escalation),
        "escalation_reason": ", ".join(escalation),
    }
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return ReviewContextBundle(
        text=text,
        escalation_required=bool(escalation),
        escalation_reason=", ".join(escalation),
        metrics={
            "diff_chars": len(diff),
            "worker_chars": len(worker_report),
            "surrounding_chars": sum(len(item["snippet"]) for item in surrounding),
            "total_chars": len(text),
        },
    )
