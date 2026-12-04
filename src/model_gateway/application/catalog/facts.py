"""What one catalog source says about one model."""

from __future__ import annotations

from datetime import date

from pydantic import Field

from model_gateway.domain.schema import Schema


class ModelFacts(Schema):
    """Model metadata reported by a single source, in gateway units.

    Every field is optional: ``None`` means the source does not say, which is different
    from ``False``. Deciding which source wins for each field is the catalog policy's job,
    not the source adapter's.

    Attributes:
        display_name: Human-readable model name.
        description: Short description of the model.
        family: Model family (for example ``gpt-mini``).
        knowledge_cutoff: Training data cutoff, ``YYYY-MM`` or ``YYYY-MM-DD``.
        release_date: First public release, ``YYYY-MM`` or ``YYYY-MM-DD``.
        text_model: Whether the model generates text through a chat-style API.
        deprecated: Whether the source marks the model as deprecated.
        shutdown_date: When the provider stops serving the model.
        context_window_tokens: Whole context window (input plus output).
        max_input_tokens: Input-only limit, when the source reports one.
        max_output_tokens: Output limit.
        streaming: Supports streamed responses.
        system_instructions: Accepts system instructions.
        tool_calling: Supports function or tool calling.
        structured_output: Supports JSON schema outputs.
        vision: Accepts image input.
        reasoning: Is a reasoning model.
        audio_input: Accepts audio input.
        audio_output: Produces audio output.
        batch: Available through the provider's batch API.
        input_price: USD per million input tokens.
        output_price: USD per million output tokens.
        cached_input_price: USD per million cached input tokens.
    """

    display_name: str | None = None
    description: str | None = None
    family: str | None = None
    knowledge_cutoff: str | None = None
    release_date: str | None = None
    text_model: bool | None = None
    deprecated: bool | None = None
    shutdown_date: date | None = None
    context_window_tokens: int | None = Field(default=None, gt=0)
    max_input_tokens: int | None = Field(default=None, gt=0)
    max_output_tokens: int | None = Field(default=None, gt=0)
    streaming: bool | None = None
    system_instructions: bool | None = None
    tool_calling: bool | None = None
    structured_output: bool | None = None
    vision: bool | None = None
    reasoning: bool | None = None
    audio_input: bool | None = None
    audio_output: bool | None = None
    batch: bool | None = None
    input_price: float | None = Field(default=None, ge=0)
    output_price: float | None = Field(default=None, ge=0)
    cached_input_price: float | None = Field(default=None, ge=0)
