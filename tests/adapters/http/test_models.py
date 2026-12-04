"""HTTP tests for the model catalog endpoints."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from model_gateway.adapters.outbound.config import load_model_registry, load_settings
from model_gateway.application.registry import (
    ModelCapabilities,
    ModelRegistry,
    ModelRegistryDocument,
    RegistryModelEntry,
    RegistryProvider,
)
from model_gateway.application.runtime import GatewayRuntime
from model_gateway.bootstrap import create_app

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_REGISTRY = REPO_ROOT / "tests" / "fixtures" / "models.json"


@pytest.fixture
def client() -> TestClient:
    settings = load_settings(environment="http-test")
    app = create_app(settings, model_registry=load_model_registry(FIXTURE_REGISTRY))
    return TestClient(app)


def test_list_models_returns_catalog(client: TestClient) -> None:
    """GET /v1/models returns every catalog row with capabilities, limits and pricing."""
    response = client.get("/v1/models")

    assert response.status_code == 200
    [model] = response.json()["data"]
    assert model["id"] == "fixture-model"
    assert model["provider"] == "openai"
    assert model["capabilities"]["text_generation"] is True
    assert model["capabilities"]["vision"] is False
    assert model["limits"]["max_output_tokens"] == 16384
    assert model["pricing"] == {"input": 1.0, "output": 4.0, "cached_input": None}


def test_get_model_returns_one(client: TestClient) -> None:
    """GET /v1/models/{provider}/{id} returns the matching row."""
    response = client.get("/v1/models/openai/fixture-model")

    assert response.status_code == 200
    assert response.json()["display_name"] == "Fixture model"


@pytest.mark.parametrize(
    "path",
    ["/v1/models/openai/missing", "/v1/models/anthropic/fixture-model"],
)
def test_get_unknown_model_is_problem_404(client: TestClient, path: str) -> None:
    """Unknown models, including unknown providers, return a 404 problem detail."""
    response = client.get(path)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    problem = response.json()
    assert problem["code"] == "model_not_found"
    assert problem["instance"] == path


def test_endpoints_follow_registry_replacement() -> None:
    """After the registry is replaced, the endpoints serve the new catalog."""
    settings = load_settings(environment="http-test")
    app = create_app(settings, model_registry=load_model_registry(FIXTURE_REGISTRY))
    client = TestClient(app)
    runtime: GatewayRuntime = app.state.runtime
    replacement = RegistryModelEntry(
        id="replacement",
        provider=RegistryProvider.OPENAI,
        upstream_model="replacement",
        capabilities=ModelCapabilities(text_generation=True),
    )
    runtime.registry_holder.replace(ModelRegistry(ModelRegistryDocument(models=[replacement])))

    listed = [model["id"] for model in client.get("/v1/models").json()["data"]]

    assert listed == ["replacement"]
    assert client.get("/v1/models/openai/fixture-model").status_code == 404


def test_default_app_serves_checked_in_catalog() -> None:
    """Without overrides, the app loads config/models.json at startup."""
    client = TestClient(create_app(load_settings(environment="http-test")))

    response = client.get("/v1/models")

    assert response.status_code == 200
    assert response.json()["data"]
