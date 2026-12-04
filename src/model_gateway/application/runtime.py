"""Process-wide application objects shared by entrypoints."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from model_gateway.application.backend_registry import InferenceBackendRegistry
from model_gateway.application.catalog.refresh import RefreshModelRegistry
from model_gateway.application.generate_via_registry import GenerateViaRegistryUseCase
from model_gateway.application.registry_holder import RegistryHolder


@dataclass(frozen=True, slots=True)
class GatewayRuntime:
    """Application objects one gateway process shares across requests.

    Built once by the composition root and handed to inbound adapters, which read from it
    instead of importing the composition root.

    Attributes:
        registry_holder: The model catalog currently in effect.
        inference_backends: Provider backends available to this process.
        generate_via_registry: Text generation against the current catalog.
        refresh_registry: Rebuilds the catalog from the provider and public sources.
        closers: Extra resources to release on shutdown (for example HTTP clients).
    """

    registry_holder: RegistryHolder
    inference_backends: InferenceBackendRegistry
    generate_via_registry: GenerateViaRegistryUseCase
    refresh_registry: RefreshModelRegistry
    closers: tuple[Callable[[], Awaitable[None]], ...] = ()

    async def aclose(self) -> None:
        """Release provider backends and the other resources this process opened."""
        await self.inference_backends.aclose_all()
        for close in self.closers:
            await close()
