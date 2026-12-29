"""AI 统一网关（BYOK 个人自备密钥 · BFF 后端安全代理）。

核心职责：
1. 按用户完全隔离的 BYOK 配置持久化：每位用户独立保存至 backend/data/user_ai_configs/user_{id}.json
   （已加入 .gitignore），学生自备 Key 自费 Token，绝不共享或消耗管理员/他人额度，接口永远只吐出掩码 Key；
2. 24 小时模型列表缓存：运行时向 /models 刷新，旧模型下线自动回退推荐模型；
3. 每日配额限制 + 审计日志（ai_call_log）：防刷爆个人账单、记录 Token 消耗；
4. 视觉能力降级链：主厂商支持看图 → 直接用；不支持 → 检查个人备用 vision_api_key → 仍无则友好提示降级；
5. 无 Key 优雅降级 & Mock 演示模式：没配 Key 不影响系统其他功能，开启 Mock 模式可零成本完整演示。
"""
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...config import BASE_DIR, settings
from ...models import AICallLog
from .adapters import AIResponse, ImageInput, ModelInfo, create_adapter
from .detector import ProbeResult, pick_best_model, probe_provider
from .prompts import (
    AIQuestionDraft,
    SYSTEM_PROMPT_BASE,
    build_generate_prompt,
    build_vision_extract_prompt,
    parse_ai_questions_json,
)
from .registry import load_registry

AI_SETTINGS_PATH = BASE_DIR / "data" / "ai_settings.json"
USER_AI_CONFIG_DIR = BASE_DIR / "data" / "user_ai_configs"
MODEL_CACHE_TTL_HOURS = 24
MAX_MATERIAL_CHARS = 12000


class AIRuntimeConfig(BaseModel):
    mock_mode: bool = False
    api_key: str = ""
    base_url: str = ""
    provider_id: str = ""
    provider_name: str = ""
    protocol: str = "openai_compat"
    text_model: str = ""
    vision_model: str = ""
    supports_vision: bool = False
    supports_json_mode: bool = True
    cached_models: list[dict[str, Any]] = Field(default_factory=list)
    models_cached_at: str = ""
    # 备用看图厂商（主厂商不支持看图时的降级链第二环）
    vision_api_key: str = ""
    vision_base_url: str = ""
    vision_provider_id: str = ""
    vision_protocol: str = "openai_compat"
    vision_fallback_model: str = ""
    # 配额与远程注册表地址
    daily_limit_per_user: int = Field(default=30, ge=1, le=500)
    registry_update_url: str = ""


def mask_api_key(key: str) -> str:
    """将 API Key 脱敏为 sk-****abcd，绝不向前端暴露明文。"""
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 8:
        return "****"
    return f"{k[:4]}****{k[-4:]}"


def sanitize_error(exc: Exception, secrets: list[str]) -> str:
    """清理错误文本中可能意外带出的 Key 片段，避免泄露到日志或前端。"""
    msg = str(exc)
    for sec in secrets:
        s = (sec or "").strip()
        if len(s) >= 6:
            msg = msg.replace(s, mask_api_key(s))
    msg = re.sub(r"sk-[a-zA-Z0-9_-]{10,}", "sk-****", msg)
    msg = re.sub(r"AIza[a-zA-Z0-9_-]{10,}", "AIza****", msg)
    return msg[:300]


def get_user_config_path(user_id: int | None = None) -> Path:
    """每个用户拥有完全独立的 BYOK 密钥配置文件，防止学生之间或学生与管理员串用 Key。"""
    if user_id is None:
        return AI_SETTINGS_PATH
    return USER_AI_CONFIG_DIR / f"user_{int(user_id)}.json"


