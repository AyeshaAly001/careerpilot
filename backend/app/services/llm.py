"""One interface over every LLM provider.

Gemini, Groq, OpenRouter and Ollama all speak the OpenAI chat-completions dialect, so a
provider is just a base URL, a key and a model. Calls go to the first configured provider
and fall through to the next on rate limits, outages or timeouts.
"""

import json
import logging
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.tables import LLMCall

log = logging.getLogger("careerpilot.llm")


# Shared, so calls reuse open connections. Retries cover failed connection attempts only.
_http = httpx.Client(transport=httpx.HTTPTransport(retries=2))


class LLMError(Exception):
    """Every configured provider failed, or none is configured."""


class ProviderError(Exception):
    pass


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    model: str
    api_key: str = ""
    json_schema: bool = False  # enforces a schema, not merely "some JSON"


@dataclass
class LLMResult:
    text: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    provider: str = ""
    model: str = ""


def configured_providers() -> list[Provider]:
    s = get_settings()
    known = {
        "gemini": Provider(
            "gemini",
            "https://generativelanguage.googleapis.com/v1beta/openai",
            s.gemini_model,
            s.gemini_api_key,
            json_schema=True,
        ),
        "groq": Provider("groq", "https://api.groq.com/openai/v1", s.groq_model, s.groq_api_key),
        "openrouter": Provider(
            "openrouter", "https://openrouter.ai/api/v1", s.openrouter_model, s.openrouter_api_key
        ),
        "ollama": Provider("ollama", f"{s.ollama_base_url}/v1", s.ollama_model, json_schema=True),
    }
    order = [name.strip() for name in s.llm_providers.split(",") if name.strip()]
    return [
        known[name]
        for name in order
        if name in known
        and known[name].model
        and (known[name].api_key or (name == "ollama" and s.ollama_enabled))
    ]


