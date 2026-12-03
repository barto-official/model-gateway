"""Indexed, validated collection of prompt components."""

from __future__ import annotations

from collections.abc import Iterable

from model_gateway.application.prompt_renderer import PromptTemplateError, template_fields
from model_gateway.domain.prompts import PromptComponent, PromptKind


class PromptCatalogError(ValueError):
    """Raised when components cannot form a valid catalog."""


class PromptCatalog:
    """Look up prompt components by ``(kind, name)``.

    Every template is checked when the catalog is created, so a broken prompt fails at
    startup rather than on the first request that uses it.
    """

    def __init__(self, components: Iterable[PromptComponent]) -> None:
        """Index and validate components.

        Args:
            components: Components to store.

        Raises:
            PromptCatalogError: If two components share a kind and name, or a template is invalid.
        """
        self._items: dict[tuple[PromptKind, str], PromptComponent] = {}
        self._fields: dict[tuple[PromptKind, str], frozenset[str]] = {}
        for component in components:
            key = (component.kind, component.name)
            if key in self._items:
                msg = f"duplicate {component.kind.value} component {component.name!r}"
                raise PromptCatalogError(msg)
            try:
                self._fields[key] = template_fields(component.template)
            except PromptTemplateError as exc:
                msg = f"{component.kind.value} {component.name!r}: {exc}"
                raise PromptCatalogError(msg) from exc
            self._items[key] = component

    def get(self, kind: PromptKind, name: str) -> PromptComponent:
        """Return one component; raises ``KeyError`` if it does not exist.

        Args:
            kind: Component category.
            name: Component name.

        Returns:
            The matching component.
        """
        return self._items[(kind, name)]

    def fields(self, kind: PromptKind, name: str) -> frozenset[str]:
        """Return the variable names used by one component; raises ``KeyError`` if unknown.

        Args:
            kind: Component category.
            name: Component name.

        Returns:
            Variable names the component's template needs.
        """
        return self._fields[(kind, name)]

    def names(self, kind: PromptKind) -> list[str]:
        """List component names of one kind.

        Args:
            kind: Component category.

        Returns:
            Sorted component names.
        """
        return sorted(name for item_kind, name in self._items if item_kind is kind)
