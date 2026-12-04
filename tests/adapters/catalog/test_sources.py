"""Tests for the LiteLLM and models.dev catalog sources."""

from __future__ import annotations

import asyncio
from datetime import date
from pathlib import Path

import httpx
import pytest

from model_gateway.adapters.outbound.catalog import (
    LITELLM_URL,
    MODELS_DEV_URL,
    LiteLLMSource,
    ModelsDevSource,
)
from model_gateway.application.catalog import ModelFacts
from model_gateway.application.registry import RegistryProvider
from model_gateway.domain.errors import UpstreamError

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "catalog_sources"


def _client(body: bytes, status: int = 200) -> httpx.AsyncClient:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, content=body)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _fetch(source: LiteLLMSource | ModelsDevSource) -> dict[str, ModelFacts]:
    return asyncio.run(source.fetch(RegistryProvider.OPENAI))


def _litellm(body: bytes | None = None) -> dict[str, ModelFacts]:
    raw = body if body is not None else (FIXTURES / "litellm.json").read_bytes()
    return _fetch(LiteLLMSource(_client(raw)))


def _models_dev(body: bytes | None = None) -> dict[str, ModelFacts]:
    raw = body if body is not None else (FIXTURES / "models_dev.json").read_bytes()
    return _fetch(ModelsDevSource(_client(raw)))


def test_default_urls_point_to_public_files() -> None:
    """Without overrides, sources read the public catalog files."""
    assert LITELLM_URL.endswith("/model_prices_and_context_window.json")
    assert MODELS_DEV_URL == "https://models.dev/api.json"


def test_litellm_keeps_only_the_providers_api_ids() -> None:
    """Azure, image-size variants, other providers and the schema entry are skipped."""
    facts = _litellm()

    assert set(facts) == {
        "gpt-5.4-mini",
        "gpt-5-pro",
        "gpt-4o",
        "gpt-5.3-codex",
        "text-embedding-3-small",
        "gpt-image-1.5",
    }


def test_litellm_maps_a_current_chat_model() -> None:
    """Flags, limits and per-token prices become gateway facts in USD per million tokens."""
    facts = _litellm()["gpt-5.4-mini"]

    assert facts.text_model is True
    assert facts.deprecated is None
    assert facts.streaming is True
    assert facts.system_instructions is True
    assert facts.vision is True
    assert facts.batch is True
    assert facts.max_output_tokens == 128000
    assert (facts.input_price, facts.output_price, facts.cached_input_price) == (0.75, 4.5, 0.075)
    assert facts.display_name is None


def test_litellm_reports_lifecycle_and_real_false_values() -> None:
    """A shutdown date marks deprecation; explicit False flags are kept, not dropped."""
    facts = _litellm()

    assert facts["gpt-5-pro"].text_model is True  # mode "responses"
    assert facts["gpt-5-pro"].streaming is False
    assert facts["gpt-5-pro"].deprecated is True
    assert facts["gpt-5-pro"].shutdown_date == date(2026, 12, 11)
    assert facts["gpt-5.3-codex"].system_instructions is False
    assert facts["text-embedding-3-small"].text_model is False


def test_litellm_missing_flag_stays_unknown() -> None:
    """A flag the source does not mention is None, not False."""
    assert _litellm()["gpt-4o"].streaming is None


def test_litellm_skips_rows_with_unexpected_types(caplog: pytest.LogCaptureFixture) -> None:
    """One malformed row is skipped and logged; the rest still load."""
    body = (
        b'{"good": {"litellm_provider": "openai", "mode": "chat"},'
        b' "bad": {"litellm_provider": "openai", "max_input_tokens": "lots"}}'
    )

    facts = _litellm(body)

    assert set(facts) == {"good"}
    assert "bad" in caplog.text


def test_models_dev_maps_a_current_model() -> None:
    """Descriptions, limits, modalities and prices come through as reported."""
    facts = _models_dev()["gpt-5.4-mini"]

    assert facts.display_name == "GPT-5.4 mini"
    assert facts.family == "gpt-mini"
    assert facts.text_model is True
    assert facts.deprecated is False
    assert (facts.context_window_tokens, facts.max_input_tokens) == (400000, 272000)
    assert facts.vision is True
    assert facts.audio_input is False
    assert (facts.input_price, facts.output_price, facts.cached_input_price) == (0.75, 4.5, 0.075)
    assert facts.streaming is None


def test_models_dev_marks_deprecated_and_specialized_models() -> None:
    """Status ``deprecated`` and a ``type`` (embeddings) are reflected in the facts."""
    facts = _models_dev()

    assert facts["gpt-4o"].deprecated is True
    assert facts["gpt-4o"].max_input_tokens is None
    assert facts["text-embedding-3-small"].text_model is False


def test_models_dev_reads_only_the_requested_provider() -> None:
    """Other provider sections (anthropic in the fixture) are not returned."""
    assert not any(model_id.startswith("claude") for model_id in _models_dev())


def test_models_dev_missing_provider_section_is_source_error() -> None:
    """A catalog without the provider's section cannot be used."""
    with pytest.raises(UpstreamError) as caught:
        _models_dev(b'{"anthropic": {"models": {}}}')

    assert caught.value.code == "catalog_source_unavailable"


@pytest.mark.parametrize(
    ("body", "status"),
    [(b"{}", 503), (b"not json", 200), (b"[1, 2]", 200)],
)
@pytest.mark.parametrize("source_type", [LiteLLMSource, ModelsDevSource])
def test_download_failures_are_source_errors(
    source_type: type[LiteLLMSource | ModelsDevSource], body: bytes, status: int
) -> None:
    """Bad statuses and bodies that are not a JSON object raise catalog_source_unavailable."""
    with pytest.raises(UpstreamError) as caught:
        _fetch(source_type(_client(body, status)))

    assert caught.value.code == "catalog_source_unavailable"


def test_connection_failure_is_source_error() -> None:
    """Network errors are reported the same way as bad responses."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("unreachable", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    with pytest.raises(UpstreamError, match="litellm") as caught:
        _fetch(LiteLLMSource(client))
    assert caught.value.code == "catalog_source_unavailable"


def test_custom_url_is_requested() -> None:
    """The configured URL is the one downloaded."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    _fetch(LiteLLMSource(client, url="https://mirror.example/litellm.json"))

    assert seen == ["https://mirror.example/litellm.json"]
