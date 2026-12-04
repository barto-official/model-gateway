"""Rebuild the model catalog from the provider and the public catalog sources."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from model_gateway.application.catalog.field_policy import build_catalog_entries
from model_gateway.application.catalog.ports import ModelFactsSource, ModelIdLister
from model_gateway.application.registry import (
    ModelRegistry,
    ModelRegistryDocument,
    RegistryProvider,
)
from model_gateway.application.registry_holder import RegistryHolder
from model_gateway.application.registry_store import RegistryStore
from model_gateway.domain.errors import InvalidRequestError, UpstreamError


@dataclass(frozen=True, slots=True)
class RefreshResult:
    """What a catalog refresh changed.

    Attributes:
        refreshed_at: When the new catalog was built.
        total: Number of models in the new catalog.
        added: Model ids that are new.
        removed: Model ids that were dropped.
        updated: Model ids whose entry changed.
    """

    refreshed_at: datetime
    total: int
    added: tuple[str, ...]
    removed: tuple[str, ...]
    updated: tuple[str, ...]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class RefreshModelRegistry:
    """Replace the catalog with the provider's servable models, described by the sources.

    Steps: ask the provider which models the API key can use, download both catalog
    sources, keep the servable models (see ``field_policy``), save the new catalog, then
    make it the one requests use. When any step fails, or no model qualifies, the current
    catalog and its file are left unchanged. Concurrent refreshes run one after another.
    """

    def __init__(
        self,
        *,
        provider: RegistryProvider,
        model_ids: ModelIdLister | None,
        litellm: ModelFactsSource,
        models_dev: ModelFactsSource,
        store: RegistryStore,
        holder: RegistryHolder,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        """Initialize the use case.

        Args:
            provider: Provider whose models make up the catalog.
            model_ids: Lists the provider's available models; ``None`` when the provider
                has no credentials configured.
            litellm: LiteLLM catalog source.
            models_dev: models.dev catalog source.
            store: Where the catalog is saved.
            holder: Holder whose catalog is replaced.
            clock: Returns the current time (tests).
        """
        self._provider = provider
        self._model_ids = model_ids
        self._litellm = litellm
        self._models_dev = models_dev
        self._store = store
        self._holder = holder
        self._clock = clock
        self._lock = asyncio.Lock()

    async def execute(self) -> RefreshResult:
        """Rebuild, save and activate the catalog.

        Returns:
            A summary of what changed.

        Raises:
            InvalidRequestError: With code ``provider_not_configured`` when the provider has
                no credentials, so its available models cannot be listed.
            UpstreamError: With code ``catalog_empty`` when no model qualifies. Failures
                from the provider or the sources propagate unchanged.
        """
        if self._model_ids is None:
            msg = (
                f"The {self._provider.value} API key is not configured; "
                "the catalog refresh needs it to list the available models."
            )
            raise InvalidRequestError(msg, code="provider_not_configured")

        async with self._lock:
            available = await self._model_ids.list_model_ids()
            litellm, models_dev = await asyncio.gather(
                self._litellm.fetch(self._provider),
                self._models_dev.fetch(self._provider),
            )
            entries = build_catalog_entries(self._provider, available, litellm, models_dev)
            if not entries:
                msg = "No available model is described by both catalog sources; catalog kept."
                raise UpstreamError(msg, code="catalog_empty")

            refreshed_at = self._clock()
            document = ModelRegistryDocument(refreshed_at=refreshed_at, models=entries)
            await asyncio.to_thread(self._store.save, document)
            previous = self._holder.current
            self._holder.replace(ModelRegistry(document))

        return _summarize(previous, document, refreshed_at)


def _summarize(
    previous: ModelRegistry, document: ModelRegistryDocument, refreshed_at: datetime
) -> RefreshResult:
    old = {entry.id: entry for entry in previous.entries()}
    new = {entry.id: entry for entry in document.models}
    return RefreshResult(
        refreshed_at=refreshed_at,
        total=len(new),
        added=tuple(sorted(new.keys() - old.keys())),
        removed=tuple(sorted(old.keys() - new.keys())),
        updated=tuple(sorted(i for i in new.keys() & old.keys() if new[i] != old[i])),
    )
