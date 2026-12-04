"""Read and write the model registry as a JSON file."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from model_gateway.application.registry import (
    ModelRegistry,
    ModelRegistryDocument,
    validate_registry_policy,
)

_FILE_MODE = 0o644


class RegistryLoadError(Exception):
    """Raised when the registry file cannot be read or parsed."""


class JsonRegistryStore:
    """:class:`~model_gateway.application.registry_store.RegistryStore` backed by a JSON file."""

    def __init__(self, path: Path) -> None:
        """Initialize the store.

        Args:
            path: Location of the registry file.
        """
        self._path = path

    def load(self) -> ModelRegistryDocument:
        """Read and validate the registry file.

        Schema failures surface as Pydantic ``ValidationError`` and policy failures as
        ``RegistryValidationError``; both propagate unchanged.

        Returns:
            The validated document.

        Raises:
            RegistryLoadError: When the file is missing, unreadable, empty, or not valid JSON.
        """
        if not self._path.is_file():
            msg = f"registry file not found: {self._path}"
            raise RegistryLoadError(msg)

        try:
            raw = self._path.read_text(encoding="utf-8")
        except OSError as exc:
            msg = f"cannot read registry file: {self._path}"
            raise RegistryLoadError(msg) from exc

        if not raw.strip():
            msg = f"registry file is empty: {self._path}"
            raise RegistryLoadError(msg)

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            msg = f"invalid JSON in registry file: {self._path}"
            raise RegistryLoadError(msg) from exc

        document = ModelRegistryDocument.model_validate(data)
        validate_registry_policy(document)
        return document

    def save(self, document: ModelRegistryDocument) -> None:
        """Write the document, replacing the file only once the new content is complete.

        The content goes to a temporary file in the same directory, is flushed to disk,
        and then replaces the target in one step. A crash or power loss mid-write leaves
        the previous file untouched. The file is readable by other users (mode 0644), like
        a file created with default permissions.

        Args:
            document: The document to store.
        """
        content = document.model_dump_json(indent=2, exclude_none=True) + "\n"
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(dir=self._path.parent, suffix=".tmp")
        temp_path = Path(temp_name)
        try:
            _write_and_sync(fd, content)
            temp_path.chmod(_FILE_MODE)
            temp_path.replace(self._path)
        except BaseException:
            temp_path.unlink(missing_ok=True)
            raise


def _write_and_sync(fd: int, content: str) -> None:
    """Write ``content`` to the open file ``fd``, force it to disk, and close it."""
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


def load_model_registry(path: Path) -> ModelRegistry:
    """Read a registry JSON file and return an indexed :class:`ModelRegistry`.

    Args:
        path: Filesystem path to the registry document.

    Returns:
        In-memory registry ready for resolution by provider and id.
    """
    return ModelRegistry(JsonRegistryStore(path).load())
