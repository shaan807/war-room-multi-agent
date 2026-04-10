import hashlib
import os
import sys
import time
from importlib import import_module
from typing import Any, List, Optional

# Module-level response cache: key = sha256(model|system|prompt)[:16]
_LLM_CACHE: dict = {}

_MAX_RETRIES = 3
_RETRY_BASE_SLEEP = 1.0  # seconds; actual sleep = base * 2^attempt


def _cache_key(prompt: str, model: str, system_prompt: str) -> str:
    raw = f"{model}|{system_prompt}|{prompt}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _run_with_retry(llm: Any, messages: List[Any], key: str, provider: str) -> str:
    """Invoke an LLM client with retry + exponential backoff. Caches on success."""
    last_exc: Exception = RuntimeError("No attempts made")
    for attempt in range(_MAX_RETRIES):
        try:
            response = llm.invoke(messages)
            result = (response.content or "No LLM content returned.").strip()
            _LLM_CACHE[key] = result
            return result
        except Exception as exc:
            last_exc = exc
            if attempt < _MAX_RETRIES - 1:
                sleep_s = _RETRY_BASE_SLEEP * (2 ** attempt)
                print(
                    f"[llm_retry] attempt {attempt + 1} failed ({exc}); "
                    f"retrying in {sleep_s:.1f}s",
                    file=sys.stderr,
                )
                time.sleep(sleep_s)
    return f"LLM fallback after {_MAX_RETRIES} retries ({provider}): {last_exc}"


def run_llm(
    prompt: str,
    model: Optional[str] = None,
    system_prompt: Optional[str] = None,
    temperature: float = 0.2,
) -> str:
    """Run an LLM call via LangChain with retry + exponential backoff.

    Args:
        prompt:        The user-facing prompt to send.
        model:         Override the default model (env: CLAUDE_MODEL / OPENAI_MODEL).
        system_prompt: Override the default system prompt.
        temperature:   Sampling temperature — set per call-site for agent role:
                       0.1  precise JSON output       (SRE, coordinator validation)
                       0.2  analytical narratives     (data analyst, risk critic)
                       0.3  structured evaluation     (PM)
                       0.4  empathetic framing        (marketing)
                       0.5  natural language          (executive briefing)

    Responses are cached in-memory by (model, system_prompt, prompt) hash to avoid
    redundant API calls within the same process.
    """
    anthropic_key = os.getenv("ANTHROPIC_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")
    if anthropic_key:
        active_model = model or os.getenv("CLAUDE_MODEL", "claude-3-5-sonnet-latest")
    else:
        active_model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    active_system = system_prompt or "You are a concise launch war-room analyst."

    key = _cache_key(prompt, active_model, active_system)
    if key in _LLM_CACHE:
        print(f"[llm_cache] hit {key}", file=sys.stderr)
        return _LLM_CACHE[key]

    messages_mod = import_module("langchain_core.messages")
    SystemMessage = getattr(messages_mod, "SystemMessage")
    HumanMessage = getattr(messages_mod, "HumanMessage")
    messages = [SystemMessage(content=active_system), HumanMessage(content=prompt)]

    if anthropic_key:
        ChatAnthropic = getattr(import_module("langchain_anthropic"), "ChatAnthropic")
        llm = ChatAnthropic(
            anthropic_api_key=anthropic_key,
            model=active_model,
            temperature=temperature,
            max_tokens=700,
        )
        return _run_with_retry(llm, messages, key, "Anthropic")

    if openai_key:
        ChatOpenAI = getattr(import_module("langchain_openai"), "ChatOpenAI")
        llm = ChatOpenAI(
            api_key=openai_key,
            model=active_model,
            temperature=temperature,
            max_tokens=700,
        )
        return _run_with_retry(llm, messages, key, "OpenAI")

    return "No LLM key detected; using deterministic local analysis."
