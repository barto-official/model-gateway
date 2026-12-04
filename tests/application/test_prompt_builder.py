"""Tests for the prompt renderer, catalog and builder."""

from __future__ import annotations

import hashlib

import pytest

from model_gateway.application.prompt_builder import PromptBuilder
from model_gateway.application.prompt_catalog import PromptCatalog, PromptCatalogError
from model_gateway.application.prompt_renderer import (
    PromptTemplateError,
    render_template,
    template_fields,
)
from model_gateway.domain.errors import PromptError
from model_gateway.domain.prompts import PromptComponent, PromptKind, PromptRecipe


def _c(kind: PromptKind, name: str, template: str) -> PromptComponent:
    return PromptComponent(kind=kind, name=name, template=template)


def _catalog() -> PromptCatalog:
    return PromptCatalog(
        [
            _c(PromptKind.ROLE, "analyst", "You are an analyst."),
            _c(PromptKind.POLICY, "concise", "Be concise."),
            _c(PromptKind.POLICY, "cite", "Cite sources."),
            _c(PromptKind.TASK, "summarize", "Summarize for {audience}."),
            _c(PromptKind.FORMAT, "markdown", "Answer in Markdown."),
            _c(PromptKind.FORMAT, "json", 'Answer as {{"answer": "..."}}.'),
        ]
    )


@pytest.mark.parametrize("template", ["{a.b}", "{a[0]}", "{}", "{0}", "{a!r}", "{a:>5}", "{a"])
def test_template_fields_rejects_unsupported_syntax(template: str) -> None:
    with pytest.raises(PromptTemplateError):
        template_fields(template)


def test_template_fields_lists_names_and_ignores_escaped_braces() -> None:
    assert template_fields("{a} and {b} and {a} {{literal}}") == {"a", "b"}


def test_render_does_not_reinterpret_values() -> None:
    assert render_template("Hi {name}", {"name": "{secret}"}) == "Hi {secret}"


def test_catalog_rejects_duplicates_and_bad_templates() -> None:
    with pytest.raises(PromptCatalogError, match="duplicate"):
        PromptCatalog([_c(PromptKind.ROLE, "a", "x"), _c(PromptKind.ROLE, "a", "y")])
    with pytest.raises(PromptCatalogError, match="role 'a'"):
        PromptCatalog([_c(PromptKind.ROLE, "a", "{x.y}")])


def test_same_name_allowed_across_kinds() -> None:
    catalog = PromptCatalog([_c(PromptKind.ROLE, "a", "x"), _c(PromptKind.POLICY, "a", "y")])
    assert catalog.names(PromptKind.ROLE) == ["a"]


def test_builder_requires_default_format() -> None:
    with pytest.raises(PromptCatalogError, match="markdown"):
        PromptBuilder(PromptCatalog([_c(PromptKind.TASK, "t", "x")]))


def test_build_orders_parts_role_policies_task_format() -> None:
    built = PromptBuilder(_catalog()).build(
        PromptRecipe(
            task="summarize",
            role="analyst",
            policies=["cite", "concise"],
            variables={"audience": "engineers"},
        )
    )
    assert built.text == (
        "You are an analyst.\n\nCite sources.\n\nBe concise.\n\n"
        "Summarize for engineers.\n\nAnswer in Markdown."
    )
    assert built.components == (
        (PromptKind.ROLE, "analyst"),
        (PromptKind.POLICY, "cite"),
        (PromptKind.POLICY, "concise"),
        (PromptKind.TASK, "summarize"),
        (PromptKind.FORMAT, "markdown"),
    )
    assert built.sha256 == hashlib.sha256(built.text.encode()).hexdigest()


def test_build_with_only_task_uses_default_markdown_format() -> None:
    built = PromptBuilder(_catalog()).build(
        PromptRecipe(task="summarize", variables={"audience": "kids"})
    )
    assert built.text == "Summarize for kids.\n\nAnswer in Markdown."


def test_build_without_format() -> None:
    built = PromptBuilder(_catalog()).build(
        PromptRecipe(task="summarize", format=None, variables={"audience": "kids"})
    )
    assert built.text == "Summarize for kids."


def test_build_renders_escaped_braces_in_format() -> None:
    built = PromptBuilder(_catalog()).build(
        PromptRecipe(task="summarize", format="json", variables={"audience": "x"})
    )
    assert built.text.endswith('Answer as {"answer": "..."}.')


def test_build_reports_all_unknown_components() -> None:
    with pytest.raises(PromptError, match="role 'nope'.*policy 'zzz'") as info:
        PromptBuilder(_catalog()).build(
            PromptRecipe(task="summarize", role="nope", policies=["zzz"])
        )
    assert info.value.code == "prompt_component_not_found"


def test_build_rejects_missing_variable() -> None:
    with pytest.raises(PromptError, match="audience") as info:
        PromptBuilder(_catalog()).build(PromptRecipe(task="summarize"))
    assert info.value.code == "prompt_variable_missing"


def test_build_rejects_unused_variable() -> None:
    with pytest.raises(PromptError, match="typo") as info:
        PromptBuilder(_catalog()).build(
            PromptRecipe(task="summarize", variables={"audience": "a", "typo": "b"})
        )
    assert info.value.code == "prompt_variable_unused"


def test_user_value_with_braces_is_kept_literally() -> None:
    built = PromptBuilder(_catalog()).build(
        PromptRecipe(task="summarize", variables={"audience": "{audience}"})
    )
    assert "Summarize for {audience}." in built.text
