"""Model facts from LiteLLM's public price and context-window file."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from model_gateway.adapters.outbound.catalog.download import fetch_json_object
from model_gateway.application.catalog.facts import ModelFacts
from model_gateway.application.registry import RegistryProvider

LITELLM_URL = (
    "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
)

# Gateway provider -> (LiteLLM ``litellm_provider`` value, key prefix before the API model id).
_PROVIDERS: dict[RegistryProvider, tuple[str, str]] = {
    RegistryProvider.OPENAI: ("openai", ""),
}
_TEXT_MODES = frozenset({"chat", "responses"})
_BATCH_ENDPOINT = "/v1/batch"
_PER_MILLION = 1_000_000

logger = logging.getLogger(__name__)


class _LiteLLMRow(BaseModel):
    """The fields the gateway reads from one LiteLLM entry; others are ignored."""

    model_config = ConfigDict(extra="ignore")

    litellm_provider: str | None = None
    mode: str | None = None
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    input_cost_per_token: float | None = None
    output_cost_per_token: float | None = None
    cache_read_input_token_cost: float | None = None
    supports_native_streaming: bool | None = None
    supports_system_messages: bool | None = None
    supports_function_calling: bool | None = None
    supports_response_schema: bool | None = None
    supports_vision: bool | None = None
    supports_reasoning: bool | None = None
    supports_audio_input: bool | None = None
    supports_audio_output: bool | None = None
    supported_endpoints: list[str] | None = None
    deprecation_date: date | None = None


class LiteLLMSource:
    """:class:`~model_gateway.application.catalog.ports.ModelFactsSource` for LiteLLM.

    LiteLLM keeps one JSON object keyed by model id. Rows for one provider are found by
    ``litellm_provider``; keys with a different prefix (for example ``azure/...`` or
    image-size variants) are not the provider's API ids and are skipped.
    """

    def __init__(self, client: httpx.AsyncClient, url: str = LITELLM_URL) -> None:
        """Initialize the source.

        Args:
            client: HTTP client used to download the file.
            url: Location of ``model_prices_and_context_window.json``.
        """
        self._client = client
        self._url = url

    @property
    def name(self) -> str:
        """Stable source identifier."""
        return "litellm"

    async def fetch(self, provider: RegistryProvider) -> dict[str, ModelFacts]:
        """Download the file and return facts for ``provider``'s models.

        Rows that do not match the expected field types are skipped and logged.

        Args:
            provider: Gateway provider whose models to return.

        Returns:
            Facts keyed by the provider's API model id.
        """
        data = await fetch_json_object(self._client, self._url, source=self.name)
        litellm_provider, prefix = _PROVIDERS[provider]
        facts: dict[str, ModelFacts] = {}
        for key, raw in data.items():
            model_id = _api_model_id(key, prefix)
            if model_id is None or not isinstance(raw, dict):
                continue
            if raw.get("litellm_provider") != litellm_provider:
                continue
            row = _parse_row(key, raw)
            if row is not None:
                facts[model_id] = _to_facts(row)
        return facts


def _api_model_id(key: str, prefix: str) -> str | None:
    if not key.startswith(prefix):
        return None
    model_id = key.removeprefix(prefix)
    return None if not model_id or "/" in model_id else model_id


def _parse_row(key: str, raw: dict[str, Any]) -> _LiteLLMRow | None:
    try:
        return _LiteLLMRow.model_validate(raw)
    except ValidationError:
        logger.warning("Skipping LiteLLM entry %r: unexpected field types.", key)
        return None


def _to_facts(row: _LiteLLMRow) -> ModelFacts:
    endpoints = row.supported_endpoints
    return ModelFacts(
        text_model=None if row.mode is None else row.mode in _TEXT_MODES,
        deprecated=True if row.deprecation_date is not None else None,
        shutdown_date=row.deprecation_date,
        max_input_tokens=row.max_input_tokens or None,
        max_output_tokens=row.max_output_tokens or None,
        streaming=row.supports_native_streaming,
        system_instructions=row.supports_system_messages,
        tool_calling=row.supports_function_calling,
        structured_output=row.supports_response_schema,
        vision=row.supports_vision,
        reasoning=row.supports_reasoning,
        audio_input=row.supports_audio_input,
        audio_output=row.supports_audio_output,
        batch=None if endpoints is None else _BATCH_ENDPOINT in endpoints,
        input_price=_per_million(row.input_cost_per_token),
        output_price=_per_million(row.output_cost_per_token),
        cached_input_price=_per_million(row.cache_read_input_token_cost),
    )


def _per_million(cost_per_token: float | None) -> float | None:
    # Rounded so float noise (2.5e-06 * 1e6 == 2.4999999999999996) does not leak into prices.
    return None if cost_per_token is None else round(cost_per_token * _PER_MILLION, 6)
