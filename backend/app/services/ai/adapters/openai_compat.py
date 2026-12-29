"""OpenAI 兼容协议适配器（覆盖 DeepSeek / 通义千问 / 智谱 / Kimi / 硅基流动 / OpenRouter / OpenAI / Ollama）。"""
import base64

import httpx

from .base import AIResponse, BaseAdapter, ImageInput, ModelInfo, infer_vision_from_model_id


class OpenAICompatAdapter(BaseAdapter):
    def __init__(self, api_key: str, base_url: str, provider_id: str = "", timeout: float = 60.0):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.provider_id = provider_id
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def list_models(self) -> list[ModelInfo]:
        with httpx.Client(timeout=12.0) as client:
            resp = client.get(f"{self.base_url}/models", headers=self._headers())
            resp.raise_for_status()
            payload = resp.json()

        raw_list = payload.get("data", payload if isinstance(payload, list) else [])
        models: list[ModelInfo] = []
        for item in raw_list:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            mid = str(item["id"])
            # 优先读取厂商显式返回的 input_modalities（如 DeepSeek/OpenRouter 支持该字段）
            modalities = item.get("input_modalities")
            if isinstance(modalities, list) and modalities:
                norm_mods = [str(m).lower() for m in modalities]
                supports_vision = "image" in norm_mods
            else:
                supports_vision = infer_vision_from_model_id(mid)
                norm_mods = ["text", "image"] if supports_vision else ["text"]
            models.append(ModelInfo(id=mid, supports_vision=supports_vision, input_modalities=norm_mods))
        return models

    def _post_chat(self, body: dict, allow_fallback_no_json_mode: bool = True) -> AIResponse:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(f"{self.base_url}/chat/completions", headers=self._headers(), json=body)
            # 若部分模型不支持 response_format=json_object，自动降级去掉该字段重试一次
            if resp.status_code == 400 and allow_fallback_no_json_mode and "response_format" in body:
                retry_body = {k: v for k, v in body.items() if k != "response_format"}
                resp = client.post(f"{self.base_url}/chat/completions", headers=self._headers(), json=retry_body)
            resp.raise_for_status()
            data = resp.json()

        choices = data.get("choices") or []
        content = choices[0]["message"]["content"] if choices else ""
        usage = data.get("usage") or {}
        return AIResponse(
            content=content or "",
            model=str(data.get("model") or body["model"]),
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
        )

    def chat(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = True,
    ) -> AIResponse:
        body: dict = {
            "model": model,
            "temperature": 0.3,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        return self._post_chat(body)

    def chat_with_images(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        images: list[ImageInput],
        json_mode: bool = True,
    ) -> AIResponse:
        user_parts: list[dict] = [{"type": "text", "text": user_prompt}]
        for img in images:
            b64 = base64.b64encode(img.data_bytes).decode("ascii")
            user_parts.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{img.mime_type};base64,{b64}"},
                }
            )
        body: dict = {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_parts},
            ],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        return self._post_chat(body)
