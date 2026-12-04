"""Process-wide application objects shared by entrypoints."""

from __future__ import annotations

from dataclasses import dataclass

from model_gateway.application.backend_registry import InferenceBackendRegistry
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
    """

    registry_holder: RegistryHolder
    inference_backends: InferenceBackendRegistry
    generate_via_registry: GenerateViaRegistryUseCase
