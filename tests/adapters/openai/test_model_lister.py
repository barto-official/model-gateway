"""Tests for listing OpenAI models available to the API key."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

import httpx2
import pytest
from pydantic import SecretStr

from model_gateway.adapters.outbound.config.settings import OpenAISettings
from model_gateway.adapters.outbound.openai import OpenAIModelLister, create_openai_client
from model_gateway.domain.errors import InvalidRequestError, UpstreamError


def _lister(handler: Callable[[httpx2.Request], httpx2.Response]) -> OpenAIModelLister:
    http_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    settings = OpenAISettings(api_key=SecretStr("sk-test-key"))
    return OpenAIModelLister(create_openai_client(settings, http_client=http_client))


def _model(model_id: str) -> dict[str, object]:
    return {"id": model_id, "object": "model", "created": 1, "owned_by": "openai"}


def test_lists_model_ids() -> None:
    """The Models API response becomes a set of ids."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "GET"
        assert request.url.path.endswith("/v1/models")
        return httpx2.Response(
            200, json={"object": "list", "data": [_model("gpt-5.4"), _model("gpt-5.4-mini")]}
        )

    ids = asyncio.run(_lister(handler).list_model_ids())

    assert ids == {"gpt-5.4", "gpt-5.4-mini"}


def test_rejected_key_is_gateway_error() -> None:
    """A 401 from OpenAI becomes the same gateway error generation uses."""

    def handler(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(401, json={"error": {"message": "Incorrect API key provided"}})

    with pytest.raises(UpstreamError) as caught:
        asyncio.run(_lister(handler).list_model_ids())

    assert caught.value.code == "upstream_auth"


def test_client_requires_api_key() -> None:
    """Building the shared client without a key fails with provider_not_configured."""
    with pytest.raises(InvalidRequestError) as caught:
        create_openai_client(OpenAISettings())

    assert caught.value.code == "provider_not_configured"
