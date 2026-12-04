"""Tests for the JSON model registry store."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from model_gateway.adapters.outbound.config import JsonRegistryStore, load_model_registry
from model_gateway.adapters.outbound.config.registry_store import RegistryLoadError

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_REGISTRY = REPO_ROOT / "tests" / "fixtures" / "models.json"
CHECKED_IN_REGISTRY = REPO_ROOT / "config" / "models.json"


def _model(model_id: str, **overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "id": model_id,
        "provider": "openai",
        "upstream_model": model_id,
        "capabilities": {"text_generation": True},
    }
    row.update(overrides)
    return row


def _write(path: Path, **document: object) -> Path:
    path.write_text(json.dumps({"schema_version": 2, **document}), encoding="utf-8")
    return path


def test_load_fixture_registry() -> None:
    """A registry file loads and indexes rows with limits, family and pricing."""
    registry = load_model_registry(FIXTURE_REGISTRY)

    entry = registry.get("openai", "fixture-model")

    assert entry.capabilities.text_generation is True
    assert entry.limits.context_window_tokens == 128000
    assert entry.pricing is not None
    assert entry.pricing.output == 4.0
    assert registry.refreshed_at is not None


def test_checked_in_registry_loads() -> None:
    """The catalog shipped in config/ is valid and serves text models."""
    registry = load_model_registry(CHECKED_IN_REGISTRY)

    entries = registry.entries()

    assert entries
    assert all(entry.capabilities.text_generation for entry in entries)


def test_save_then_load_round_trips(tmp_path: Path) -> None:
    """A saved document loads back unchanged."""
    store = JsonRegistryStore(tmp_path / "nested" / "models.json")
    document = JsonRegistryStore(FIXTURE_REGISTRY).load()

    store.save(document)

    assert store.load() == document


def test_save_replaces_file_and_leaves_no_temp_files(tmp_path: Path) -> None:
    """Saving over an existing file replaces it and cleans up its temporary file."""
    path = _write(tmp_path / "models.json", models=[_model("old")])
    store = JsonRegistryStore(path)

    store.save(JsonRegistryStore(FIXTURE_REGISTRY).load())

    assert [entry.id for entry in store.load().models] == ["fixture-model"]
    assert [item.name for item in tmp_path.iterdir()] == ["models.json"]


def test_saved_file_is_readable_by_others(tmp_path: Path) -> None:
    """Saving does not narrow permissions to owner-only (mkstemp's default)."""
    path = tmp_path / "models.json"

    JsonRegistryStore(path).save(JsonRegistryStore(FIXTURE_REGISTRY).load())

    assert path.stat().st_mode & 0o777 == 0o644


def test_checked_in_registry_is_in_saved_format(tmp_path: Path) -> None:
    """Re-saving the shipped catalog changes nothing, so a refresh diff shows only real changes."""
    copy = tmp_path / "models.json"
    JsonRegistryStore(copy).save(JsonRegistryStore(CHECKED_IN_REGISTRY).load())

    assert copy.read_text(encoding="utf-8") == CHECKED_IN_REGISTRY.read_text(encoding="utf-8")


def test_failed_save_keeps_previous_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """If the final replace step fails, the existing file stays intact and no temp file remains."""
    path = _write(tmp_path / "models.json", models=[_model("keep")])
    store = JsonRegistryStore(path)
    document = JsonRegistryStore(FIXTURE_REGISTRY).load()

    def fail_replace(self: Path, target: Path) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(OSError, match="disk full"):
        store.save(document)
    monkeypatch.undo()

    assert [entry.id for entry in store.load().models] == ["keep"]
    assert [item.name for item in tmp_path.iterdir()] == ["models.json"]


def test_duplicate_ids_rejected(tmp_path: Path) -> None:
    """Duplicate (provider, id) pairs fail structural validation."""
    path = _write(tmp_path / "dup.json", models=[_model("same"), _model("same")])

    with pytest.raises(ValidationError):
        load_model_registry(path)


def test_unknown_provider_rejected_by_schema(tmp_path: Path) -> None:
    """Providers without a registry enum entry fail at parse time."""
    path = _write(tmp_path / "anthropic.json", models=[_model("claude", provider="anthropic")])

    with pytest.raises(ValidationError):
        load_model_registry(path)


def test_old_schema_version_rejected(tmp_path: Path) -> None:
    """Files written for another schema version are not silently accepted."""
    path = tmp_path / "old.json"
    path.write_text(json.dumps({"schema_version": 1, "models": [_model("x")]}), encoding="utf-8")

    with pytest.raises(ValidationError):
        load_model_registry(path)


def test_removed_fields_rejected(tmp_path: Path) -> None:
    """Fields dropped in schema 2 (such as deprecated) are errors, not ignored."""
    path = _write(tmp_path / "legacy.json", models=[_model("x", deprecated=True)])

    with pytest.raises(ValidationError):
        load_model_registry(path)


@pytest.mark.parametrize(
    ("content", "message"),
    [("", "empty"), ("{not json", "invalid JSON")],
)
def test_unreadable_content_raises_load_error(tmp_path: Path, content: str, message: str) -> None:
    """Empty and malformed files raise RegistryLoadError."""
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(RegistryLoadError, match=message):
        load_model_registry(path)


def test_missing_registry_file() -> None:
    """Missing paths raise RegistryLoadError."""
    with pytest.raises(RegistryLoadError, match="not found"):
        load_model_registry(REPO_ROOT / "config" / "does-not-exist.json")
