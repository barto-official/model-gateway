"""Tests for the catalog field policy: which models are kept and where each field comes from."""

from __future__ import annotations

import pytest

from model_gateway.application.catalog import ModelFacts, build_catalog_entries, build_entry
from model_gateway.application.catalog.field_policy import (
    CAPABILITY_RULES,
    DESCRIPTION_RULES,
    LIMIT_RULES,
    TEXT_MODEL_RULE,
    SourceFacts,
    is_servable,
)
from model_gateway.application.registry import (
    ModelCapabilities,
    ModelLimits,
    RegistryModelEntry,
    RegistryProvider,
)

OPENAI = RegistryProvider.OPENAI


def _facts(litellm: ModelFacts | None = None, models_dev: ModelFacts | None = None) -> SourceFacts:
    return {
        "litellm": litellm or ModelFacts(text_model=True),
        "models_dev": models_dev or ModelFacts(text_model=True, deprecated=False),
    }


def test_rules_cover_every_registry_field() -> None:
    """Every capability, limit and description field has exactly one rule."""
    assert set(CAPABILITY_RULES) == set(ModelCapabilities.model_fields)
    assert set(LIMIT_RULES) == set(ModelLimits.model_fields)
    assert set(DESCRIPTION_RULES) <= set(RegistryModelEntry.model_fields)


def test_rules_only_read_existing_facts() -> None:
    """A misspelled fact name in the table is caught here, not during a refresh."""
    rules = [*CAPABILITY_RULES.values(), *LIMIT_RULES.values(), *DESCRIPTION_RULES.values()]
    for rule in [*rules, TEXT_MODEL_RULE]:
        for _source, fact in rule.sources:
            assert fact in ModelFacts.model_fields


@pytest.mark.parametrize(
    ("litellm", "models_dev", "servable"),
    [
        (ModelFacts(text_model=True), ModelFacts(text_model=True, deprecated=False), True),
        (ModelFacts(text_model=False), ModelFacts(text_model=True), False),
        (ModelFacts(), ModelFacts(text_model=True), True),
        (ModelFacts(text_model=True, deprecated=True), ModelFacts(text_model=True), False),
        (ModelFacts(text_model=True), ModelFacts(text_model=True, deprecated=True), False),
    ],
    ids=["text", "litellm-not-text", "models-dev-fallback", "litellm-shutdown", "md-deprecated"],
)
def test_is_servable(litellm: ModelFacts, models_dev: ModelFacts, servable: bool) -> None:
    """Text models without a deprecation mark from either source are kept."""
    assert is_servable({"litellm": litellm, "models_dev": models_dev}) is servable


def test_capabilities_prefer_litellm_then_models_dev_then_default() -> None:
    """LiteLLM wins when it reports a flag, models.dev fills gaps, defaults cover the rest."""
    entry = build_entry(
        OPENAI,
        "m",
        _facts(
            litellm=ModelFacts(text_model=True, vision=False, streaming=False),
            models_dev=ModelFacts(text_model=True, vision=True, tool_calling=True),
        ),
    )

    assert entry.capabilities.vision is False  # LiteLLM's explicit False beats models.dev
    assert entry.capabilities.tool_calling is True  # LiteLLM silent, models.dev says True
    assert entry.capabilities.streaming is False
    assert entry.capabilities.system_instructions is True  # nobody says: default True
    assert entry.capabilities.structured_json_output is False  # nobody says: default False
    assert entry.capabilities.text_generation is True


def test_limits_prefer_models_dev() -> None:
    """models.dev limits win; LiteLLM's input limit fills a missing context window."""
    entry = build_entry(
        OPENAI,
        "m",
        _facts(
            litellm=ModelFacts(text_model=True, max_input_tokens=272_000, max_output_tokens=1),
            models_dev=ModelFacts(text_model=True, max_output_tokens=128_000),
        ),
    )

    assert entry.limits.context_window_tokens == 272_000
    assert entry.limits.max_input_tokens == 272_000
    assert entry.limits.max_output_tokens == 128_000


def test_descriptions_come_from_models_dev_with_id_fallback() -> None:
    """Without a models.dev name, the model id is the display name."""
    described = build_entry(
        OPENAI, "m", _facts(models_dev=ModelFacts(display_name="Model M", family="gpt"))
    )
    unnamed = build_entry(OPENAI, "m", _facts())

    assert (described.display_name, described.family) == ("Model M", "gpt")
    assert unnamed.display_name == "m"
    assert unnamed.id == unnamed.upstream_model == "m"


def test_pricing_comes_from_one_source() -> None:
    """Prices are taken as a set: models.dev when complete, otherwise LiteLLM."""
    from_models_dev = build_entry(
        OPENAI,
        "m",
        _facts(
            litellm=ModelFacts(input_price=9, output_price=9, cached_input_price=9),
            models_dev=ModelFacts(input_price=1, output_price=2),
        ),
    )
    from_litellm = build_entry(
        OPENAI,
        "m",
        _facts(
            litellm=ModelFacts(input_price=3, output_price=4, cached_input_price=0.5),
            models_dev=ModelFacts(input_price=1),
        ),
    )
    no_prices = build_entry(OPENAI, "m", _facts())

    assert from_models_dev.pricing is not None
    assert (from_models_dev.pricing.input, from_models_dev.pricing.cached_input) == (1, None)
    assert from_litellm.pricing is not None
    assert from_litellm.pricing.cached_input == 0.5
    assert no_prices.pricing is None


def test_catalog_needs_availability_and_both_sources() -> None:
    """Only models OpenAI lists and both sources describe are built, sorted by id."""
    text = ModelFacts(text_model=True)
    entries = build_catalog_entries(
        OPENAI,
        available_ids={"b", "a", "only-litellm", "not-listed-elsewhere"},
        litellm={"a": text, "b": text, "only-litellm": text, "unlisted": text},
        models_dev={"a": text, "b": text, "unlisted": text},
    )

    assert [entry.id for entry in entries] == ["a", "b"]
