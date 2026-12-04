"""Ports for reading model metadata from outside the gateway."""

from __future__ import annotations

from typing import Protocol

from model_gateway.application.catalog.facts import ModelFacts
from model_gateway.application.registry import RegistryProvider


class ModelFactsSource(Protocol):
    """A public catalog that describes many models (for example LiteLLM or models.dev)."""

    @property
    def name(self) -> str:
        """Stable source identifier for reports and logs."""
        ...

    async def fetch(self, provider: RegistryProvider) -> dict[str, ModelFacts]:
        """Return what the source says about each of ``provider``'s models.

        Args:
            provider: Gateway provider whose models to return.

        Returns:
            Facts keyed by the provider's own model id (the id sent to its API).

        Raises:
            UpstreamError: With code ``catalog_source_unavailable`` when the source cannot
                be downloaded or does not have the expected shape.
        """
        ...


class ModelIdLister(Protocol):
    """Asks a provider which models the configured credentials can use."""

    async def list_model_ids(self) -> set[str]:
        """Return the provider's model ids available to this gateway.

        Returns:
            Provider model ids.

        Raises:
            GatewayError: When the provider call fails.
        """
        ...
