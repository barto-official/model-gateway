"""Tests for rebuilding the model catalog."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from tests.doubles.catalog import FakeFactsSource, FakeModelIdLister, InMemoryRegistryStore

from model_gateway.application.catalog import ModelFacts, RefreshModelRegistry, RefreshResult
from model_gateway.application.registry import (
    ModelCapabilities,
    ModelRegistry,
    ModelRegistryDocument,
    RegistryModelEntry,
    RegistryProvider,
)
from model_gateway.application.registry_holder import RegistryHolder
from model_gateway.domain.errors import GatewayError, InvalidRequestError, UpstreamError

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
TEXT = ModelFacts(text_model=True)


def _entry(model_id: str, **overrides: object) -> RegistryModelEntry:
    fields: dict[str, object] = {
        "id": model_id,
        "provider": RegistryProvider.OPENAI,
        "upstream_model": model_id,
        "display_name": model_id,
        "capabilities": ModelCapabilities(
            text_generation=True,
            multi_turn_conversation=True,
            system_instructions=True,
            streaming=True,
        ),
    }
    fields.update(overrides)
    return RegistryModelEntry.model_validate(fields)


def _holder(*entries: RegistryModelEntry) -> RegistryHolder:
    return RegistryHolder(ModelRegistry(ModelRegistryDocument(models=list(entries))))


def _refresh(
    holder: RegistryHolder,
    store: InMemoryRegistryStore,
    *,
    ids: set[str],
    facts: dict[str, ModelFacts],
    lister: FakeModelIdLister | None = None,
    source_error: GatewayError | None = None,
) -> RefreshModelRegistry:
    return RefreshModelRegistry(
        provider=RegistryProvider.OPENAI,
        model_ids=lister if lister is not None else FakeModelIdLister(ids),
        litellm=FakeFactsSource("litellm", facts, error=source_error),
        models_dev=FakeFactsSource("models_dev", facts),
        store=store,
        holder=holder,
        clock=lambda: NOW,
    )


def test_refresh_saves_activates_and_summarizes() -> None:
    """The new catalog is saved, served, and compared with the previous one."""
    holder = _holder(_entry("kept"), _entry("changed", display_name="Old name"), _entry("gone"))
    store = InMemoryRegistryStore()
    refresh = _refresh(
        holder,
        store,
        ids={"kept", "changed", "new"},
        facts=dict.fromkeys(("kept", "changed", "new"), TEXT),
    )

    result = asyncio.run(refresh.execute())

    assert result == RefreshResult(
        refreshed_at=NOW, total=3, added=("new",), removed=("gone",), updated=("changed",)
    )
    assert store.document is not None
    assert store.document.refreshed_at == NOW
    assert [entry.id for entry in holder.current.entries()] == ["changed", "kept", "new"]


def test_refresh_without_api_key_is_not_configured() -> None:
    """Without credentials the refresh stops before downloading anything."""
    holder = _holder(_entry("kept"))
    source = FakeFactsSource("litellm")
    refresh = RefreshModelRegistry(
        provider=RegistryProvider.OPENAI,
        model_ids=None,
        litellm=source,
        models_dev=FakeFactsSource("models_dev"),
        store=InMemoryRegistryStore(),
        holder=holder,
    )

    with pytest.raises(InvalidRequestError) as caught:
        asyncio.run(refresh.execute())

    assert caught.value.code == "provider_not_configured"
    assert source.calls == 0


def _failing_refreshes() -> list[tuple[str, FakeModelIdLister, GatewayError | None, str]]:
    source_down = UpstreamError("down", code="catalog_source_unavailable")
    bad_key = UpstreamError("bad key", code="upstream_auth")
    return [
        ("source-down", FakeModelIdLister({"new"}), source_down, "catalog_source_unavailable"),
        ("openai-rejects-key", FakeModelIdLister(error=bad_key), None, "upstream_auth"),
        ("nothing-qualifies", FakeModelIdLister(set()), None, "catalog_empty"),
    ]


@pytest.mark.parametrize(
    ("lister", "source_error", "code"),
    [case[1:] for case in _failing_refreshes()],
    ids=[case[0] for case in _failing_refreshes()],
)
def test_failed_refresh_keeps_current_catalog(
    lister: FakeModelIdLister, source_error: GatewayError | None, code: str
) -> None:
    """On any failure, nothing is saved and the current catalog keeps serving."""
    holder = _holder(_entry("kept"))
    before = holder.current
    store = InMemoryRegistryStore()
    refresh = _refresh(
        holder, store, ids=set(), facts={"new": TEXT}, lister=lister, source_error=source_error
    )

    with pytest.raises(GatewayError) as caught:
        asyncio.run(refresh.execute())

    assert caught.value.code == code
    assert store.saves == 0
    assert holder.current is before


def test_failed_save_keeps_current_catalog() -> None:
    """If the file cannot be written, the in-memory catalog is not replaced either."""
    holder = _holder(_entry("kept"))
    before = holder.current
    store = InMemoryRegistryStore(save_error=OSError("read-only file system"))
    refresh = _refresh(holder, store, ids={"new"}, facts={"new": TEXT})

    with pytest.raises(OSError, match="read-only"):
        asyncio.run(refresh.execute())

    assert holder.current is before
