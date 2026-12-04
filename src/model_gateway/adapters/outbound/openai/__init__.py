"""OpenAI adapters: Responses text generation and the Models API."""

from model_gateway.adapters.outbound.openai.adapter import (
    OpenAIInferenceBackend,
    create_openai_backend,
    create_openai_client,
)
from model_gateway.adapters.outbound.openai.mapping import (
    exception_to_gateway_error,
    to_generation_response,
    to_responses_create_kwargs,
)
from model_gateway.adapters.outbound.openai.models import OpenAIModelLister

__all__ = [
    "OpenAIInferenceBackend",
    "OpenAIModelLister",
    "create_openai_backend",
    "create_openai_client",
    "exception_to_gateway_error",
    "to_generation_response",
    "to_responses_create_kwargs",
]
