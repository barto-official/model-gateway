"""Prompt component loading from the filesystem."""

from model_gateway.adapters.outbound.prompts.loader import PromptLoadError, load_prompt_catalog

__all__ = [
    "PromptLoadError",
    "load_prompt_catalog",
]
