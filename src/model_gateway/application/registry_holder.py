"""Shared, swappable reference to the current model registry."""

from __future__ import annotations

from model_gateway.application.registry import ModelRegistry


class RegistryHolder:
    """Holds the registry that requests should use right now.

    Use cases read :attr:`current` on every call instead of keeping their own reference.
    """

    def __init__(self, registry: ModelRegistry) -> None:
        """Initialize the holder.

        Args:
            registry: The registry to serve until it is replaced.
        """
        self._registry = registry

    @property
    def current(self) -> ModelRegistry:
        """The registry in effect now."""
        return self._registry

    def replace(self, registry: ModelRegistry) -> None:
        """Make ``registry`` the one used by subsequent calls."""
        self._registry = registry
