"""Tests for loading prompt files."""

from __future__ import annotations

from pathlib import Path

import pytest

from model_gateway.adapters.outbound.prompts import PromptLoadError, load_prompt_catalog
from model_gateway.domain.prompts import PromptKind

REPO_PROMPTS = Path(__file__).resolve().parents[3] / "prompts"


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_loads_components_by_folder_and_file_stem(tmp_path: Path) -> None:
    _write(tmp_path, "roles/analyst.md", "\nYou analyze.\n")
    _write(tmp_path, "policies/safe.md", "Be safe.")
    catalog = load_prompt_catalog(tmp_path)
    assert catalog.get(PromptKind.ROLE, "analyst").template == "You analyze."
    assert catalog.names(PromptKind.POLICY) == ["safe"]


def test_repository_prompts_are_valid() -> None:
    catalog = load_prompt_catalog(REPO_PROMPTS)
    assert "markdown" in catalog.names(PromptKind.FORMAT)


def test_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(PromptLoadError, match="not found"):
        load_prompt_catalog(tmp_path / "nope")


@pytest.mark.parametrize(
    ("relative", "text", "message"),
    [
        ("misc/a.md", "x", "Unexpected entry"),
        ("roles/a.txt", "x", ".md files"),
        ("roles/Bad Name.md", "x", "Cannot load"),
        ("roles/empty.md", "  \n", "Cannot load"),
        ("tasks/bad.md", "{a.b}", "Invalid prompts"),
    ],
)
def test_invalid_files_are_rejected(tmp_path: Path, relative: str, text: str, message: str) -> None:
    _write(tmp_path, relative, text)
    with pytest.raises(PromptLoadError, match=message):
        load_prompt_catalog(tmp_path)


def test_non_utf8_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "roles" / "a.md"
    path.parent.mkdir()
    path.write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(PromptLoadError, match="Cannot load"):
        load_prompt_catalog(tmp_path)
