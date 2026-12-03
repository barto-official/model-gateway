"""Domain types for composable prompts: components, recipes and built prompts."""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Self

from pydantic import Field, field_validator, model_validator

from model_gateway.domain.schema import Schema

DEFAULT_FORMAT = "markdown"
MAX_VARIABLE_LENGTH = 2_000

COMPONENT_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_VARIABLE_NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class PromptKind(StrEnum):
    """The category a prompt component belongs to.

    The order of members is the order used to assemble a prompt.
    """

    ROLE = "role"
    POLICY = "policy"
    TASK = "task"
    FORMAT = "format"


class PromptComponent(Schema):
    """A reusable piece of prompt text identified by ``(kind, name)``.

    Attributes:
        kind: Category of the component.
        name: Lowercase identifier, unique within its kind (for example ``support_agent``).
        template: Text that may contain ``{variable}`` fields; literal braces are ``{{`` and ``}}``.
    """

    kind: PromptKind
    name: str
    template: str

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """Require a lowercase, path-safe name.

        Returns:
            The unchanged name.

        Raises:
            ValueError: If the name has characters other than ``a-z``, ``0-9``, ``_`` or ``-``.
        """
        if not COMPONENT_NAME_PATTERN.fullmatch(value):
            msg = f"component name {value!r} must match {COMPONENT_NAME_PATTERN.pattern}"
            raise ValueError(msg)
        return value

    @field_validator("template")
    @classmethod
    def validate_template(cls, value: str) -> str:
        """Trim surrounding whitespace and reject empty templates.

        Returns:
            The trimmed template.

        Raises:
            ValueError: If the template is empty after trimming.
        """
        stripped = value.strip()
        if not stripped:
            msg = "template must not be empty"
            raise ValueError(msg)
        return stripped


class PromptRecipe(Schema):
    """Selects the components that make up one prompt.

    Components are always assembled as role, policies, task, format. Only ``task`` is required.

    Attributes:
        task: Name of the task component.
        role: Optional name of the role component.
        policies: Names of policy components, in the order they should appear.
        format: Name of the output format component. Defaults to ``markdown``;
            ``None`` leaves the format section out.
        variables: Values for ``{variable}`` fields used by the selected components.
    """

    task: str = Field(min_length=1)
    role: str | None = None
    policies: list[str] = Field(default_factory=list)
    format: str | None = DEFAULT_FORMAT
    variables: dict[str, str] = Field(default_factory=dict)

    @field_validator("policies")
    @classmethod
    def reject_duplicate_policies(cls, value: list[str]) -> list[str]:
        """Reject a policy listed more than once.

        Returns:
            The unchanged list.

        Raises:
            ValueError: If a policy name appears twice.
        """
        duplicates = sorted({name for name in value if value.count(name) > 1})
        if duplicates:
            msg = f"duplicate policies: {duplicates}"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def validate_variables(self) -> Self:
        """Check variable names and cap value length.

        Returns:
            The validated recipe.

        Raises:
            ValueError: If a name is not a plain identifier or a value is too long.
        """
        for name, value in self.variables.items():
            if not _VARIABLE_NAME_PATTERN.fullmatch(name):
                msg = f"variable name {name!r} must be a plain identifier"
                raise ValueError(msg)
            if len(value) > MAX_VARIABLE_LENGTH:
                msg = f"variable {name!r} exceeds {MAX_VARIABLE_LENGTH} characters"
                raise ValueError(msg)
        return self


class BuiltPrompt(Schema):
    """A prompt assembled from components.

    Attributes:
        text: Final prompt text, ready to use as generation instructions.
        components: ``(kind, name)`` of every component used, in prompt order.
        sha256: Hex digest of ``text`` for logging and change tracking.
    """

    text: str
    components: tuple[tuple[PromptKind, str], ...]
    sha256: str
