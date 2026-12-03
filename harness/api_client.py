"""OpenAI-compatible & Ollama model client utilities (Python stdlib only).

Handles real-world free-tier API nuances:
  - Automatic .env file loading (no python-dotenv required)
  - Provider presets (Groq, Google Gemini OpenAI endpoint, OpenRouter, OpenAI, Ollama)
  - Automatic retry with exponential backoff + Retry-After header support for HTTP 429 / 5xx
  - Safe error reporting (never exposes API keys in exception messages)
  - Unified token/call usage tracking across all model clients
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "env_key": "GROQ_API_KEY",
        "default_model": "llama-3.1-8b-instant",
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "env_key": "GEMINI_API_KEY",
        "default_model": "gemini-2.0-flash",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "env_key": "OPENROUTER_API_KEY",
        "default_model": "qwen/qwen-2.5-coder-32b-instruct:free",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "env_key": "OPENAI_API_KEY",
        "default_model": "gpt-4o-mini",
    },
}


@dataclass
class UsageStats:
    """Cumulative token and API call statistics for a model client."""

    api_calls: int = 0
    retries: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_tokens_only: bool = False
    latencies_sec: list[float] = field(default_factory=list)

    def record(
        self,
        prompt_text: str,
        completion_text: str,
        usage: dict[str, Any] | None = None,
        latency_sec: float = 0.0,
    ) -> None:
        self.api_calls += 1
        self.latencies_sec.append(round(latency_sec, 4))
        if usage and (
            usage.get("prompt_tokens") is not None
            or usage.get("completion_tokens") is not None
        ):
            p_tok = int(usage.get("prompt_tokens") or 0)
            c_tok = int(usage.get("completion_tokens") or 0)
            t_tok = int(usage.get("total_tokens") or (p_tok + c_tok))
        else:
            # Conservative ~4 chars per token fallback when backend omits usage.
            self.estimated_tokens_only = True
            p_tok = max(1, len(prompt_text) // 4)
            c_tok = max(1, len(completion_text) // 4) if completion_text else 0
            t_tok = p_tok + c_tok
        self.prompt_tokens += p_tok
        self.completion_tokens += c_tok
        self.total_tokens += t_tok

    def to_dict(self) -> dict[str, Any]:
        return {
            "api_calls": self.api_calls,
            "retries": self.retries,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "estimated_tokens_only": self.estimated_tokens_only,
            "total_latency_sec": round(sum(self.latencies_sec), 3),
        }


def load_dotenv(dotenv_path: str | Path = ".env", override: bool = False) -> dict[str, str]:
    """Minimal .env parser using only the Python standard library."""
    path = Path(dotenv_path)
    loaded: dict[str, str] = {}
    if not path.is_file():
        return loaded

    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        loaded[key] = value
        if override or key not in os.environ:
            os.environ[key] = value
    return loaded


def _sanitize_error_text(text: str, secret: str) -> str:
    """Ensure API keys never leak into logs or exception tracebacks."""
    if secret and secret in text:
        return text.replace(secret, "[REDACTED]")
    return text


class UsageTrackingWrapper:
    """Wraps any client exposing .complete(prompt, max_new_tokens) to track usage."""

    def __init__(self, inner: Any):
        self.inner = inner
        self.stats = getattr(inner, "stats", UsageStats())

    def complete(self, prompt: str, max_new_tokens: int) -> str:
        t0 = time.perf_counter()
        output = self.inner.complete(prompt, max_new_tokens)
        dt = time.perf_counter() - t0
        if not hasattr(self.inner, "stats"):
            self.stats.record(prompt, output, usage=None, latency_sec=dt)
        return output


class OpenAICompatibleClient:
    """Stdlib client for OpenAI-compatible /chat/completions endpoints.

    Works with Groq, Google Gemini OpenAI endpoint, OpenRouter, OpenAI, vLLM,
    LM Studio, and Ollama's /v1 endpoint without any third-party SDK.
    """

    RETRYABLE_HTTP_CODES = {408, 429, 500, 502, 503, 504}

    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str = "https://api.groq.com/openai/v1",
        temperature: float = 0.2,
        top_p: float = 0.9,
        timeout: int = 120,
        max_retries: int = 4,
        base_backoff_sec: float = 1.5,
        min_request_interval_sec: float = 0.0,
        extra_headers: dict[str, str] | None = None,
        sleep_fn=time.sleep,
    ):
        if not api_key or not api_key.strip():
            raise ValueError(
                "Missing API key. Set LLM_API_KEY (or GROQ_API_KEY / GEMINI_API_KEY / "
                "OPENROUTER_API_KEY / OPENAI_API_KEY) in your environment or .env file."
            )
        self.model = model
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.top_p = top_p
        self.timeout = timeout
        self.max_retries = max_retries
        self.base_backoff_sec = base_backoff_sec
        self.min_request_interval_sec = min_request_interval_sec
        self.extra_headers = dict(extra_headers or {})
        self._sleep = sleep_fn
        self._last_request_ts = 0.0
        self.stats = UsageStats()

    def _throttle_if_needed(self) -> None:
        if self.min_request_interval_sec <= 0:
            return
        elapsed = time.perf_counter() - self._last_request_ts
        remaining = self.min_request_interval_sec - elapsed
        if remaining > 0 and self._last_request_ts > 0:
            self._sleep(remaining)

    def _compute_backoff(self, attempt: int, headers: Any = None) -> float:
        if headers is not None:
            retry_after = headers.get("Retry-After") or headers.get("retry-after")
            if retry_after:
                try:
                    return max(0.5, min(float(retry_after), 60.0))
                except ValueError:
                    pass
        return min(self.base_backoff_sec * (2 ** attempt), 30.0)

    def complete(self, prompt: str, max_new_tokens: int) -> str:
        url = (
            self.base_url
            if self.base_url.endswith("/chat/completions")
            else f"{self.base_url}/chat/completions"
        )
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_new_tokens,
            "temperature": self.temperature,
            "top_p": self.top_p,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": "mini-coding-agent-harness/0.1",
            **self.extra_headers,
        }
        body_bytes = json.dumps(payload).encode("utf-8")

        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._throttle_if_needed()
            request = urllib.request.Request(
                url,
                data=body_bytes,
                headers=headers,
                method="POST",
            )
            t0 = time.perf_counter()
            self._last_request_ts = t0
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.loads(response.read().decode("utf-8"))
                latency = time.perf_counter() - t0
                content = self._extract_content(data)
                self.stats.record(
                    prompt_text=prompt,
                    completion_text=content,
                    usage=data.get("usage"),
                    latency_sec=latency,
                )
                return content
            except urllib.error.HTTPError as exc:
                raw_body = exc.read().decode("utf-8", errors="replace")
                safe_body = _sanitize_error_text(raw_body, self.api_key)
                if exc.code in (401, 403):
                    raise RuntimeError(
                        f"API authentication failed (HTTP {exc.code}) for {url}. "
                        "Check your API key in .env (never commit .env to git)."
                    ) from exc
                if exc.code in self.RETRYABLE_HTTP_CODES and attempt < self.max_retries:
                    self.stats.retries += 1
                    wait = self._compute_backoff(attempt, getattr(exc, "headers", None))
                    self._sleep(wait)
                    last_error = exc
                    continue
                raise RuntimeError(
                    f"API request failed with HTTP {exc.code} at {url}: {safe_body[:500]}"
                ) from exc
            except urllib.error.URLError as exc:
                if attempt < self.max_retries:
                    self.stats.retries += 1
                    self._sleep(self._compute_backoff(attempt))
                    last_error = exc
                    continue
                raise RuntimeError(
                    f"Network error contacting {url}: {exc.reason}"
                ) from exc

        raise RuntimeError(f"API request exhausted retries: {last_error}")

    @staticmethod
    def _extract_content(data: dict[str, Any]) -> str:
        choices = data.get("choices") or []
        if not choices:
            if data.get("error"):
                raise RuntimeError(f"API error: {data['error']}")
            return ""
        message = choices[0].get("message") or {}
        content = message.get("content", "")
        if isinstance(content, list):
            parts = []
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    parts.append(str(block.get("text", "")))
                elif isinstance(block, str):
                    parts.append(block)
            return "".join(parts)
        return str(content or "")


def resolve_api_config(
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    dotenv_path: str | Path = ".env",
) -> dict[str, str]:
    """Resolve provider/model/base_url/api_key from explicit args, env vars, and .env."""
    load_dotenv(dotenv_path, override=False)

    chosen_provider = (provider or os.environ.get("LLM_PROVIDER", "")).strip().lower()
    if not chosen_provider:
        for name, preset in PROVIDER_PRESETS.items():
            if os.environ.get(preset["env_key"]):
                chosen_provider = name
                break
    preset = PROVIDER_PRESETS.get(chosen_provider, {})

    resolved_base_url = (
        base_url
        or os.environ.get("LLM_BASE_URL")
        or preset.get("base_url")
        or "https://api.groq.com/openai/v1"
    )
    resolved_model = (
        model
        or os.environ.get("LLM_MODEL")
        or preset.get("default_model")
        or "llama-3.1-8b-instant"
    )
    resolved_key = (
        api_key
        or os.environ.get("LLM_API_KEY")
        or (os.environ.get(preset["env_key"]) if preset.get("env_key") else None)
        or os.environ.get("GROQ_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("OPENROUTER_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or ""
    )
    return {
        "provider": chosen_provider or "openai-compatible",
        "base_url": resolved_base_url,
        "model": resolved_model,
        "api_key": resolved_key,
    }


def build_model_client(
    backend: str = "ollama",
    model: str | None = None,
    host: str = "http://127.0.0.1:11434",
    base_url: str | None = None,
    api_key: str | None = None,
    provider: str | None = None,
    temperature: float = 0.2,
    top_p: float = 0.9,
    timeout: int = 120,
    min_request_interval_sec: float = 0.0,
    dotenv_path: str | Path = ".env",
):
    """Factory returning a usage-tracked Ollama or OpenAI-compatible client."""
    backend_norm = (backend or "ollama").strip().lower()
    if backend_norm == "ollama":
        from mini_coding_agent import OllamaModelClient

        client = OllamaModelClient(
            model=model or os.environ.get("OLLAMA_MODEL", "qwen3.5:4b"),
            host=host,
            temperature=temperature,
            top_p=top_p,
            timeout=timeout,
        )
        return UsageTrackingWrapper(client)

    if backend_norm in {"openai", "api", "groq", "gemini", "openrouter"}:
        effective_provider = provider or (backend_norm if backend_norm in PROVIDER_PRESETS else None)
        cfg = resolve_api_config(
            provider=effective_provider,
            model=model,
            base_url=base_url,
            api_key=api_key,
            dotenv_path=dotenv_path,
        )
        return OpenAICompatibleClient(
            model=cfg["model"],
            api_key=cfg["api_key"],
            base_url=cfg["base_url"],
            temperature=temperature,
            top_p=top_p,
            timeout=timeout,
            min_request_interval_sec=min_request_interval_sec,
        )

    raise ValueError(f"Unsupported backend: {backend!r}. Use 'ollama' or 'openai'.")
