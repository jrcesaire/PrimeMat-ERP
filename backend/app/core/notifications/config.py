"""Configuration des communications (WhatsApp / e-mail) — résolution unifiée.

Priorité : **paramètres en base** (éditables dans Paramètres > Communications),
puis **variables d'environnement**, puis valeurs vides. Les secrets sont
stockés en base mais **jamais renvoyés en clair** : `masked()` les remplace.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace

from app.core.config import settings as env

#: Valeur renvoyée à la place d'un secret défini.
MASK = "••••••••"

#: Champs jamais renvoyés en clair.
SECRET_FIELDS = (
    "smtp_password",
    "wa_access_token",
    "wa_app_secret",
    "wa_verify_token",
)


@dataclass(frozen=True)
class CommunicationConfig:
    """Paramètres effectifs des deux canaux."""

    email_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_from: str = ""
    smtp_from_name: str = ""
    smtp_tls: bool = True
    smtp_user: str = ""
    smtp_password: str = ""

    whatsapp_mode: str = "disabled"
    wa_phone_number_id: str = ""
    wa_business_account_id: str = ""
    wa_template_invoice: str = ""
    wa_template_lang: str = "fr"
    wa_default_country: str = "+225"
    wa_access_token: str = ""
    wa_app_secret: str = ""
    wa_verify_token: str = ""

    public_base_url: str = ""

    @property
    def email_configured(self) -> bool:
        """Un envoi e-mail réel est-il possible ?"""
        return bool(self.email_enabled and self.smtp_host and self.smtp_from)

    @property
    def whatsapp_configured(self) -> bool:
        """Un envoi WhatsApp via Cloud API est-il possible ?"""
        return bool(
            self.whatsapp_mode == "cloud"
            and self.wa_phone_number_id
            and self.wa_access_token
        )

    def masked(self) -> dict:
        """Représentation sûre pour l'API (secrets remplacés)."""
        data = asdict(self)
        for field in SECRET_FIELDS:
            if data.get(field):
                data[field] = MASK
        data["email_configured"] = self.email_configured
        data["whatsapp_configured"] = self.whatsapp_configured
        return data

    def with_updates(self, updates: dict) -> "CommunicationConfig":
        """Copie avec les champs fournis — les masques sont ignorés."""
        clean = {
            key: value
            for key, value in updates.items()
            if key in CommunicationConfig.__dataclass_fields__
            and value is not None
            and value != MASK
        }
        return replace(self, **clean)


def _pick(db_value, env_value, default):
    """Priorité : base non vide → environnement non vide → défaut."""
    if isinstance(db_value, str):
        if db_value.strip():
            return db_value
    elif db_value not in (None, ""):
        return db_value
    if isinstance(env_value, str):
        if env_value.strip():
            return env_value
    elif env_value not in (None, ""):
        return env_value
    return default


def _as_bool(value, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return default


def _as_int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


#: Champ du dataclass → clé de paramètre en base.
FIELD_TO_SETTING = {
    "email_enabled": "com_email_enabled",
    "smtp_host": "com_smtp_host",
    "smtp_port": "com_smtp_port",
    "smtp_from": "com_smtp_from",
    "smtp_from_name": "com_smtp_from_name",
    "smtp_tls": "com_smtp_tls",
    "smtp_user": "com_smtp_user",
    "smtp_password": "com_smtp_password",
    "whatsapp_mode": "com_whatsapp_mode",
    "wa_phone_number_id": "com_wa_phone_number_id",
    "wa_business_account_id": "com_wa_business_account_id",
    "wa_template_invoice": "com_wa_template_invoice",
    "wa_template_lang": "com_wa_template_lang",
    "wa_default_country": "com_wa_default_country",
    "wa_access_token": "com_wa_access_token",
    "wa_app_secret": "com_wa_app_secret",
    "wa_verify_token": "com_wa_verify_token",
    "public_base_url": "com_public_base_url",
}


async def load_communication_config(session) -> CommunicationConfig:
    """Configuration effective : base, puis environnement, puis défauts."""
    from app.core.services.setting_service import SettingService

    service = SettingService(session)
    db = {field: await service.get(key) for field, key in FIELD_TO_SETTING.items()}

    config = CommunicationConfig(
        email_enabled=_as_bool(_pick(db["email_enabled"], env.email_enabled, False)),
        smtp_host=_pick(db["smtp_host"], env.smtp_host, ""),
        smtp_port=_as_int(_pick(db["smtp_port"], env.smtp_port, 587), 587),
        smtp_from=_pick(db["smtp_from"], env.smtp_from, ""),
        smtp_from_name=_pick(db["smtp_from_name"], env.smtp_from_name, ""),
        smtp_tls=_as_bool(_pick(db["smtp_tls"], env.smtp_tls, True), True),
        smtp_user=_pick(db["smtp_user"], env.smtp_user, ""),
        smtp_password=_pick(db["smtp_password"], env.smtp_password, ""),
        whatsapp_mode=_pick(db["whatsapp_mode"], env.whatsapp_mode, "disabled"),
        wa_phone_number_id=_pick(db["wa_phone_number_id"], env.wa_phone_number_id, ""),
        wa_business_account_id=_pick(
            db["wa_business_account_id"], env.wa_business_account_id, ""
        ),
        wa_template_invoice=_pick(
            db["wa_template_invoice"], env.wa_template_invoice, ""
        ),
        wa_template_lang=_pick(db["wa_template_lang"], env.wa_template_lang, "fr"),
        wa_default_country=_pick(
            db["wa_default_country"], env.wa_default_country, "+225"
        ),
        wa_access_token=_pick(db["wa_access_token"], env.wa_access_token, ""),
        wa_app_secret=_pick(db["wa_app_secret"], env.wa_app_secret, ""),
        wa_verify_token=_pick(db["wa_verify_token"], env.wa_verify_token, ""),
        public_base_url=_pick(db["public_base_url"], None, ""),
    )
    _apply_to_global(config)
    return config


def _apply_to_global(config: CommunicationConfig) -> None:
    """Reporte la configuration résolue sur `settings` (processus courant).

    Le reste du code (dispatcher, canaux, endpoint d'état) continue de lire
    `settings.email_configured` / `settings.whatsapp_configured` : ces
    propriétés étant calculées, il suffit de mettre à jour les champs sources.
    L'effet est local au worker/processus et recalculé à chaque lecture des
    paramètres — donc toujours aligné sur la base.
    """
    env.email_enabled = config.email_enabled
    env.smtp_host = config.smtp_host or env.smtp_host
    env.smtp_port = config.smtp_port or env.smtp_port
    env.smtp_from = config.smtp_from or env.smtp_from
    env.smtp_from_name = config.smtp_from_name or env.smtp_from_name
    env.smtp_tls = config.smtp_tls
    env.smtp_user = config.smtp_user or env.smtp_user
    env.smtp_password = config.smtp_password or env.smtp_password
    env.whatsapp_mode = config.whatsapp_mode  # type: ignore[assignment]
    env.wa_phone_number_id = config.wa_phone_number_id or env.wa_phone_number_id
    env.wa_business_account_id = (
        config.wa_business_account_id or env.wa_business_account_id
    )
    env.wa_template_invoice = config.wa_template_invoice or env.wa_template_invoice
    env.wa_template_lang = config.wa_template_lang or env.wa_template_lang
    env.wa_default_country = config.wa_default_country or env.wa_default_country
    env.wa_access_token = config.wa_access_token or env.wa_access_token
    env.wa_app_secret = config.wa_app_secret or env.wa_app_secret
    env.wa_verify_token = config.wa_verify_token or env.wa_verify_token

