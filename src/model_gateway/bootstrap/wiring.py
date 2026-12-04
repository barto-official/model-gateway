"""Build the process runtime from settings."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import httpx

from model_gateway.adapters.outbound.catalog import LiteLLMSource, ModelsDevSource
from model_gateway.adapters.outbound.config import (
    GatewaySettings,
    JsonRegistryStore,
    load_model_registry,
)
from model_gateway.adapters.outbound.openai import OpenAIModelLister, create_openai_client
from model_gateway.application.backend_registry import InferenceBackendRegistry
from model_gateway.application.catalog.refresh import RefreshModelRegistry
from model_gateway.application.generate_via_registry import GenerateViaRegistryUseCase
from model_gateway.application.registry import ModelRegistry, RegistryProvider
from model_gateway.application.registry_holder import RegistryHolder
from model_gateway.application.runtime import GatewayRuntime
from model_gateway.bootstrap.inference import build_inference_backend_registry


def build_gateway_runtime(
    settings: GatewaySettings,
    *,
    model_registry: ModelRegistry | None = None,
    inference_backends: InferenceBackendRegistry | None = None,
) -> GatewayRuntime:
    """Construct the default runtime graph for a gateway process.

    One :class:`RegistryHolder` is shared by every reader of the catalog, so replacing the
    catalog later is seen by both the model endpoints and text generation.

    Args:
        settings: Validated gateway settings; ``settings.registry.path`` locates the catalog.
        model_registry: Optional catalog to use instead of reading the file (tests).
        inference_backends: Optional backend map override (tests).

    Returns:
        Wired catalog holder, backends, and use cases.
    """
    catalog = (
        model_registry
        if model_registry is not None
        else load_model_registry(settings.registry.path)
    )
    holder = RegistryHolder(catalog)
    backends = (
        inference_backends
        if inference_backends is not None
        else build_inference_backend_registry(settings)
    )
    refresh, closers = _build_catalog_refresh(settings, holder)
    return GatewayRuntime(
        registry_holder=holder,
        inference_backends=backends,
        generate_via_registry=GenerateViaRegistryUseCase(holder, backends),
        refresh_registry=refresh,
        closers=closers,
    )


def _build_catalog_refresh(
    settings: GatewaySettings, holder: RegistryHolder
) -> tuple[RefreshModelRegistry, tuple[Callable[[], Awaitable[None]], ...]]:
    """Wire the catalog refresh from settings.

    Returns:
        The refresh use case, and the clients it opened that must be closed on shutdown.
    """
    registry = settings.registry
    http_client = httpx.AsyncClient(
        timeout=registry.source_timeout_seconds,
        follow_redirects=True,
        verify=False,
    )
    closers: list[Callable[[], Awaitable[None]]] = [http_client.aclose]
    model_ids = None
    if settings.openai.api_key is not None:
        openai_client = create_openai_client(settings.openai)
        model_ids = OpenAIModelLister(openai_client)
        closers.append(openai_client.close)
    refresh = RefreshModelRegistry(
        provider=RegistryProvider.OPENAI,
        model_ids=model_ids,
        litellm=LiteLLMSource(http_client, registry.litellm_url),
        models_dev=ModelsDevSource(http_client, registry.models_dev_url),
        store=JsonRegistryStore(registry.path),
        holder=holder,
    )
    return refresh, tuple(closers)
