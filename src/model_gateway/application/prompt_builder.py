"""Assemble prompts from catalog components."""

from __future__ import annotations

import hashlib

from model_gateway.application.prompt_catalog import PromptCatalog, PromptCatalogError
from model_gateway.application.prompt_renderer import render_template
from model_gateway.domain.errors import PromptError
from model_gateway.domain.prompts import (
    DEFAULT_FORMAT,
    BuiltPrompt,
    PromptComponent,
    PromptKind,
    PromptRecipe,
)

_SEPARATOR = "\n\n"


class PromptBuilder:
    """Build prompts from a :class:`PromptRecipe`.

    Parts appear in a fixed order: role, policies, task, format. Absent parts are skipped.
    """

    def __init__(self, catalog: PromptCatalog) -> None:
        """Create a builder over a catalog.

        Args:
            catalog: Source of prompt components. Must contain the default format.

        Raises:
            PromptCatalogError: If the default format component is missing.
        """
        if DEFAULT_FORMAT not in catalog.names(PromptKind.FORMAT):
            msg = f"catalog must contain the default format component {DEFAULT_FORMAT!r}"
            raise PromptCatalogError(msg)
        self._catalog = catalog

    def build(self, recipe: PromptRecipe) -> BuiltPrompt:
        """Assemble a prompt.

        Raises ``PromptError`` for an unknown component, a missing variable or an unused one.

        Args:
            recipe: Which components to use and the variable values.

        Returns:
            The final text with the components used and its SHA-256 digest.

        """
        selected = self._select(recipe)
        self._check_variables(recipe, selected)
        parts = [
            render_template(component.template, self._variables_for(component, recipe))
            for component in selected
        ]
        text = _SEPARATOR.join(parts)
        return BuiltPrompt(
            text=text,
            components=tuple((component.kind, component.name) for component in selected),
            sha256=hashlib.sha256(text.encode()).hexdigest(),
        )

    def _select(self, recipe: PromptRecipe) -> list[PromptComponent]:
        wanted: list[tuple[PromptKind, str]] = []
        if recipe.role is not None:
            wanted.append((PromptKind.ROLE, recipe.role))
        wanted.extend((PromptKind.POLICY, name) for name in recipe.policies)
        wanted.append((PromptKind.TASK, recipe.task))
        if recipe.format is not None:
            wanted.append((PromptKind.FORMAT, recipe.format))

        found: list[PromptComponent] = []
        missing: list[str] = []
        for kind, name in wanted:
            try:
                found.append(self._catalog.get(kind, name))
            except KeyError:
                missing.append(f"{kind.value} {name!r}")
        if missing:
            msg = f"Unknown prompt components: {', '.join(missing)}."
            raise PromptError(msg, code="prompt_component_not_found")
        return found

    def _check_variables(self, recipe: PromptRecipe, selected: list[PromptComponent]) -> None:
        required: set[str] = set()
        for component in selected:
            required |= self._catalog.fields(component.kind, component.name)
        provided = set(recipe.variables)
        if missing := sorted(required - provided):
            msg = f"Missing prompt variables: {', '.join(missing)}."
            raise PromptError(msg, code="prompt_variable_missing")
        if unused := sorted(provided - required):
            msg = f"Unused prompt variables: {', '.join(unused)}."
            raise PromptError(msg, code="prompt_variable_unused")

    def _variables_for(self, component: PromptComponent, recipe: PromptRecipe) -> dict[str, str]:
        names = self._catalog.fields(component.kind, component.name)
        return {name: recipe.variables[name] for name in names}
