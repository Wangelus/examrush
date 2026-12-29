"""厂商注册表管理 + 远程安全更新与一键回滚。

安全防护（对应技术方案 5.3）：
1. 远程更新 URL 必须使用 https://（防止中间人篡改）；
2. 每个厂商的 base_url 必须是 https://（本地 Ollama 除外）；
3. 域名白名单校验：如果远程文件把某个厂商指向了陌生的未知域名（可能是钓鱼服务器想偷 Key），
   默认直接拒绝并列出待确认域名，必须管理员显式确认后才允许写入；
4. 严格 Pydantic 结构校验 + 覆盖前自动备份，支持一键回滚。
"""
import json
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from ...config import BASE_DIR

BUILTIN_REGISTRY_PATH = Path(__file__).resolve().parent / "providers.json"
OVERRIDE_REGISTRY_PATH = BASE_DIR / "data" / "providers_override.json"
BACKUP_REGISTRY_PATH = BASE_DIR / "data" / "providers_backup.json"

LOCAL_HOSTS = {"127.0.0.1", "localhost"}


class ProviderSpec(BaseModel):
    id: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=100)
    protocol: Literal["openai_compat", "anthropic", "gemini"]
    base_url: str
    key_prefixes: list[str] = Field(default_factory=list)
    priority: int = 10
    preferred_text_models: list[str] = Field(default_factory=list)
    preferred_vision_models: list[str] = Field(default_factory=list)
    supports_json_mode: bool = True


class ProviderRegistryData(BaseModel):
    version: str
    updated_at: str = ""
    providers: list[ProviderSpec]


def _load_builtin_data() -> ProviderRegistryData:
    raw = json.loads(BUILTIN_REGISTRY_PATH.read_text(encoding="utf-8"))
    return ProviderRegistryData.model_validate(raw)


def get_trusted_hosts() -> set[str]:
    """内置注册表中所有合法主机名构成默认域名白名单。"""
    builtin = _load_builtin_data()
    hosts: set[str] = set()
    for p in builtin.providers:
        host = (urlparse(p.base_url).hostname or "").lower()
        if host:
            hosts.add(host)
    return hosts


def load_registry() -> ProviderRegistryData:
    """优先加载已校验通过的远程更新版；若不存在或损坏则回退到内置版本。"""
    if OVERRIDE_REGISTRY_PATH.exists():
        try:
            raw = json.loads(OVERRIDE_REGISTRY_PATH.read_text(encoding="utf-8"))
            return ProviderRegistryData.model_validate(raw)
        except Exception:
            pass
    return _load_builtin_data()


def validate_registry_payload(
    raw_data: dict,
    allow_untrusted_domains: bool = False,
) -> tuple[ProviderRegistryData, list[str]]:
    """校验远程注册表结构、HTTPS 协议以及域名白名单。"""
    parsed = ProviderRegistryData.model_validate(raw_data)
    if not parsed.providers:
        raise ValueError("注册表 providers 列表不能为空")

    trusted_hosts = get_trusted_hosts()
    untrusted_hosts: list[str] = []

    for p in parsed.providers:
        u = urlparse(p.base_url)
        host = (u.hostname or "").lower()
        if not host:
            raise ValueError(f"厂商 {p.id} 的 base_url 缺少主机名：{p.base_url}")
        if u.scheme != "https" and host not in LOCAL_HOSTS:
            raise ValueError(f"安全策略拒绝非 HTTPS 地址：{p.id} -> {p.base_url}")
        if host not in trusted_hosts and host not in LOCAL_HOSTS:
            untrusted_hosts.append(f"{p.id} ({host})")

    if untrusted_hosts and not allow_untrusted_domains:
        return parsed, untrusted_hosts
    return parsed, []


def apply_registry_update(raw_data: dict, allow_untrusted_domains: bool = False) -> dict:
    """校验并应用新注册表，更新前自动备份当前生效版本。"""
    parsed, untrusted = validate_registry_payload(raw_data, allow_untrusted_domains=allow_untrusted_domains)
    if untrusted:
        return {
            "updated": False,
            "requires_confirmation": True,
            "untrusted_domains": untrusted,
            "version": parsed.version,
            "message": "检测到不在白名单中的新域名，为防止 API Key 被劫持，请核实后勾选确认再更新。",
        }

    OVERRIDE_REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    current = load_registry()
    BACKUP_REGISTRY_PATH.write_text(current.model_dump_json(indent=2), encoding="utf-8")
    OVERRIDE_REGISTRY_PATH.write_text(parsed.model_dump_json(indent=2), encoding="utf-8")
    return {
        "updated": True,
        "requires_confirmation": False,
        "untrusted_domains": [],
        "version": parsed.version,
        "provider_count": len(parsed.providers),
        "message": f"注册表已更新至版本 {parsed.version}（共 {len(parsed.providers)} 家厂商）",
    }


def fetch_and_update_registry(url: str, allow_untrusted_domains: bool = False) -> dict:
    """从远程 HTTPS URL 拉取注册表并执行安全校验与更新。"""
    u = urlparse(url.strip())
    if u.scheme != "https":
        raise ValueError("远程注册表地址必须使用 https:// 协议")

    with httpx.Client(timeout=15.0) as client:
        resp = client.get(url.strip())
        resp.raise_for_status()
        raw_data = resp.json()

    return apply_registry_update(raw_data, allow_untrusted_domains=allow_untrusted_domains)


def rollback_registry() -> dict:
    """一键回滚到上一版本（或内置默认注册表）。"""
    if BACKUP_REGISTRY_PATH.exists():
        raw = json.loads(BACKUP_REGISTRY_PATH.read_text(encoding="utf-8"))
        parsed = ProviderRegistryData.model_validate(raw)
        OVERRIDE_REGISTRY_PATH.write_text(parsed.model_dump_json(indent=2), encoding="utf-8")
        BACKUP_REGISTRY_PATH.unlink(missing_ok=True)
        return {"rolled_back": True, "version": parsed.version, "message": f"已回滚至上一版本 {parsed.version}"}

    if OVERRIDE_REGISTRY_PATH.exists():
        OVERRIDE_REGISTRY_PATH.unlink(missing_ok=True)
    builtin = _load_builtin_data()
    return {"rolled_back": True, "version": builtin.version, "message": f"已恢复内置默认注册表 {builtin.version}"}
