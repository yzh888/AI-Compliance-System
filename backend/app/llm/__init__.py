from ..config import settings
from .client import LLMCall, LLMClient, LLMError, current_trace
from .mock import MockLLMClient, mock_handler
from .openai_compat import OpenAICompatClient

__all__ = ["LLMCall", "LLMClient", "LLMError", "current_trace", "mock_handler", "create_llm_client"]


def create_llm_client() -> LLMClient:
    if settings.llm_provider == "openai":
        return OpenAICompatClient(settings.llm_base_url, settings.llm_api_key,
                                  settings.llm_model, settings.llm_timeout_s,
                                  disable_thinking=settings.llm_disable_thinking,
                                  max_tokens=settings.llm_max_tokens,
                                  max_concurrency=settings.llm_max_concurrency)
    return MockLLMClient()
