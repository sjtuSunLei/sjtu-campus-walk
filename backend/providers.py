import os
from dataclasses import dataclass
from typing import Any, Literal, Protocol
from urllib.parse import urlsplit

import httpx

Message = dict[str, Any]


class ProviderError(Exception):
    """Safe public failure; never contains upstream credentials or response bodies."""


class Provider(Protocol):
    name: Literal["openai_compatible"]

    async def complete(self, messages: list[Message]) -> str: ...
    async def tool_turn(self, messages: list[Message], tools: list[dict]) -> dict: ...


@dataclass(frozen=True)
class LLMSettings:
    base_url: str = ""
    api_key: str = ""
    model: str = ""

    @classmethod
    def from_env(cls):
        return cls(*(os.getenv(key, "").strip() for key in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL")))


class CompatibleProvider:
    name: Literal["openai_compatible"] = "openai_compatible"

    def __init__(self, settings: LLMSettings, client: httpx.AsyncClient):
        self.settings = settings
        self.client = client

    async def complete(self, messages: list[Message]) -> str:
        try:
            response = await self.client.post(
                self.settings.base_url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.api_key}"},
                json={"model": self.settings.model, "messages": messages, "max_tokens": 600},
            )
            response.raise_for_status()
            reply = response.json()["choices"][0]["message"]["content"]
            if not isinstance(reply, str) or not reply.strip():
                raise ValueError("empty reply")
            return reply.strip()[:1200]
        except httpx.TimeoutException:
            raise ProviderError("模型响应超时，请稍后重试。") from None
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("模型服务暂时不可用，请稍后重试或检查后端配置。") from None

    async def tool_turn(self, messages, tools):
        try:
            response = await self.client.post(
                self.settings.base_url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.api_key}"},
                json={
                    "model": self.settings.model,
                    "messages": messages,
                    "tools": tools,
                    "tool_choice": "auto",
                    "max_tokens": 900,
                },
            )
            response.raise_for_status()
            message = response.json()["choices"][0]["message"]
            if not isinstance(message, dict) or message.get("role") != "assistant":
                raise ValueError("invalid tool message")
            if message.get("tool_calls") is not None and not isinstance(message["tool_calls"], list):
                raise ValueError("invalid tool calls")
            if message.get("content") is not None and not isinstance(message["content"], str):
                raise ValueError("invalid content")
            return message
        except httpx.TimeoutException:
            raise ProviderError("模型响应超时，请稍后重试。") from None
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("模型工具调用暂时不可用，请稍后重试。") from None


def make_provider(settings: LLMSettings, client: httpx.AsyncClient) -> Provider:
    if not all((settings.base_url, settings.api_key, settings.model)):
        missing = [name for name, value in (
            ('LLM_BASE_URL', settings.base_url),
            ('LLM_API_KEY', settings.api_key),
            ('LLM_MODEL', settings.model),
        ) if not value]
        raise ProviderError('模型配置缺失：' + '、'.join(missing))
    url = urlsplit(settings.base_url)
    if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError("LLM_BASE_URL must be an HTTP(S) API base URL without credentials, query or fragment")
    return CompatibleProvider(settings, client)
