"""Model catalog administration routes."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from model_gateway.application.catalog.refresh import RefreshResult
from model_gateway.application.runtime import GatewayRuntime

router = APIRouter(tags=["registry"])


class RefreshResponseBody(BaseModel):
    """POST /v1/registry/refresh response body."""

    model_config = ConfigDict(extra="forbid")

    refreshed_at: datetime
    total: int
    added: list[str]
    removed: list[str]
    updated: list[str]

    @classmethod
    def from_result(cls, result: RefreshResult) -> RefreshResponseBody:
        """Build the response body from a refresh result.

        Returns:
            JSON-serializable summary.
        """
        return cls(
            refreshed_at=result.refreshed_at,
            total=result.total,
            added=list(result.added),
            removed=list(result.removed),
            updated=list(result.updated),
        )


@router.post("/v1/registry/refresh", response_model=RefreshResponseBody)
async def refresh_registry(request: Request) -> RefreshResponseBody:
    """Rebuild the model catalog from OpenAI, LiteLLM and models.dev, and start serving it.

    The new catalog is saved to the configured file and used by the next request.

    Returns:
        How many models the catalog now has, and which were added, removed or updated.
    """
    runtime: GatewayRuntime = request.app.state.runtime
    result = await runtime.refresh_registry.execute()
    return RefreshResponseBody.from_result(result)