def load_ai_config(user_id: int | None = None, allow_env_fallback: bool = False) -> AIRuntimeConfig:
    """加载指定用户的个人 BYOK 配置；仅管理员允许在未配置个人文件时回退读取服务端 .env。"""
    path = get_user_config_path(user_id)
    data: dict[str, Any] = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    elif allow_env_fallback and AI_SETTINGS_PATH.exists():
        # 兼容旧版单文件管理员配置平滑迁移
        try:
            data = json.loads(AI_SETTINGS_PATH.read_text(encoding="utf-8"))
        except Exception:
            data = {}

    cfg = AIRuntimeConfig.model_validate(data)
    if allow_env_fallback:
        if not cfg.api_key and settings.ai_api_key:
            cfg.api_key = settings.ai_api_key
        if not cfg.base_url and settings.ai_base_url:
            cfg.base_url = settings.ai_base_url
        if not cfg.vision_api_key and settings.ai_vision_api_key:
            cfg.vision_api_key = settings.ai_vision_api_key
        if not cfg.registry_update_url and settings.ai_registry_update_url:
            cfg.registry_update_url = settings.ai_registry_update_url
    if "daily_limit_per_user" not in data:
        cfg.daily_limit_per_user = settings.ai_daily_limit_per_user
    return cfg


