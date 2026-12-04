"""Which models enter the catalog, and which source each catalog field comes from.

The policy is written as data: every registry field has a :class:`FieldRule` listing the
sources to try in order. The first source that reports a value (not ``None``) wins; when
none does, the rule's default applies. Sources are trusted; disagreements are not reported.

Summary of the rules below:

* Descriptions (name, family, dates) come from models.dev, which is the only source with them.
* Limits come from models.dev first, because it reports context, input and output limits
  separately; LiteLLM's ``max_input_tokens`` is the fallback.
* Capability flags come from LiteLLM first, because it has finer flags and distinguishes
  "unsupported" from "unknown"; models.dev is the fallback where it has a matching field.
* Prices come as one set from models.dev, or from LiteLLM when models.dev has no input and
  output price, so input, output and cached prices never mix sources.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from model_gateway.application.catalog.facts import ModelFacts
from model_gateway.application.registry import (
    ModelPricing,
    RegistryModelEntry,
    RegistryProvider,
)

Source = Literal["litellm", "models_dev"]
SourceFacts = Mapping[Source, ModelFacts]


@dataclass(frozen=True, slots=True)
class FieldRule:
    """Where one registry field gets its value.

    Attributes:
        sources: ``(source, ModelFacts attribute)`` pairs tried in order.
        default: Value used when no source reports one.
    """

    sources: tuple[tuple[Source, str], ...]
    default: object = None


def _litellm(fact: str) -> tuple[Source, str]:
    return ("litellm", fact)


def _models_dev(fact: str) -> tuple[Source, str]:
    return ("models_dev", fact)


DESCRIPTION_RULES: dict[str, FieldRule] = {
    "description": FieldRule((_models_dev("description"),)),
    "family": FieldRule((_models_dev("family"),)),
    "knowledge_cutoff": FieldRule((_models_dev("knowledge_cutoff"),)),
    "release_date": FieldRule((_models_dev("release_date"),)),
}

LIMIT_RULES: dict[str, FieldRule] = {
    "context_window_tokens": FieldRule(
        (_models_dev("context_window_tokens"), _litellm("max_input_tokens")),
    ),
    "max_input_tokens": FieldRule((_models_dev("max_input_tokens"), _litellm("max_input_tokens"))),
    "max_output_tokens": FieldRule(
        (_models_dev("max_output_tokens"), _litellm("max_output_tokens")),
    ),
}

CAPABILITY_RULES: dict[str, FieldRule] = {
    # Only text models pass the catalog filter, and all of them take conversations.
    "text_generation": FieldRule((), default=True),
    "multi_turn_conversation": FieldRule((), default=True),
    "system_instructions": FieldRule((_litellm("system_instructions"),), default=True),
    "streaming": FieldRule((_litellm("streaming"),), default=True),
    "tool_calling": FieldRule((_litellm("tool_calling"), _models_dev("tool_calling")), False),
    "structured_json_output": FieldRule(
        (_litellm("structured_output"), _models_dev("structured_output")), False
    ),
    "vision": FieldRule((_litellm("vision"), _models_dev("vision")), False),
    "extended_reasoning": FieldRule((_litellm("reasoning"), _models_dev("reasoning")), False),
    "audio_input": FieldRule((_litellm("audio_input"), _models_dev("audio_input")), False),
    "audio_output": FieldRule((_litellm("audio_output"), _models_dev("audio_output")), False),
    "batch_inference": FieldRule((_litellm("batch"),), default=False),
    # Embedding and realtime models are not text models, so they never pass the filter.
    "embeddings": FieldRule((), default=False),
    "realtime": FieldRule((), default=False),
}

TEXT_MODEL_RULE = FieldRule((_litellm("text_model"), _models_dev("text_model")), default=False)
PRICING_SOURCES: tuple[Source, ...] = ("models_dev", "litellm")


def resolve(rule: FieldRule, facts: SourceFacts) -> object:
    """Return the first value a rule's sources report, or the rule's default.

    Args:
        rule: The field's rule.
        facts: What each source says about the model.

    Returns:
        The winning value.
    """
    for source, fact in rule.sources:
        value = getattr(facts[source], fact)
        if value is not None:
            return value
    return rule.default


def is_servable(facts: SourceFacts) -> bool:
    """Return whether the model belongs in the catalog.

    A model is kept when it is a text model and no source marks it deprecated (models.dev
    status ``deprecated`` or a LiteLLM shutdown date).

    Args:
        facts: What each source says about the model.

    Returns:
        ``True`` when the model should be served.
    """
    deprecated = any(source_facts.deprecated for source_facts in facts.values())
    return resolve(TEXT_MODEL_RULE, facts) is True and not deprecated


def build_entry(
    provider: RegistryProvider, model_id: str, facts: SourceFacts
) -> RegistryModelEntry:
    """Build a catalog entry from the sources, applying the field rules.

    Args:
        provider: Gateway provider serving the model.
        model_id: Provider model id; used as both the gateway id and the upstream id.
        facts: What each source says about the model.

    Returns:
        The catalog entry.
    """
    display_name = facts["models_dev"].display_name or model_id
    return RegistryModelEntry.model_validate(
        {
            "id": model_id,
            "provider": provider,
            "upstream_model": model_id,
            "display_name": display_name,
            **_resolve_all(DESCRIPTION_RULES, facts),
            "capabilities": _resolve_all(CAPABILITY_RULES, facts),
            "limits": _resolve_all(LIMIT_RULES, facts),
            "pricing": _pricing(facts),
        }
    )


def build_catalog_entries(
    provider: RegistryProvider,
    available_ids: set[str],
    litellm: Mapping[str, ModelFacts],
    models_dev: Mapping[str, ModelFacts],
) -> list[RegistryModelEntry]:
    """Select the servable models and build their entries, sorted by id.

    A model is considered only when the provider lists it as available and both sources
    describe it.

    Args:
        provider: Gateway provider the models belong to.
        available_ids: Model ids the provider says the API key can use.
        litellm: LiteLLM facts by model id.
        models_dev: models.dev facts by model id.

    Returns:
        Catalog entries for the servable models.
    """
    entries: list[RegistryModelEntry] = []
    for model_id in sorted(available_ids & litellm.keys() & models_dev.keys()):
        facts: SourceFacts = {"litellm": litellm[model_id], "models_dev": models_dev[model_id]}
        if is_servable(facts):
            entries.append(build_entry(provider, model_id, facts))
    return entries


def _resolve_all(rules: Mapping[str, FieldRule], facts: SourceFacts) -> dict[str, object]:
    return {field: resolve(rule, facts) for field, rule in rules.items()}


def _pricing(facts: SourceFacts) -> ModelPricing | None:
    for source in PRICING_SOURCES:
        source_facts = facts[source]
        if source_facts.input_price is not None and source_facts.output_price is not None:
            return ModelPricing(
                input=source_facts.input_price,
                output=source_facts.output_price,
                cached_input=source_facts.cached_input_price,
            )
    return None
