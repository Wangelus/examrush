"""Anthropic (Claude) 原生协议适配器。"""
import base64

import httpx

from .base import AIResponse, BaseAdapter, ImageInput, ModelInfo


class AnthropicAdapter(BaseAdapter):
    def __init__(self, api_key: str, base_url: str = "https://api.anthropic.com/v1", timeout: float = 60.0):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }

    def list_models(self) -> list[ModelInfo]:
        with httpx.Client(timeout=12.0) as client:
            resp = client.get(f"{self.base_url}/models", headers=self._headers())
            resp.raise_for_status()
            payload = resp.json()
        models: list[ModelInfo] = []
        for item in payload.get("data", []):
            mid = str(item.get("id") or "")
            if mid:
                models.append(ModelInfo(id=mid, supports_vision=True, input_modalities=["text", "image"]))
        return models

    def _post_messages(self, model: str, system_prompt: str, user_content: object) -> AIResponse:
        body = {
            "model": model,
            "max_tokens": 4096,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_content}],
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(f"{self.base_url}/messages", headers=self._headers(), json=body)
            resp.raise_for_status()
            data = resp.json()

        blocks = data.get("content") or []
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        usage = data.get("usage") or {}
        return AIResponse(
            content=text,
            model=str(data.get("model") or model),
            prompt_tokens=int(usage.get("input_tokens") or 0),
            completion_tokens=int(usage.get("output_tokens") or 0),
        )

    def chat(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = True,
    ) -> AIResponse:
        return self._post_messages(model, system_prompt, user_prompt)

    def chat_with_images(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        images: list[ImageInput],
        json_mode: bool = True,
    ) -> AIResponse:
        parts: list[dict] = []
        for img in images:
            parts.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": img.mime_type,
                        "data": base64.b64encode(img.data_bytes).decode("ascii"),
                    },
                }
            )
        parts.append({"type": "text", "text": user_prompt})
        return self._post_messages(model, system_prompt, parts)
