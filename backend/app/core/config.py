"""
Configuration centrale de l'application.

Utilise Pydantic Settings pour charger la configuration depuis les variables
d'environnement.  Toutes les sections (Core, modules métier, storage, backup, etc.)
sont centralisées ici.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Capturé par le validator ``environment`` (validé avant ``secret_key``)
settings_env: str = "development"


class Settings(BaseSettings):
    """Paramètres globaux de l'ERP."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ------------------------------------------------------------------ #
    # Application
    # ------------------------------------------------------------------ #
    app_name: str = "GEA ERP"
    app_version: str = "0.1.0"
    debug: bool = False
    environment: Literal["development", "staging", "production"] = "development"

    # ------------------------------------------------------------------ #
    # API
    # ------------------------------------------------------------------ #
    api_v1_prefix: str = "/api/v1"
    docs_enabled: bool = True
    # Origines autorisées pour le CORS (frontend, site web...). `*` interdit
    # avec credentials — toujours lister explicitement en production.
    # Variable d'env : CORS_ORIGINS=http://localhost:3000,https://erp.exemple.ci
    #
    # Le port 3100 est celui de la console d'administration (`admin-frontend`) :
    # même API, mêmes comptes, origine distincte. Sans lui, la console locale
    # échoue en « Network Error » dès la connexion.
    # `NoDecode` est INDISPENSABLE : pydantic-settings tente de décoder en JSON
    # tout champ de type complexe AVANT d'appeler les validateurs. Sans lui,
    # `CORS_ORIGINS=` (vide, la valeur recommandée en production derrière
    # nginx) lève `JSONDecodeError: Expecting value: line 1 column 1` et
    # l'application refuse de démarrer. Avec `NoDecode`, la chaîne brute arrive
    # au validator `_parse_cors_origins`, qui la transforme en liste vide.
    # Même traitement que `default_modules` ci-dessous.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3100",
            "http://127.0.0.1:3100",
        ]
    )

    # ------------------------------------------------------------------ #
    # Base de données
    # ------------------------------------------------------------------ #
    database_url: str = Field(
        default="postgresql+psycopg://erp_user:erp_pass@localhost:5432/erp_db"
    )

    # ------------------------------------------------------------------ #
    # Redis / Celery
    # ------------------------------------------------------------------ #
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # ------------------------------------------------------------------ #
    # Auth / JWT
    # ------------------------------------------------------------------ #
    secret_key: str = Field(default="change-this-in-production-use-openssl-rand")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 24h
    refresh_token_expire_days: int = 30
    jwt_issuer: str = "erp-materiaux"

    # ------------------------------------------------------------------ #
    # Bootstrap — premier compte administrateur (créé si la base est vide)
    # ------------------------------------------------------------------ #
    first_company_name: str = "Entreprise ABC"
    first_company_code: str = "ABC"
    first_company_currency: str = "XOF"
    first_agency_name: str = "Agence principale"
    first_agency_code: str = "AG-01"
    first_admin_email: str = "admin@abc.com"
    first_admin_password: str = "Admin@12345"
    first_admin_first_name: str = "Admin"
    first_admin_last_name: str = "Système"
    bootstrap_on_startup: bool = True

    # ------------------------------------------------------------------ #
    # Diffusion documentaire (e-mail / WhatsApp)
    #
    # Tant que ces réglages sont absents, l'ERP ne bloque rien : l'écran
    # d'envoi propose « Télécharger le PDF » et l'envoi manuel. La
    # configuration se fait ensuite dans les paramètres de l'application ou
    # par variables d'environnement.
    # ------------------------------------------------------------------ #
    email_enabled: bool = False
    # En développement : écrit un fichier .eml dans backend/logs au lieu
    # d'envoyer réellement (aucun serveur SMTP requis).
    mail_dry_run: bool = True
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_from_name: str | None = None
    smtp_tls: bool = True
    email_timeout_seconds: int = 20

    # « disabled » : aucun appel à l'API Meta, repli manuel.
    whatsapp_mode: Literal["disabled", "cloud"] = "disabled"
    wa_api_version: str = "v21.0"
    wa_phone_number_id: str | None = None
    wa_business_account_id: str | None = None
    wa_access_token: str | None = None
    wa_app_secret: str | None = None
    wa_verify_token: str | None = None
    wa_template_invoice: str | None = None
    wa_template_dunning: str | None = None
    wa_template_lang: str = "fr"
    wa_default_country: str = "+225"
    wa_timeout_seconds: int = 20

    # Envoi des documents en file Celery (False = synchrone dans la requête).
    document_send_async: bool = False

    # Lien public d'un devis (consultation et validation en ligne).
    public_links_enabled: bool = True
    public_link_ttl_days: int = 60

    # Demandes de devis du site web : secret partagé avec le site (vide =
    # réception fermée) et code de l'entreprise destinataire, à préciser
    # seulement si l'ERP en gère plusieurs.
    site_api_secret: str | None = None
    site_company_code: str | None = None
    # Adresse du site : il y est prévenu dès qu'un produit change (vide = le
    # site se met à jour seul, toutes les cinq minutes).
    site_url: str | None = None

    # Poste relais : cet ERP est celui d'une succursale et travaille sans
    # internet, rattaché à un serveur. Se décide à l'installation seulement.
    relay_mode: bool = False
    # Secondes entre deux contacts avec le serveur (état « en ligne »).
    relay_ping_seconds: int = 20

    # ------------------------------------------------------------------ #
    # Assistant IA (devis à partir d'un texte, d'une photo ou d'un document)
    #
    # Valeurs de départ : l'écran Paramètres > Assistant IA les remplace. Sans
    # réglage, l'assistant est désactivé et le reste de l'ERP fonctionne.
    # « openai » : tout service compatible, en ligne ou local.
    # ------------------------------------------------------------------ #
    ai_api_format: Literal["openai", "anthropic"] = "openai"
    ai_base_url: str | None = None
    ai_api_key: str | None = None
    ai_model: str | None = None
    ai_timeout_seconds: int = 120
    ai_max_upload_mb: int = 10
    # Garde-fou de coût : demandes analysées par jour et par entreprise.
    ai_daily_requests: int = 200

    # ------------------------------------------------------------------ #
    # Storage (S3 / MinIO)
    # ------------------------------------------------------------------ #
    s3_endpoint_url: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_bucket_name: str = "erp-files"
    s3_region: str = "us-east-1"
    s3_use_ssl: bool = True

    # Repli sur disque quand aucun credential S3 n'est configuré.
    # Chemin relatif → résolu depuis la racine du backend ; chemin absolu →
    # utilisé tel quel (utile pour un volume monté hors du dépôt, ex. Docker).
    # Variable d'env : LOCAL_STORAGE_PATH=resources/uploads
    local_storage_path: str = "resources/uploads"

    # ------------------------------------------------------------------ #
    # Sentry
    # ------------------------------------------------------------------ #
    sentry_dsn: str | None = None
    prometheus_enabled: bool = True

    # ------------------------------------------------------------------ #
    # Modules activés par défaut (peuvent être modifiés via la DB)
    # ------------------------------------------------------------------ #
    default_modules: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "core",
            "catalogue",
            "crm",
            "sales",
            "stock",
            "purchases",
            "delivery",
            "invoicing",
            "payments",
            "finance",
            "reporting",
            "accounting",
            "payroll",
            "ai_assistant",
        ]
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def _validate_database_url(cls, v: str | None) -> str | None:
        """Normalise l'URL de la base de données."""
        if isinstance(v, str):
            if v.startswith("postgresql://"):
                v = v.replace("postgresql://", "postgresql+psycopg://")
        return v

    @field_validator("default_modules", mode="before")
    @classmethod
    def _parse_default_modules(cls, v: object) -> object:
        """Accepte soit une liste JSON soit une chaîne séparée par des virgules."""
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("[") and v.endswith("]"):
                import json

                return json.loads(v)
            return [item.strip() for item in v.split(",") if item.strip()]
        return v

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, v: object) -> object:
        """Accepte une liste JSON ou une chaîne séparée par des virgules."""
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("[") and v.endswith("]"):
                import json

                return json.loads(v)
            return [item.strip() for item in v.split(",") if item.strip()]
        return v

    @field_validator("cors_origins")
    @classmethod
    def _check_cors_origins(cls, v: list[str]) -> list[str]:
        """
        Sécurité (S-4) : refuse `*` en production.

        Une liste VIDE est autorisée (et même recommandée derrière nginx) :
        aucun en-tête CORS n'est alors émis, donc seul le même origine peut
        appeler l'API — c'est la configuration la plus restrictive.
        Le wildcard est interdit avec allow_credentials=True de toute façon ;
        on l'interdit explicitement pour éviter une config silencieusement
        cassée (navigateurs) ou trop permissive.
        """
        if settings_env == "production":
            if "*" in v:
                raise RuntimeError(
                    "CORS_ORIGINS='*' interdit en production (allow_credentials). "
                    "Listez explicitement les origines autorisées, ou laissez "
                    "vide pour un déploiement même-origine derrière nginx."
                )
            for origin in v:
                if not origin.startswith(("http://", "https://")):
                    raise RuntimeError(
                        f"Origine CORS invalide : {origin!r} — attendu une URL "
                        "complète (ex. https://erp.exemple.ci)."
                    )
        return v

    @field_validator("secret_key")
    @classmethod
    def _check_secret_key(cls, v: str) -> str:
        weak = len(v) < 32 or v.startswith("change-this")
        if weak and settings_env == "production":
            raise RuntimeError(
                "SECRET_KEY faible ou par défaut interdite en production. "
                "Générez-en une : openssl rand -hex 32"
            )
        return v

    # ------------------------------------------------------------------ #
    # États dérivés — utilisés par l'API pour annoncer ce qui est prêt
    # ------------------------------------------------------------------ #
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

    @field_validator("environment", mode="before")
    @classmethod
    def _capture_env(cls, v: object) -> object:
        global settings_env
        settings_env = str(v)
        return v


settings = Settings()
