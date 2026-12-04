"""Model catalog HTTP routes."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from model_gateway.application.model_resolution import find_model
from model_gateway.application.registry import (
    ModelCapabilities,
    ModelLimits,
    ModelPricing,
    ModelRegistry,
    RegistryModelEntry,
)
from model_gateway.application.runtime import GatewayRuntime

router = APIRouter(tags=["models"])


class ModelBody(BaseModel):
    """One catalog model on the public API."""

    model_config = ConfigDict(extra="forbid")

    id: str
    provider: str
    upstream_model: str
    display_name: str | None = None
    description: str | None = None
    family: str | None = None
    knowledge_cutoff: str | None = None
    release_date: str | None = None
    capabilities: ModelCapabilities
    limits: ModelLimits
    pricing: ModelPricing | None = None

    @classmethod
    def from_entry(cls, entry: RegistryModelEntry) -> ModelBody:
        """Build the response body from a registry row.

        Returns:
            JSON-serializable model description.
        """
        return cls(
            id=entry.id,
            provider=entry.provider.value,
            upstream_model=entry.upstream_model,
            display_name=entry.display_name,
            description=entry.description,
            family=entry.family,
            knowledge_cutoff=entry.knowledge_cutoff,
            release_date=entry.release_date,
            capabilities=entry.capabilities,
            limits=entry.limits,
            pricing=entry.pricing,
        )


class ModelListBody(BaseModel):
    """GET /v1/models response body."""

    model_config = ConfigDict(extra="forbid")

    data: list[ModelBody]


def _current_registry(request: Request) -> ModelRegistry:
    runtime: GatewayRuntime = request.app.state.runtime
    return runtime.registry_holder.current


@router.get("/v1/models", response_model=ModelListBody)
async def list_models(request: Request) -> ModelListBody:
    """List every model in the catalog, in catalog order.

    Returns:
        All catalog models.
    """
    entries = _current_registry(request).entries()
    return ModelListBody(data=[ModelBody.from_entry(entry) for entry in entries])


@router.get("/v1/models/{provider}/{model_id}", response_model=ModelBody)
async def get_model(provider: str, model_id: str, request: Request) -> ModelBody:
    """Describe one catalog model.

    Returns:
        The model's description, capabilities, limits and pricing.
    """
    entry = find_model(_current_registry(request), provider, model_id)
    return ModelBody.from_entry(entry)
