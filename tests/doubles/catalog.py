"""Test doubles for the model catalog refresh ports."""

from __future__ import annotations

from dataclasses import dataclass, field

from model_gateway.application.catalog import ModelFacts
from model_gateway.application.registry import ModelRegistryDocument, RegistryProvider
from model_gateway.domain.errors import GatewayError


@dataclass
class FakeModelIdLister:
    """Returns fixed model ids, or raises ``error`` when set."""

    ids: set[str] = field(default_factory=set)
    error: GatewayError | None = None

    async def list_model_ids(self) -> set[str]:
        if self.error is not None:
            raise self.error
        return set(self.ids)


@dataclass
class FakeFactsSource:
    """Returns fixed facts, or raises ``error`` when set."""

    name: str
    facts: dict[str, ModelFacts] = field(default_factory=dict)
    error: GatewayError | None = None
    calls: int = 0

    async def fetch(self, provider: RegistryProvider) -> dict[str, ModelFacts]:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return dict(self.facts)


@dataclass
class InMemoryRegistryStore:
    """Keeps the last saved document in memory, or raises ``save_error`` when set."""

    document: ModelRegistryDocument | None = None
    save_error: OSError | None = None
    saves: int = 0

    def load(self) -> ModelRegistryDocument:
        assert self.document is not None
        return self.document

    def save(self, document: ModelRegistryDocument) -> None:
        if self.save_error is not None:
            raise self.save_error
        self.saves += 1
        self.document = document
