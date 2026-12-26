"""Réglages de l'assistant IA : fournisseur, adresse, clé et modèle.

Deux formats d'échange suffisent à joindre tous les fournisseurs :

- ``openai`` : le format « Chat Completions », repris par OpenAI, Google Gemini,
  Mistral, DeepSeek, Groq, OpenRouter… et par les serveurs locaux (Ollama,
  LM Studio, vLLM, llama.cpp) ;
- ``anthropic`` : l'API native de Claude.

Les réglages saisis dans Paramètres > Assistant IA l'emportent **en bloc** sur
ceux du fichier ``.env`` : mélanger les deux enverrait la clé d'un fournisseur
à un autre.
"""
from __future__ import annotations

import ipaddress
from dataclasses import asdict, dataclass, replace
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.services.setting_service import MASK, SettingService

SETTING_KEY = "ai_config"
FORMATS = ("openai", "anthropic")
MIN_TIMEOUT, MAX_TIMEOUT = 30, 270

_ANTHROPIC_HOST = "api.anthropic.com"

#: Services dont l'adresse compatible OpenAI ne se devine pas (« /v1 » ailleurs).
_OPENAI_PATHS = {
    "generativelanguage.googleapis.com": "/v1beta/openai",
    "api.groq.com": "/openai/v1",
    "openrouter.ai": "/api/v1",
}


def clean_url(value: str | None, api_format: str) -> str:
    """Adresse de base, telle que l'attend le client (``…/v1``)."""
    url = (value or "").strip().rstrip("/")
    if not url:
        return ""
    if "://" not in url:
        url = f"http://{url}" if _is_local(urlsplit(f"//{url}").hostname) else f"https://{url}"
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Adresse du service invalide : elle commence par http:// ou https://.")
    if api_format == "openai":
        url = url.removesuffix("/chat/completions").rstrip("/")
        known = _OPENAI_PATHS.get(parts.hostname)
        if known:
            url = f"{parts.scheme}://{parts.netloc}{known}"
        elif not urlsplit(url).path:
            url += "/v1"
    return url


def _is_local(host: str | None) -> bool:
    """Machine ou réseau de l'entreprise : la demande ne part pas sur Internet."""
    if not host:
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host or host.endswith((".local", ".lan", ".internal"))
    return address.is_private or address.is_loopback


@dataclass(frozen=True)
class AiConfig:
    api_format: str = "openai"
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout_seconds: int = 120

    @property
    def configured(self) -> bool:
        """Un serveur local se passe de clé ; Claude en exige une."""
        if not self.model:
            return False
        return bool(self.api_key if self.api_format == "anthropic" else self.base_url)

    @property
    def host(self) -> str:
        """Machine qui reçoit les demandes, affichée aux vendeurs."""
        return urlsplit(self.base_url).hostname or (
            _ANTHROPIC_HOST if self.api_format == "anthropic" else ""
        )

    @property
    def _recipient(self) -> tuple[str, str, str]:
        parts = urlsplit(self.base_url)
        return self.api_format, parts.scheme, parts.netloc

    @property
    def local(self) -> bool:
        return _is_local(self.host)

    def masked(self) -> dict[str, Any]:
        data = asdict(self)
        data["api_key"] = MASK if self.api_key else ""
        return {**data, "configured": self.configured, "local": self.local}

    def updated(self, changes: dict[str, Any]) -> "AiConfig":
        """Réglages modifiés et contrôlés.

        La clé enregistrée ne suit pas un changement de destinataire : elle
        serait envoyée à un service auquel elle n'appartient pas.
        """
        changes = {k: v for k, v in changes.items() if v is not None}
        if changes.get("api_key") == MASK:
            del changes["api_key"]
        for field in ("api_key", "model"):
            if field in changes:
                changes[field] = changes[field].strip()
        result = replace(self, **changes)
        if result.api_format not in FORMATS:
            raise ValueError("Format d'API inconnu.")
        result = replace(result, base_url=clean_url(result.base_url, result.api_format))
        if result._recipient != self._recipient and "api_key" not in changes:
            result = replace(result, api_key="")
        return result


def _from_env() -> AiConfig:
    api_format = settings.ai_api_format
    return AiConfig(
        api_format=api_format,
        base_url=clean_url(settings.ai_base_url, api_format),
        api_key=(settings.ai_api_key or "").strip(),
        model=(settings.ai_model or "").strip(),
        timeout_seconds=settings.ai_timeout_seconds,
    )


async def load_ai_config(session: AsyncSession) -> AiConfig:
    """Réglages en vigueur : ceux de l'écran, sinon ceux du fichier ``.env``."""
    stored = await SettingService(session).get(SETTING_KEY)
    if not isinstance(stored, dict):
        return _from_env()
    known = {k: v for k, v in stored.items() if k in AiConfig.__dataclass_fields__}
    return AiConfig(**known)


async def save_ai_config(session: AsyncSession, config: AiConfig) -> None:
    await SettingService(session).set(
        SETTING_KEY, asdict(config), type="json", is_public=False,
        description="Assistant IA : fournisseur, adresse, clé et modèle",
    )
