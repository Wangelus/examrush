"""大模型协议适配器抽象基类（适配器模式 Adapter Pattern）。

知识点：为什么要写 BaseAdapter？
- 不同厂商的 HTTP 请求格式不同：
  - OpenAI / DeepSeek / 通义 / 智谱 / Kimi：Authorization: Bearer + /chat/completions
  - Anthropic (Claude)：x-api-key + /messages
  - Google Gemini：x-goog-api-key + /models/{model}:generateContent
- 网关和业务代码只面向 BaseAdapter 编程，换厂商或新增协议时业务代码零修改。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ModelInfo:
    id: str
    supports_vision: bool = False
    input_modalities: list[str] = field(default_factory=lambda: ["text"])


@dataclass
class ImageInput:
    data_bytes: bytes
    mime_type: str = "image/jpeg"
    filename: str = "image.jpg"


@dataclass
class AIResponse:
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


def infer_vision_from_model_id(model_id: str) -> bool:
    """当厂商 /models 未显式返回 input_modalities 字段时的启发式兜底判断。"""
    lower = model_id.lower()
    keywords = (
        "vision",
        "-vl",
        "vl-",
        "4v",
        "gpt-4o",
        "gpt-4.1",
        "claude-3",
        "claude-sonnet-4",
        "claude-opus-4",
        "gemini-",
        "deepseek-v4.1-flash",
        "deepseek-flash",
        "llava",
    )
    return any(k in lower for k in keywords)


class BaseAdapter(ABC):
    @abstractmethod
    def list_models(self) -> list[ModelInfo]:
        """向厂商只读 /models 接口拉取当前可用模型列表（不消耗对话额度）。"""

    @abstractmethod
    def chat(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = True,
    ) -> AIResponse:
        """发送纯文本对话请求。"""

    @abstractmethod
    def chat_with_images(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        images: list[ImageInput],
        json_mode: bool = True,
    ) -> AIResponse:
        """发送多模态图文识别请求。"""
