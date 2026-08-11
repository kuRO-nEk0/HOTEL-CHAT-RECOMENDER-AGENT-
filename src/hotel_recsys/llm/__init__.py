"""LLM access: a single cached client and the prompt templates."""

from .client import generate_json, generate_text, is_available

__all__ = ["is_available", "generate_json", "generate_text"]
