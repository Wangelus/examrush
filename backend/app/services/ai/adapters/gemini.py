"""Google Gemini 原生协议适配器（REST v1beta）。"""
import base64

import httpx

from .base import AIResponse, BaseAdapter, ImageInput, ModelInfo


class GeminiAdapter(BaseAdapter):
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        timeout: float = 60.0,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }

    def list_models(self) -> list[ModelInfo]:
        with httpx.Client(timeout=12.0) as client:
            resp = client.get(f"{self.base_url}/models", headers=self._headers())
            resp.raise_for_status()
            payload = resp.json()

        models: list[ModelInfo] = []
        for item in payload.get("models", []):
            methods = item.get("supportedGenerationMethods") or []
            if "generateContent" not in methods:
                continue
            name = str(item.get("name") or "").removeprefix("models/")
            if name:
                models.append(ModelInfo(id=name, supports_vision=True, input_modalities=["text", "image"]))
        return models

    def _post_generate(self, model: str, system_prompt: str, parts: list[dict], json_mode: bool) -> AIResponse:
        clean_model = model.removeprefix("models/")
        body: dict = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0.3},
        }
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"

        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/models/{clean_model}:generateContent",
                headers=self._headers(),
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()

        candidates = data.get("candidates") or []
        out_parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        text = "".join(p.get("text", "") for p in out_parts)
        usage = data.get("usageMetadata") or {}
        return AIResponse(
            content=text,
            model=clean_model,
            prompt_tokens=int(usage.get("promptTokenCount") or 0),
            completion_tokens=int(usage.get("candidatesTokenCount") or 0),
        )

    def chat(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = True,
    ) -> AIResponse:
        return self._post_generate(model, system_prompt, [{"text": user_prompt}], json_mode)

    def chat_with_images(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        images: list[ImageInput],
        json_mode: bool = True,
    ) -> AIResponse:
        parts: list[dict] = [{"text": user_prompt}]
        for img in images:
            parts.append(
                {
                    "inline_data": {
                        "mime_type": img.mime_type,
                        "data": base64.b64encode(img.data_bytes).decode("ascii"),
                    }
                }
            )
        return self._post_generate(model, system_prompt, parts, json_mode)
