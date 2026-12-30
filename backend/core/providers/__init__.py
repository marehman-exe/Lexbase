# Factory — reads LLM_PROVIDER from config and returns the right implementation.
# This is the only place in the codebase that knows all three providers exist.

from core.config import settings
from core.llm_provider import LLMProvider

_VALID = ("groq", "openrouter", "ollama", "disabled")


def resolve_provider_name(override: str | None = None) -> str:
    """Resolve and validate the effective LLM provider name against server policy."""
    provider = (override or settings.llm_provider).lower().strip()
    if provider not in _VALID:
        raise ValueError(
            f"Unknown LLM provider '{provider}'. Valid values: {', '.join(_VALID)}"
        )

    is_prod = settings.environment.strip().lower() == "production"
    default_provider = settings.llm_provider.strip().lower()

    if is_prod:
        if provider == "ollama" and not settings.allow_ollama_in_production:
            raise PermissionError("Local Ollama provider is disabled in production")
        if override and provider != default_provider:
            if provider == "openrouter" and not settings.allow_openrouter_fallback:
                raise PermissionError(
                    "Switching to OpenRouter is disabled unless ALLOW_OPENROUTER_FALLBACK=true"
                )
            if provider not in {"openrouter", "ollama"} and provider != default_provider:
                raise PermissionError("Provider override is not permitted in production")

    return provider


def get_llm_provider(override: str | None = None) -> LLMProvider:
    """Return the configured LLM provider instance after policy checks."""
    provider = resolve_provider_name(override)

    if provider == "disabled":
        raise RuntimeError("AI generation is disabled by server configuration")

    if provider == "groq":
        from core.providers.groq_provider import GroqProvider
        return GroqProvider()

    if provider == "openrouter":
        from core.providers.openrouter_provider import OpenRouterProvider
        return OpenRouterProvider()

    if provider == "ollama":
        from core.providers.ollama_provider import OllamaProvider
        return OllamaProvider()

    raise ValueError(f"Unknown LLM provider '{provider}'")
