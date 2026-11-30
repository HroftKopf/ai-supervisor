from __future__ import annotations

import pytest

from ai_supervisor.config import ModelPrice
from ai_supervisor.core.usage import UsageService
from ai_supervisor.models import TokenUsage


@pytest.mark.asyncio
async def test_usage_records_derived_cache_attempts_mode_and_cost_status(
    database, settings
) -> None:
    service = UsageService(database, settings)
    await service.record(
        provider="kimi",
        model="k3.1-pro",
        usage=TokenUsage(
            input_tokens=100,
            output_tokens=20,
            cached_tokens=40,
            cache_write_tokens=10,
            reasoning_tokens=5,
            requests=1,
            provider_attempts=2,
            retry_attempts=1,
        ),
        role="planner",
        stage_id=7,
        orchestration_mode="instruction-driven",
        usage_source="provider_reported",
    )
    row = await database.fetchone("SELECT * FROM usage_events ORDER BY id DESC LIMIT 1")
    assert row is not None
    assert row["uncached_input_tokens"] == 50
    assert row["provider_attempts"] == 2
    assert row["retry_attempts"] == 1
    assert row["usage_source"] == "provider_reported"
    assert row["cost"] is None
    assert row["cost_status"] == "unavailable"
    assert row["orchestration_mode"] == "instruction-driven"
    assert row["role"] == "planner"
    assert row["stage_id"] == 7


@pytest.mark.asyncio
async def test_configured_price_marks_cost_estimated_and_mode_totals(database, settings) -> None:
    settings.usage.prices = {
        "kimi/k3.1-pro": ModelPrice(input_per_mtok=10, output_per_mtok=30, currency="USD")
    }
    service = UsageService(database, settings)
    await service.record(
        provider="kimi",
        model="k3.1-pro",
        usage=TokenUsage(input_tokens=1000, output_tokens=100, requests=1),
        orchestration_mode="instruction-driven",
    )
    row = await database.fetchone(
        "SELECT cost, cost_status FROM usage_events ORDER BY id DESC LIMIT 1"
    )
    assert row is not None and row["cost_status"] == "estimated" and row["cost"] > 0
    modes = await service.by_orchestration_mode()
    assert modes["instruction-driven"].total_tokens == 1100


@pytest.mark.asyncio
async def test_historical_rows_are_unknown_mode_and_attempts(database, settings) -> None:
    await database.execute(
        "INSERT INTO usage_events(provider, model, input_tokens, output_tokens, requests, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("kimi", "old", 10, 5, 1, "2026-01-01T00:00:00+00:00"),
    )
    service = UsageService(database, settings)
    modes = await service.by_orchestration_mode()
    assert modes["unknown"].total_tokens == 15


def test_token_usage_merges_retry_attempts() -> None:
    merged = TokenUsage(provider_attempts=1).merge(
        TokenUsage(provider_attempts=1, retry_attempts=1)
    )
    assert merged.provider_attempts == 2
    assert merged.retry_attempts == 1
