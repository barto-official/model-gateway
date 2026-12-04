"""Render prompt templates written with ``str.format`` syntax, restricted to plain fields."""

from __future__ import annotations

import string
from collections.abc import Mapping


class PromptTemplateError(ValueError):
    """Raised when a template is malformed or uses unsupported ``format`` features."""


def template_fields(template: str) -> frozenset[str]:
    """List the variable names a template uses.

    Only plain ``{name}`` fields are allowed. Attribute access (``{a.b}``), indexing
    (``{a[0]}``), positional fields (``{}``, ``{0}``), conversions (``{a!r}``) and format
    specs (``{a:>5}``) are rejected so a template cannot reach into Python objects.

    Args:
        template: Template text; literal braces are written ``{{`` and ``}}``.

    Returns:
        The set of variable names used.

    Raises:
        PromptTemplateError: If the template is malformed or uses an unsupported feature.
    """
    try:
        parsed = list(string.Formatter().parse(template))
    except ValueError as exc:
        msg = f"invalid template: {exc} (write literal braces as '{{{{' and '}}}}')"
        raise PromptTemplateError(msg) from exc

    fields: set[str] = set()
    for _, field_name, format_spec, conversion in parsed:
        if field_name is None:
            continue
        if not field_name.isidentifier():
            msg = f"unsupported field {{{field_name}}}: only plain {{name}} fields are allowed"
            raise PromptTemplateError(msg)
        if conversion or format_spec:
            msg = f"field {{{field_name}}} must not use a conversion or format spec"
            raise PromptTemplateError(msg)
        fields.add(field_name)
    return frozenset(fields)


def render_template(template: str, variables: Mapping[str, str]) -> str:
    """Fill a template with variables in a single pass.

    Values are inserted as-is and never parsed again, so braces inside a value are safe.

    Args:
        template: Template text accepted by :func:`template_fields`.
        variables: Values for every field in the template.

    Returns:
        The rendered text.

    Raises:
        PromptTemplateError: If the template is unsupported or a variable is missing.
    """
    template_fields(template)
    try:
        return template.format_map(variables)
    except KeyError as exc:
        msg = f"missing variable {exc.args[0]!r}"
        raise PromptTemplateError(msg) from exc
