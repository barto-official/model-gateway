"""Load prompt components from a directory of Markdown files."""

from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from model_gateway.application.prompt_catalog import PromptCatalog, PromptCatalogError
from model_gateway.domain.prompts import PromptComponent, PromptKind

_KIND_BY_DIRECTORY = {
    "roles": PromptKind.ROLE,
    "policies": PromptKind.POLICY,
    "tasks": PromptKind.TASK,
    "formats": PromptKind.FORMAT,
}


class PromptLoadError(Exception):
    """Raised when the prompt directory cannot be read or contains invalid prompts."""


def load_prompt_catalog(root: Path) -> PromptCatalog:
    """Read ``roles/``, ``policies/``, ``tasks/`` and ``formats/`` under ``root``.

    The file name without ``.md`` becomes the component name. Missing category directories
    are allowed; other entries are rejected so mistakes are not silently ignored.

    Args:
        root: Directory containing the category folders.

    Returns:
        A validated catalog of all components found.

    Raises:
        PromptLoadError: If ``root`` is missing, a file cannot be read, a name or template is
            invalid, or the catalog is inconsistent.
    """
    if not root.is_dir():
        msg = f"Prompt directory not found: {root}"
        raise PromptLoadError(msg)

    components: list[PromptComponent] = []
    for entry in sorted(root.iterdir()):
        if entry.name.startswith("."):
            continue
        kind = _KIND_BY_DIRECTORY.get(entry.name)
        if kind is None or not entry.is_dir():
            msg = f"Unexpected entry in prompt directory: {entry}"
            raise PromptLoadError(msg)
        components.extend(_load_directory(entry, kind))

    try:
        return PromptCatalog(components)
    except PromptCatalogError as exc:
        msg = f"Invalid prompts in {root}: {exc}"
        raise PromptLoadError(msg) from exc


def _load_directory(directory: Path, kind: PromptKind) -> list[PromptComponent]:
    components: list[PromptComponent] = []
    for path in sorted(directory.iterdir()):
        if path.name.startswith("."):
            continue
        if path.suffix != ".md" or not path.is_file():
            msg = f"Prompt files must be .md files: {path}"
            raise PromptLoadError(msg)
        try:
            template = path.read_text(encoding="utf-8")
            components.append(PromptComponent(kind=kind, name=path.stem, template=template))
        except (OSError, UnicodeDecodeError, ValidationError) as exc:
            msg = f"Cannot load prompt {path}: {exc}"
            raise PromptLoadError(msg) from exc
    return components