def save_ai_config(cfg: AIRuntimeConfig, user_id: int | None = None) -> None:
    path = get_user_config_path(user_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(cfg.model_dump_json(indent=2), encoding="utf-8")


def _is_cache_expired(cached_at: str) -> bool:
    if not cached_at:
        return True
    try:
        dt = datetime.fromisoformat(cached_at)
        return datetime.now() - dt > timedelta(hours=MODEL_CACHE_TTL_HOURS)
    except ValueError:
        return True


def refresh_models_for_config(
    cfg: AIRuntimeConfig,
    force: bool = False,
    user_id: int | None = None,
) -> AIRuntimeConfig:
    """刷新厂商最新模型列表并缓存 24 小时；若旧模型下线则自动回退推荐模型。"""
    if cfg.mock_mode:
        mock_models = create_adapter("mock", "", "").list_models()
        cfg.provider_id = "mock"
        cfg.provider_name = "离线 Mock 演示模式"
        cfg.protocol = "mock"
        cfg.cached_models = [
            {"id": m.id, "supports_vision": m.supports_vision, "input_modalities": m.input_modalities}
            for m in mock_models
        ]
        cfg.text_model = "mock-text-v1"
        cfg.vision_model = "mock-vision-v1"
        cfg.supports_vision = True
        cfg.models_cached_at = datetime.now().isoformat(timespec="seconds")
        return cfg

    if not cfg.api_key:
        return cfg
    if not force and cfg.cached_models and not _is_cache_expired(cfg.models_cached_at):
        return cfg

    probe: ProbeResult = probe_provider(cfg.api_key, base_url=cfg.base_url, provider_id=cfg.provider_id)
    if not probe.ok:
        return cfg

    cfg.provider_id = probe.provider_id
    cfg.provider_name = probe.provider_name
    cfg.protocol = probe.protocol
    cfg.base_url = probe.base_url
    cfg.supports_json_mode = probe.supports_json_mode
    cfg.cached_models = [
        {"id": m.id, "supports_vision": m.supports_vision, "input_modalities": m.input_modalities}
        for m in probe.models
    ]
    model_ids = {m.id for m in probe.models}
    if not cfg.text_model or cfg.text_model not in model_ids:
        cfg.text_model = probe.recommended_text_model
    if not cfg.vision_model or cfg.vision_model not in model_ids:
        cfg.vision_model = probe.recommended_vision_model
    cfg.supports_vision = bool(cfg.vision_model)
    cfg.models_cached_at = datetime.now().isoformat(timespec="seconds")
    save_ai_config(cfg, user_id=user_id)
    return cfg


def get_user_daily_usage(db: Session, user_id: int) -> int:
    start_of_day = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return int(
        db.scalar(
            select(func.count())
            .select_from(AICallLog)
            .where(AICallLog.user_id == user_id, AICallLog.created_at >= start_of_day)
        )
        or 0
    )


def _check_quota(db: Session, user_id: int, cfg: AIRuntimeConfig) -> None:
    used = get_user_daily_usage(db, user_id)
    if used >= cfg.daily_limit_per_user:
        raise ValueError(f"今日 AI 调用已达上限（{used}/{cfg.daily_limit_per_user} 次），请明日再试")


def get_ai_status(db: Session, user_id: int, is_admin: bool = False) -> dict[str, Any]:
    cfg = load_ai_config(user_id=user_id, allow_env_fallback=is_admin)
    reg = load_registry()
    used_today = get_user_daily_usage(db, user_id)

    if cfg.mock_mode:
        cfg = refresh_models_for_config(cfg, force=False, user_id=user_id)
        mode = "mock"
        enabled = True
        has_vision = True
    elif cfg.api_key:
        mode = "live"
        enabled = True
        has_vision = bool(cfg.vision_model or cfg.vision_api_key)
    else:
        mode = "disabled"
        enabled = False
        has_vision = False

    return {
        "enabled": enabled,
        "mode": mode,
        "billing_mode": "byok",
        "mock_mode": cfg.mock_mode,
        "provider_id": cfg.provider_id,
        "provider_name": cfg.provider_name or ("未配置个人 Key" if mode == "disabled" else cfg.provider_id),
        "protocol": cfg.protocol,
        "base_url": cfg.base_url,
        "masked_api_key": mask_api_key(cfg.api_key),
        "masked_vision_api_key": mask_api_key(cfg.vision_api_key),
        "text_model": cfg.text_model,
        "vision_model": cfg.vision_model or cfg.vision_fallback_model,
        "capabilities": {
            "text": enabled and bool(cfg.text_model or cfg.mock_mode),
            "vision": enabled and has_vision,
            "json_mode": cfg.supports_json_mode,
        },
        "models": cfg.cached_models,
        "models_cached_at": cfg.models_cached_at,
        "daily_limit": cfg.daily_limit_per_user,
        "used_today": used_today,
        "remaining_today": max(0, cfg.daily_limit_per_user - used_today),
        "registry_version": reg.version,
        "registry_update_url": cfg.registry_update_url if is_admin else "",
    }


def _log_call(
    db: Session,
    user_id: int,
    action: str,
    provider: str,
    model: str,
    resp: AIResponse | None = None,
    error: str = "",
) -> None:
    db.add(
        AICallLog(
            user_id=user_id,
            action=action,
            provider=provider,
            model=resp.model if resp else model,
            prompt_tokens=resp.prompt_tokens if resp else 0,
            completion_tokens=resp.completion_tokens if resp else 0,
            success=not bool(error),
            error=error,
        )
    )
    db.commit()


def generate_questions_via_ai(
    db: Session,
    user_id: int,
    material_text: str,
    count: int = 5,
    types: list[str] | None = None,
    is_admin: bool = False,
) -> tuple[list[AIQuestionDraft], dict[str, Any]]:
    """通过个人 BYOK AI 网关生成结构化变式题目（含配额检查、防注入包装、JSON 校验、审计日志）。"""
    cfg = load_ai_config(user_id=user_id, allow_env_fallback=is_admin)
    if not cfg.mock_mode and not cfg.api_key:
        raise ValueError("尚未配置个人 API Key（请在「我的 API Key 设置」填入自己的 Key，或先开启「离线 Mock 演示模式」体验）")

    _check_quota(db, user_id, cfg)

    text = material_text.strip()
    if len(text) < 10:
        raise ValueError("学习资料内容太短（至少需要 10 个字）")
    if len(text) > MAX_MATERIAL_CHARS:
        text = text[:MAX_MATERIAL_CHARS]

    cfg = refresh_models_for_config(cfg, force=False, user_id=user_id)
    if not cfg.mock_mode and not cfg.text_model:
        raise ValueError("当前厂商尚未选择可用文本模型，请在设置页点击「自动识别并拉取模型」")

    adapter = create_adapter(
        "mock" if cfg.mock_mode else cfg.protocol,
        api_key=cfg.api_key,
        base_url=cfg.base_url,
        provider_id=cfg.provider_id,
    )
    provider_label = "mock" if cfg.mock_mode else (cfg.provider_name or cfg.provider_id or "custom")
    model_name = "mock-text-v1" if cfg.mock_mode else cfg.text_model
    user_prompt = build_generate_prompt(text, count=count, types=types or [])

    try:
        resp = adapter.chat(
            model=model_name,
            system_prompt=SYSTEM_PROMPT_BASE,
            user_prompt=user_prompt,
            json_mode=cfg.supports_json_mode,
        )
        drafts, dropped = parse_ai_questions_json(resp.content)
        _log_call(db, user_id, "generate", provider_label, model_name, resp=resp)
        return drafts, {
            "provider": provider_label,
            "model": resp.model,
            "prompt_tokens": resp.prompt_tokens,
            "completion_tokens": resp.completion_tokens,
            "dropped_invalid": dropped,
        }
    except Exception as exc:
        clean_err = sanitize_error(exc, [cfg.api_key, cfg.vision_api_key])
        _log_call(db, user_id, "generate", provider_label, model_name, error=clean_err)
        raise ValueError(f"AI 出题失败：{clean_err}") from exc


def extract_questions_from_images_via_ai(
    db: Session,
    user_id: int,
    images: list[ImageInput],
    extra_note: str = "",
    is_admin: bool = False,
) -> tuple[list[AIQuestionDraft], dict[str, Any]]:
    """通过个人 BYOK AI 视觉能力从图片/扫描 PDF 抽取题目（支持主厂商 → 备用看图厂商降级链）。"""
    cfg = load_ai_config(user_id=user_id, allow_env_fallback=is_admin)
    if not cfg.mock_mode and not cfg.api_key and not cfg.vision_api_key:
        raise ValueError("尚未配置个人 API Key（请在「我的 API Key 设置」填入支持看图的 Key，或开启「离线 Mock 演示模式」）")

    _check_quota(db, user_id, cfg)
    if not images:
        raise ValueError("未收到可识别的图片")

    # 决定使用哪一套看图通道（能力降级链）
    if cfg.mock_mode:
        protocol = "mock"
        api_key = ""
        base_url = ""
        provider_id = "mock"
        provider_label = "mock"
        model_name = "mock-vision-v1"
        json_mode = True
    else:
        cfg = refresh_models_for_config(cfg, force=False, user_id=user_id)
        if cfg.api_key and cfg.vision_model:
            protocol = cfg.protocol
            api_key = cfg.api_key
            base_url = cfg.base_url
            provider_id = cfg.provider_id
            provider_label = cfg.provider_name or cfg.provider_id
            model_name = cfg.vision_model
            json_mode = cfg.supports_json_mode
        elif cfg.vision_api_key:
            # 降级链第 2 环：路由到个人备用看图专用 Key
            if not cfg.vision_fallback_model:
                v_probe = probe_provider(cfg.vision_api_key, base_url=cfg.vision_base_url, provider_id=cfg.vision_provider_id)
                if not v_probe.ok or not v_probe.recommended_vision_model:
                    raise ValueError("备用看图 Key 探测失败或未找到支持看图的模型，请检查配置")
                cfg.vision_provider_id = v_probe.provider_id
                cfg.vision_protocol = v_probe.protocol
                cfg.vision_base_url = v_probe.base_url
                cfg.vision_fallback_model = v_probe.recommended_vision_model
                save_ai_config(cfg, user_id=user_id)
            protocol = cfg.vision_protocol
            api_key = cfg.vision_api_key
            base_url = cfg.vision_base_url
            provider_id = cfg.vision_provider_id
            provider_label = f"{cfg.vision_provider_id}(备用视觉)"
            model_name = cfg.vision_fallback_model
            json_mode = protocol != "anthropic"
        else:
            raise ValueError(
                "当前主厂商模型暂不支持看图识别，且未配置备用看图 Key。"
                "请改用文字版资料，或在「AI 网关设置」补充支持视觉的模型/备用 Key。"
            )

    adapter = create_adapter(protocol, api_key=api_key, base_url=base_url, provider_id=provider_id)
    user_prompt = build_vision_extract_prompt(extra_note)

    try:
        resp = adapter.chat_with_images(
            model=model_name,
            system_prompt=SYSTEM_PROMPT_BASE,
            user_prompt=user_prompt,
            images=images,
            json_mode=json_mode,
        )
        drafts, dropped = parse_ai_questions_json(resp.content)
        _log_call(db, user_id, "vision", provider_label, model_name, resp=resp)
        return drafts, {
            "provider": provider_label,
            "model": resp.model,
            "prompt_tokens": resp.prompt_tokens,
            "completion_tokens": resp.completion_tokens,
            "dropped_invalid": dropped,
        }
    except Exception as exc:
        clean_err = sanitize_error(exc, [cfg.api_key, cfg.vision_api_key])
        _log_call(db, user_id, "vision", provider_label, model_name, error=clean_err)
        raise ValueError(f"AI 看图识题失败：{clean_err}") from exc
