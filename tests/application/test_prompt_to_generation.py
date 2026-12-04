"""End-to-end: build a prompt from the repository prompt files and prepare a generation call."""

from __future__ import annotations

from pathlib import Path

from model_gateway.adapters.outbound.config import (
    GatewaySettings,
    PromptsSettings,
    load_model_registry,
)
from model_gateway.application.model_resolution import TextGenerationCall, prepare_text_generation
from model_gateway.bootstrap import build_prompt_builder
from model_gateway.domain.generation import InputMessage
from model_gateway.domain.prompts import PromptRecipe

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_built_prompt_becomes_request_instructions() -> None:
    builder = build_prompt_builder(
        GatewaySettings(prompts=PromptsSettings(path=REPO_ROOT / "prompts"))
    )
    built = builder.build(
        PromptRecipe(
            role="assistant",
            policies=["concise", "no_guessing"],
            task="summarize",
            variables={"audience": "engineers"},
        )
    )

    registry = load_model_registry(REPO_ROOT / "tests" / "fixtures" / "models.json")
    call = TextGenerationCall(
        provider="openai",
        model_id="fixture-model",
        input=[InputMessage(role="user", content="Long text...")],
        instructions=built.text,
    )
    prepared = prepare_text_generation(registry, call)

    assert prepared.request.instructions == built.text
    assert built.text.startswith("You are a careful assistant")
    assert "for engineers." in built.text
    assert built.text.endswith("where they help.")
