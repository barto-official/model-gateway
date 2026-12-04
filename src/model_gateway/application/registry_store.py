"""Port for persisting the model registry document."""

from __future__ import annotations

from typing import Protocol

from model_gateway.application.registry import ModelRegistryDocument


class RegistryStore(Protocol):
    """Reads and writes the registry document (a file today, possibly a database later)."""

    def load(self) -> ModelRegistryDocument:
        """Return the stored registry document.

        Returns:
            The validated document.
        """
        ...

    def save(self, document: ModelRegistryDocument) -> None:
        """Replace the stored document; readers never see a partially written result.

        Args:
            document: The document to store.
        """
        ...
