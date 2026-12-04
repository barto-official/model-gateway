"""HTTP tests for POST /v1/registry/refresh."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from tests.doubles.catalog import FakeModelIdLister

from model_gateway.adapters.outbound.catalog import LiteLLMSource, ModelsDevSource
from model_gateway.adapters.outbound.config import (
    JsonRegistryStore,
    load_model_registry,
    load_settings,
)
from model_gateway.adapters.outbound.config.settings import OpenAISettings, RegistrySettings
from model_gateway.application.backend_registry import InferenceBackendRegistry
from model_gateway.application.catalog import RefreshModelRegistry
from model_gateway.application.generate_via_registry import GenerateViaRegistryUseCase
from model_gateway.application.registry import RegistryProvider
from model_gateway.application.registry_holder import RegistryHolder
from model_gateway.application.runtime import GatewayRuntime
from model_gateway.bootstrap import create_app
from model_gateway.domain.errors import UpstreamError

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
SOURCES = FIXTURES / "catalog_sources"
OPENAI_IDS = {
    "gpt-5.4-mini",
    "gpt-5-pro",
    "gpt-4o",
    "gpt-5.3-codex",
    "text-embedding-3-small",
    "gpt-not-in-sources",
}


def _serving(path: Path, *, status: int = 200) -> httpx.AsyncClient:
    body = path.read_bytes()
    return httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _request: httpx.Response(status, content=body))
    )


def _app(catalog_file: Path, *, litellm_status: int = 200, lister: FakeModelIdLister) -> FastAPI:
    # Real sources (reading the fixture files) and the real JSON store; only OpenAI is faked.
    holder = RegistryHolder(load_model_registry(catalog_file))
    backends = InferenceBackendRegistry()
    refresh = RefreshModelRegistry(
        provider=RegistryProvider.OPENAI,
        model_ids=lister,
        litellm=LiteLLMSource(_serving(SOURCES / "litellm.json", status=litellm_status)),
        models_dev=ModelsDevSource(_serving(SOURCES / "models_dev.json")),
        store=JsonRegistryStore(catalog_file),
        holder=holder,
    )
    runtime = GatewayRuntime(
        registry_holder=holder,
        inference_backends=backends,
        generate_via_registry=GenerateViaRegistryUseCase(holder, backends),
        refresh_registry=refresh,
    )
    return create_app(load_settings(environment="http-test"), runtime=runtime)


@pytest.fixture
def catalog_file(tmp_path: Path) -> Path:
    path = tmp_path / "models.json"
    path.write_bytes((FIXTURES / "models.json").read_bytes())
    return path


def test_refresh_replaces_catalog_file_and_endpoints(catalog_file: Path) -> None:
    """Only the current text model survives; the file and GET /v1/models show it."""
    client = TestClient(_app(catalog_file, lister=FakeModelIdLister(OPENAI_IDS)))

    response = client.post("/v1/registry/refresh")

    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["added"], body["removed"]) == (
        1,
        ["gpt-5.4-mini"],
        ["fixture-model"],
    )
    assert body["updated"] == []
    listed = [model["id"] for model in client.get("/v1/models").json()["data"]]
    assert listed == ["gpt-5.4-mini"]
    saved = json.loads(catalog_file.read_text(encoding="utf-8"))
    assert [model["id"] for model in saved["models"]] == ["gpt-5.4-mini"]
    assert saved["models"][0]["pricing"] == {"input": 0.75, "output": 4.5, "cached_input": 0.075}


def test_second_refresh_reports_no_changes(catalog_file: Path) -> None:
    """Refreshing again from the same data changes nothing."""
    client = TestClient(_app(catalog_file, lister=FakeModelIdLister(OPENAI_IDS)))
    client.post("/v1/registry/refresh")

    body = client.post("/v1/registry/refresh").json()

    assert (body["added"], body["removed"], body["updated"]) == ([], [], [])


def test_source_outage_is_502_and_keeps_catalog(catalog_file: Path) -> None:
    """A failed download returns a problem response and changes nothing."""
    before = catalog_file.read_bytes()
    client = TestClient(
        _app(catalog_file, litellm_status=503, lister=FakeModelIdLister(OPENAI_IDS))
    )

    response = client.post("/v1/registry/refresh")

    assert response.status_code == 502
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "catalog_source_unavailable"
    assert catalog_file.read_bytes() == before
    assert client.get("/v1/models/openai/fixture-model").status_code == 200


def test_rejected_openai_key_is_502(catalog_file: Path) -> None:
    """OpenAI refusing the key surfaces as the usual upstream error."""
    lister = FakeModelIdLister(error=UpstreamError("Incorrect API key", code="upstream_auth"))
    client = TestClient(_app(catalog_file, lister=lister))

    response = client.post("/v1/registry/refresh")

    assert response.status_code == 502
    assert response.json()["code"] == "upstream_auth"


@pytest.fixture
def default_app(catalog_file: Path) -> Iterator[TestClient]:
    settings = load_settings(
        environment="http-test",
        registry=RegistrySettings(path=catalog_file),
        openai=OpenAISettings(api_key=None),
    )
    with TestClient(create_app(settings)) as client:
        yield client


def test_default_wiring_without_api_key_is_503(default_app: TestClient) -> None:
    """Without an OpenAI key the refresh is refused before any download."""
    response = default_app.post("/v1/registry/refresh")

    assert response.status_code == 503
    assert response.json()["code"] == "provider_not_configured"


def test_default_wiring_with_api_key_starts_and_stops(catalog_file: Path) -> None:
    """With a key, startup opens the download and OpenAI clients without any network call."""
    settings = load_settings(
        environment="http-test",
        registry=RegistrySettings(path=catalog_file),
        openai=OpenAISettings(api_key=SecretStr("sk-test-key")),
    )
    app = create_app(settings)

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200

    runtime: GatewayRuntime = app.state.runtime
    assert len(runtime.closers) == 2
