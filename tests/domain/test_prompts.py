"""Tests for prompt domain types."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from model_gateway.domain.errors import InvalidRequestError, PromptError
from model_gateway.domain.prompts import (
    MAX_VARIABLE_LENGTH,
    PromptComponent,
    PromptKind,
    PromptRecipe,
)


def test_recipe_defaults_to_markdown_without_role_or_policies() -> None:
    recipe = PromptRecipe(task="summarize")
    assert recipe.role is None
    assert recipe.policies == []
    assert recipe.format == "markdown"


def test_recipe_requires_task() -> None:
    with pytest.raises(ValidationError):
        PromptRecipe.model_validate({})


def test_recipe_allows_disabling_format() -> None:
    assert PromptRecipe(task="t", format=None).format is None


def test_recipe_rejects_duplicate_policies() -> None:
    with pytest.raises(ValidationError, match="duplicate policies"):
        PromptRecipe(task="t", policies=["a", "b", "a"])


def test_recipe_rejects_non_identifier_variable_name() -> None:
    with pytest.raises(ValidationError, match="plain identifier"):
        PromptRecipe(task="t", variables={"a.b": "x"})


def test_recipe_rejects_oversized_variable() -> None:
    with pytest.raises(ValidationError, match="exceeds"):
        PromptRecipe(task="t", variables={"a": "x" * (MAX_VARIABLE_LENGTH + 1)})


@pytest.mark.parametrize("name", ["", "Role", "../etc", "a b", "-a"])
def test_component_rejects_unsafe_names(name: str) -> None:
    with pytest.raises(ValidationError):
        PromptComponent(kind=PromptKind.ROLE, name=name, template="x")


def test_component_trims_and_rejects_empty_template() -> None:
    assert PromptComponent(kind=PromptKind.ROLE, name="a", template="\n hi \n").template == "hi"
    with pytest.raises(ValidationError):
        PromptComponent(kind=PromptKind.ROLE, name="a", template="  \n")


def test_prompt_error_is_invalid_request_with_code() -> None:
    error = PromptError("boom", code="prompt_variable_missing")
    assert isinstance(error, InvalidRequestError)
    assert error.code == "prompt_variable_missing"
