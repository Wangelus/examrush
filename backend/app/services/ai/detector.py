"""多厂商自动识别与模型发现模块。

识别策略（对应技术方案 5.3）：
1. 管理员显式填写了 Base URL → 优先匹配注册表中的对应厂商，未命中则按自定义 OpenAI 兼容端点处理；
2. 管理员只填了 API Key：
   - 先看唯一特征前缀：sk-ant- → Anthropic，AIza → Gemini，sk-or- → OpenRouter；
   - 对于多家共用的 sk- 前缀，按 priority 排序（DeepSeek 排第 1）依次探测只读 `/models` 接口；
3. 探测成功后，从实时返回的模型列表中按偏好与 input_modalities 自动挑选推荐文本模型与看图模型。
"""
from dataclasses import dataclass, field
from urllib.parse import urlparse

from .adapters import ModelInfo, create_adapter
from .registry import ProviderRegistryData, ProviderSpec, load_registry


@dataclass
class ProbeResult:
    ok: bool
    provider_id: str = ""
    provider_name: str = ""
    protocol: str = ""
    base_url: str = ""
    models: list[ModelInfo] = field(default_factory=list)
    recommended_text_model: str = ""
    recommended_vision_model: str = ""
    supports_text: bool = False
    supports_vision: bool = False
    supports_json_mode: bool = True
    message: str = ""


def pick_best_model(
    models: list[ModelInfo],
    preferred: list[str],
    require_vision: bool = False,
) -> str:
    pool = [m for m in models if (not require_vision or m.supports_vision)]
    if not pool:
        return ""
    for pat in preferred:
        pat_low = pat.lower()
        for m in pool:
            if m.id.lower() == pat_low or pat_low in m.id.lower():
                return m.id
    return pool[0].id


def select_candidates(
    api_key: str,
    base_url: str,
    provider_id: str,
    registry: ProviderRegistryData,
) -> list[ProviderSpec]:
    """根据用户填写的 Key / Base URL / 厂商 ID 生成按优先级排序的候选探测列表。"""
    key = api_key.strip()
    url = base_url.strip().rstrip("/")
    sorted_providers = sorted(registry.providers, key=lambda p: p.priority)

    # 1. 指定了厂商 ID
    if provider_id:
        matched = [p for p in sorted_providers if p.id == provider_id]
        if matched:
            spec = matched[0]
            if url:
                return [spec.model_copy(update={"base_url": url})]
            return [spec]

    # 2. 填写了自定义 Base URL：先按域名匹配协议，否则当通用 OpenAI 兼容
    if url:
        target_host = (urlparse(url).hostname or "").lower()
        for p in sorted_providers:
            if (urlparse(p.base_url).hostname or "").lower() == target_host:
                return [p.model_copy(update={"base_url": url})]
        return [
            ProviderSpec(
                id="custom",
                name=f"自定义兼容端点 ({target_host or 'custom'})",
                protocol="openai_compat",
                base_url=url,
                supports_json_mode=True,
            )
        ]

    # 3. 根据唯一前缀直接锁定
    unique_prefix_map = [
        ("sk-ant-", "anthropic"),
        ("AIza", "gemini"),
        ("sk-or-", "openrouter"),
    ]
    for prefix, pid in unique_prefix_map:
        if key.startswith(prefix):
            exact = [p for p in sorted_providers if p.id == pid]
            if exact:
                return exact

    # 4. 通用 sk- 或其他格式：按 priority 排序（DeepSeek 优先）探测所有 OpenAI 兼容厂商
    if key.startswith("sk-"):
        return [p for p in sorted_providers if p.protocol == "openai_compat" and p.id != "ollama"]

    # 5. 无明显前缀（如智谱 Key 通常形如 id.secret）：智谱优先，再试 DeepSeek 等
    zhipu_first = sorted(
        [p for p in sorted_providers if p.id != "ollama"],
        key=lambda p: (0 if p.id == "zhipu" else 1, p.priority),
    )
    return zhipu_first


def probe_provider(
    api_key: str,
    base_url: str = "",
    provider_id: str = "",
    registry: ProviderRegistryData | None = None,
) -> ProbeResult:
    """用只读 `/models` 接口探测并自动匹配厂商与可用模型。"""
    key = api_key.strip()
    if not key:
        return ProbeResult(ok=False, message="请先输入 API Key")

    reg = registry or load_registry()
    candidates = select_candidates(key, base_url, provider_id, reg)

    last_error = ""
    for spec in candidates:
        adapter = create_adapter(spec.protocol, api_key=key, base_url=spec.base_url, provider_id=spec.id)
        try:
            models = adapter.list_models()
        except Exception as exc:
            last_error = f"{spec.name}: {type(exc).__name__}"
            continue

        if not models:
            # 某些中转站 /models 为空但返回 200，退回首选模型名
            models = [ModelInfo(id=m, supports_vision=False) for m in spec.preferred_text_models[:2]]

        text_model = pick_best_model(models, spec.preferred_text_models, require_vision=False)
        vision_model = pick_best_model(models, spec.preferred_vision_models, require_vision=True)

        return ProbeResult(
            ok=True,
            provider_id=spec.id,
            provider_name=spec.name,
            protocol=spec.protocol,
            base_url=spec.base_url,
            models=models,
            recommended_text_model=text_model,
            recommended_vision_model=vision_model,
            supports_text=bool(text_model),
            supports_vision=bool(vision_model),
            supports_json_mode=spec.supports_json_mode,
            message=f"已自动匹配为 {spec.name}，发现 {len(models)} 个模型",
        )

    return ProbeResult(
        ok=False,
        message=f"自动探测未匹配到可用厂商（最后尝试：{last_error or '无'}），请检查 Key 是否正确或手动指定 Base URL。",
    )
