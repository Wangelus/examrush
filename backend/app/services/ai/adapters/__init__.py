from .anthropic import AnthropicAdapter
from .base import AIResponse, BaseAdapter, ImageInput, ModelInfo
from .gemini import GeminiAdapter
from .mock import MockAdapter
from .openai_compat import OpenAICompatAdapter


def create_adapter(protocol: str, api_key: str, base_url: str, provider_id: str = "") -> BaseAdapter:
    if protocol == "mock":
        return MockAdapter()
    if protocol == "anthropic":
        return AnthropicAdapter(api_key=api_key, base_url=base_url)
    if protocol == "gemini":
        return GeminiAdapter(api_key=api_key, base_url=base_url)
    return OpenAICompatAdapter(api_key=api_key, base_url=base_url, provider_id=provider_id)


__all__ = [
    "AIResponse",
    "AnthropicAdapter",
    "BaseAdapter",
    "GeminiAdapter",
    "ImageInput",
    "MockAdapter",
    "ModelInfo",
    "OpenAICompatAdapter",
    "create_adapter",
]
