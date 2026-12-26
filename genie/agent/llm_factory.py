"""Configurable, cached LLM provider factory supporting Groq, Gemini, OpenRouter, and OpenAI.

Reuses a warm client instance per process to avoid cold TLS/client initialization on every turn.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from backend.app.config import get_settings


class LLMNotConfiguredError(RuntimeError):
    """Raised when no API key is configured for the selected LLM provider."""


@dataclass
class LLMStatus:
    configured: bool
    provider: str
    model: str
    message: str


def get_llm_status() -> LLMStatus:
    settings = get_settings()
    provider = settings.llm_provider.strip().lower()

    if provider == "gemini":
        ok = bool(settings.gemini_api_key.strip())
        return LLMStatus(
            configured=ok,
            provider="gemini",
            model=settings.gemini_model,
            message="Ready" if ok else "GEMINI_API_KEY is not set in .env.",
        )
    if provider == "groq":
        ok = bool(settings.groq_api_key.strip())
        return LLMStatus(
            configured=ok,
            provider="groq",
            model=settings.groq_model,
            message="Ready" if ok else "GROQ_API_KEY is not set in .env.",
        )
    if provider == "openrouter":
        ok = bool(settings.openrouter_api_key.strip())
        return LLMStatus(
            configured=ok,
            provider="openrouter",
            model=settings.openrouter_model,
            message="Ready" if ok else "OPENROUTER_API_KEY is not set in .env.",
        )
    if provider == "openai":
        ok = bool(settings.openai_api_key.strip())
        return LLMStatus(
            configured=ok,
            provider="openai",
            model=settings.openai_model,
            message="Ready" if ok else "OPENAI_API_KEY is not set in .env.",
        )

    return LLMStatus(
        configured=False,
        provider=provider,
        model="",
        message=f"Unsupported LLM_PROVIDER '{provider}'. Choose gemini, groq, openrouter, or openai.",
    )


@lru_cache(maxsize=4)
def _cached_llm(provider: str, model: str, api_key: str, base_url: str, temperature: float, timeout: int) -> Any:
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        kwargs: dict[str, Any] = {
            "model": model,
            "google_api_key": api_key,
            "timeout": timeout,
            "streaming": True,
        }
        # Minimize reasoning latency on Gemini 3.x Flash models
        if "3." in model or "3-" in model:
            kwargs["thinking_level"] = "minimal"
        else:
            kwargs["temperature"] = temperature
        return ChatGoogleGenerativeAI(**kwargs)

    if provider == "groq":
        from langchain_groq import ChatGroq

        kwargs = {
            "model": model,
            "api_key": api_key,
            "temperature": temperature,
            "timeout": timeout,
            "streaming": True,
        }
        if "gpt-oss" in model:
            kwargs["reasoning_effort"] = "low"
        return ChatGroq(**kwargs)

    if provider == "openrouter":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model,
            api_key=api_key,
            base_url=base_url,
            temperature=temperature,
            timeout=timeout,
            streaming=True,
        )

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model,
        api_key=api_key,
        temperature=temperature,
        timeout=timeout,
        streaming=True,
    )


def build_chat_llm() -> Any:
    settings = get_settings()
    status = get_llm_status()
    if not status.configured:
        raise LLMNotConfiguredError(
            f"Genie AI LLM is not configured ({status.message}). "
            "Copy .env.example to .env and set GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, or OPENAI_API_KEY."
        )

    if status.provider == "gemini":
        return _cached_llm(
            "gemini", settings.gemini_model, settings.gemini_api_key, "", settings.llm_temperature, settings.llm_timeout_seconds
        )
    if status.provider == "groq":
        return _cached_llm(
            "groq", settings.groq_model, settings.groq_api_key, "", settings.llm_temperature, settings.llm_timeout_seconds
        )
    if status.provider == "openrouter":
        return _cached_llm(
            "openrouter",
            settings.openrouter_model,
            settings.openrouter_api_key,
            settings.openrouter_base_url,
            settings.llm_temperature,
            settings.llm_timeout_seconds,
        )
    return _cached_llm(
        "openai", settings.openai_model, settings.openai_api_key, "", settings.llm_temperature, settings.llm_timeout_seconds
    )
