"""Tests for the swappable registry holder."""

from __future__ import annotations

import asyncio

import pytest
from tests.doubles.fake_inference_backend import FakeInferenceBackend

from model_gateway.application.backend_registry import InferenceBackendRegistry
from model_gateway.application.generate_via_registry import GenerateViaRegistryUseCase
from model_gateway.application.model_resolution import TextGenerationCall
from model_gateway.application.registry import (
    ModelCapabilities,
    ModelRegistry,
    ModelRegistryDocument,
    RegistryModelEntry,
    RegistryProvider,
)
from model_gateway.application.registry_holder import RegistryHolder
from model_gateway.domain.errors import InvalidRequestError
from model_gateway.domain.generation import InputMessage


def _registry(*model_ids: str) -> ModelRegistry:
    entries = [
        RegistryModelEntry(
            id=model_id,
            provider=RegistryProvider.OPENAI,
            upstream_model=model_id,
            capabilities=ModelCapabilities(text_generation=True),
        )
        for model_id in model_ids
    ]
    return ModelRegistry(ModelRegistryDocument(models=entries))


def test_holder_serves_replaced_registry() -> None:
    """After replace, current returns the new registry."""
    old, new = _registry("a"), _registry("b")
    holder = RegistryHolder(old)

    holder.replace(new)

    assert holder.current is new


def test_use_case_sees_replaced_registry_without_rebuilding() -> None:
    """A registry swap takes effect on the next call of an existing use case."""
    holder = RegistryHolder(_registry("first"))
    backends = InferenceBackendRegistry({"openai": FakeInferenceBackend(name="openai")})
    use_case = GenerateViaRegistryUseCase(holder, backends)
    hello = [InputMessage(role="user", content="Hi")]

    asyncio.run(use_case.execute(TextGenerationCall("openai", "first", hello)))
    holder.replace(_registry("second"))

    with pytest.raises(InvalidRequestError) as caught:
        asyncio.run(use_case.execute(TextGenerationCall("openai", "first", hello)))
    assert caught.value.code == "model_not_found"
    asyncio.run(use_case.execute(TextGenerationCall("openai", "second", hello)))