def _merge_tool_delta(calls: list[dict], delta: dict) -> None:
    """Accumulate streamed tool-call fragments. Some providers omit `index`."""
    index = delta.get("index")
    if index is None:
        known = next((i for i, c in enumerate(calls) if c["id"] == delta.get("id")), None)
        index = known if known is not None else len(calls)
    while len(calls) <= index:
        calls.append({"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
    call = calls[index]
    call["id"] = delta.get("id") or call["id"]
    fn = delta.get("function") or {}
    call["function"]["name"] += fn.get("name") or ""
    call["function"]["arguments"] += fn.get("arguments") or ""
    # Gemini needs its thought signature echoed back on the next turn.
    if delta.get("extra_content"):
        call["extra_content"] = delta["extra_content"]


def _for_provider(messages: list[dict], provider: Provider) -> list[dict]:
    if provider.name == "gemini":
        return messages
    return [
        {
            **m,
            "tool_calls": [
                {k: v for k, v in c.items() if k != "extra_content"} for c in m["tool_calls"]
            ],
        }
        if m.get("tool_calls")
        else m
        for m in messages
    ]


def parse_json(text: str) -> dict:
    """Read the JSON object out of a reply that may include fences or stray prose."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return json.loads(text[start : end + 1])


class LLM:
    def __init__(self, user_id: str | None = None, providers: list[Provider] | None = None):
        self.user_id = user_id
        self.providers = configured_providers() if providers is None else providers

    def stream(
        self,
        messages: list[dict],
        *,
        task: str,
        tools: list[dict] | None = None,
        schema: type[BaseModel] | None = None,
        temperature: float = 0.3,
    ) -> Iterator[str | LLMResult]:
        """Yield text deltas, then one final LLMResult."""
        if not self.providers:
            raise LLMError("No AI provider is configured. Add a key and a model to backend/.env.")
        for provider in self.providers:
            started = False
            try:
                for item in self._attempt(provider, messages, task, tools, schema, temperature):
                    started = True
                    yield item
                return
            except ProviderError as exc:
                log.warning("%s failed for %s: %s", provider.name, task, exc)
                if started:  # half an answer is already on screen; switching would garble it
                    raise LLMError("The AI provider stopped mid-reply. Please try again.") from exc
        raise LLMError("All AI providers are busy or unavailable. Please try again shortly.")

    def complete(self, messages: list[dict], **kwargs) -> LLMResult:
        result = LLMResult()
        for item in self.stream(messages, **kwargs):
            if isinstance(item, LLMResult):
                result = item
        return result

    def structured[T: BaseModel](self, system: str, user: str, schema: type[T], *, task: str) -> T:
        """Get a validated object, giving the model one chance to repair a bad reply."""
        messages = [
            {
                "role": "system",
                "content": f"{system}\n\nReply with one JSON object matching this JSON schema and "
                f"nothing else:\n{json.dumps(schema.model_json_schema())}",
            },
            {"role": "user", "content": user},
        ]
        for attempt in range(2):
            text = self.complete(messages, task=task, schema=schema, temperature=0.1).text
            try:
                return schema.model_validate(parse_json(text))
            except (ValueError, ValidationError) as exc:
                log.warning("invalid %s JSON on attempt %d: %s", task, attempt + 1, exc)
                messages += [
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": f"That was invalid: {exc}\nReturn corrected JSON."},
                ]
        raise LLMError("The AI returned an unusable response. Please try again.")

    def _attempt(self, provider, messages, task, tools, schema, temperature):
        body = {
            "model": provider.model,
            "messages": _for_provider(messages, provider),
            "temperature": temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            body["tools"] = tools
        if schema:
            body["response_format"] = (
                {
                    "type": "json_schema",
                    "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
                }
                if provider.json_schema
                else {"type": "json_object"}
            )
        headers = {"Authorization": f"Bearer {provider.api_key}"} if provider.api_key else {}
        start = time.perf_counter()
        first_token_ms = None
        usage: dict = {}
        error = "stream abandoned"  # overwritten unless the consumer disconnects
        text, calls = [], []
        try:
            settings = get_settings()
            local = provider.name == "ollama"
            silence = settings.ollama_timeout_seconds if local else settings.llm_timeout_seconds
            timeout = httpx.Timeout(silence, connect=10)
            with _http.stream(
                "POST",
                f"{provider.base_url}/chat/completions",
                json=body,
                headers=headers,
                timeout=timeout,
            ) as response:
                if response.status_code != 200:
                    detail = response.read().decode(errors="replace")[:300]
                    raise ProviderError(f"HTTP {response.status_code}: {detail}")
                for line in response.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    event = json.loads(payload)
                    if event.get("error"):
                        raise ProviderError(str(event["error"])[:300])
                    usage = event.get("usage") or usage
                    for choice in event.get("choices") or []:
                        delta = choice.get("delta") or {}
                        for call in delta.get("tool_calls") or []:
                            _merge_tool_delta(calls, call)
                        if delta.get("content"):
                            if first_token_ms is None:
                                first_token_ms = int((time.perf_counter() - start) * 1000)
                            text.append(delta["content"])
                            yield delta["content"]
            if not text and not calls:
                raise ProviderError("empty reply")
            error = None
            for i, call in enumerate(calls):
                call["id"] = call["id"] or f"call_{i}"
            full = re.sub(r"<think>.*?</think>", "", "".join(text), flags=re.DOTALL).strip()
            yield LLMResult(full, calls, provider.name, provider.model)
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            error = f"{type(exc).__name__}: {exc}"
            raise ProviderError(error) from exc
        except ProviderError as exc:
            error = str(exc)
            raise
        finally:
            self._record(
                task=task,
                provider=provider.name,
                model=provider.model,
                ok=error is None,
                error=error,
                prompt_tokens=usage.get("prompt_tokens") or 0,
                completion_tokens=usage.get("completion_tokens") or 0,
                latency_ms=int((time.perf_counter() - start) * 1000),
                first_token_ms=first_token_ms,
            )

    def _record(self, **values) -> None:
        with SessionLocal() as db:
            db.add(LLMCall(user_id=self.user_id, **values))
            db.commit()
