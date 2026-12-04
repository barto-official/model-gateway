"""Model facts from the models.dev catalog."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from model_gateway.adapters.outbound.catalog.download import SOURCE_UNAVAILABLE, fetch_json_object
from model_gateway.application.catalog.facts import ModelFacts
from model_gateway.application.registry import RegistryProvider
from model_gateway.domain.errors import UpstreamError

MODELS_DEV_URL = "https://models.dev/api.json"

# Gateway provider -> models.dev provider section in ``api.json``.
_SECTIONS: dict[RegistryProvider, str] = {
    RegistryProvider.OPENAI: "openai",
}

logger = logging.getLogger(__name__)


class _Modalities(BaseModel):
    model_config = ConfigDict(extra="ignore")

    input: list[str] = Field(default_factory=list)
    output: list[str] = Field(default_factory=list)


class _Limit(BaseModel):
    model_config = ConfigDict(extra="ignore")

    context: int | None = None
    input: int | None = None
    output: int | None = None


class _Cost(BaseModel):
    model_config = ConfigDict(extra="ignore")

    input: float | None = None
    output: float | None = None
    cache_read: float | None = None


class _ModelsDevModel(BaseModel):
    """The fields the gateway reads from one models.dev model; others are ignored."""

    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    description: str | None = None
    family: str | None = None
    knowledge: str | None = None
    release_date: str | None = None
    type: str | None = None
    status: str | None = None
    tool_call: bool | None = None
    structured_output: bool | None = None
    reasoning: bool | None = None
    modalities: _Modalities | None = None
    limit: _Limit | None = None
    cost: _Cost | None = None


class ModelsDevSource:
    """:class:`~model_gateway.application.catalog.ports.ModelFactsSource` for models.dev.

    Reads ``api.json``, where each provider section lists models under the id used by
    that provider's own API. Prices there are already USD per million tokens.
    """

    def __init__(self, client: httpx.AsyncClient, url: str = MODELS_DEV_URL) -> None:
        """Initialize the source.

        Args:
            client: HTTP client used to download the catalog.
            url: Location of models.dev ``api.json``.
        """
        self._client = client
        self._url = url

    @property
    def name(self) -> str:
        """Stable source identifier."""
        return "models_dev"

    async def fetch(self, provider: RegistryProvider) -> dict[str, ModelFacts]:
        """Download the catalog and return facts for ``provider``'s models.

        Models that do not match the expected field types are skipped and logged.

        Args:
            provider: Gateway provider whose models to return.

        Returns:
            Facts keyed by the provider's API model id.

        Raises:
            UpstreamError: With code ``catalog_source_unavailable`` when the download fails
                or the provider section is missing.
        """
        data = await fetch_json_object(self._client, self._url, source=self.name)
        section = data.get(_SECTIONS[provider])
        models = section.get("models") if isinstance(section, dict) else None
        if not isinstance(models, dict):
            msg = f"The models.dev catalog has no models for provider {provider.value!r}."
            raise UpstreamError(msg, code=SOURCE_UNAVAILABLE)
        facts: dict[str, ModelFacts] = {}
        for model_id, raw in models.items():
            model = _parse_model(model_id, raw)
            if model is not None:
                facts[model_id] = _to_facts(model)
        return facts


def _parse_model(model_id: str, raw: Any) -> _ModelsDevModel | None:
    try:
        return _ModelsDevModel.model_validate(raw)
    except ValidationError:
        logger.warning("Skipping models.dev model %r: unexpected field types.", model_id)
        return None


def _to_facts(model: _ModelsDevModel) -> ModelFacts:
    modalities = model.modalities
    limit = model.limit or _Limit()
    cost = model.cost or _Cost()
    # Specialized models (embeddings, image generation) carry a ``type``.
    text_model = None
    if modalities is not None:
        text_model = model.type is None and "text" in modalities.output
    return ModelFacts(
        display_name=model.name,
        description=model.description,
        family=model.family,
        knowledge_cutoff=model.knowledge,
        release_date=model.release_date,
        text_model=text_model,
        # models.dev marks lifecycle explicitly; no status means the model is active.
        deprecated=model.status == "deprecated",
        context_window_tokens=limit.context or None,
        max_input_tokens=limit.input or None,
        max_output_tokens=limit.output or None,
        tool_calling=model.tool_call,
        structured_output=model.structured_output,
        vision=None if modalities is None else "image" in modalities.input,
        reasoning=model.reasoning,
        audio_input=None if modalities is None else "audio" in modalities.input,
        audio_output=None if modalities is None else "audio" in modalities.output,
        input_price=cost.input,
        output_price=cost.output,
        cached_input_price=cost.cache_read,
    )
