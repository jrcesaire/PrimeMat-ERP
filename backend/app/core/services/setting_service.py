"""
Service de gestion des paramètres (Settings).

Gère la sérialisation, un cache en mémoire, et les paramètres par défaut.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.setting import Setting

logger = logging.getLogger(__name__)


def as_mapping(value: Any) -> dict[str, Any]:
    """Ramène une valeur de paramètre JSON à un dictionnaire utilisable.

    Une valeur peut avoir été enregistrée **doublement encodée** (chaîne JSON au
    lieu d'un objet) : ``SettingService.get`` renvoie alors une chaîne, ce qui
    faisait échouer les traitements la consommant (``{**blob}`` →
    ``TypeError: 'str' object is not a mapping``). On la décode donc ici.

    Une valeur **corrompue** — dictionnaire indexé par position de caractère,
    produit par un « spread » de chaîne côté client
    (``{"0": "{", "1": "\\"", ...}``) — est ignorée : les valeurs par défaut
    reprennent la main au lieu de propager le charabia.
    """
    for _ in range(3):
        if not isinstance(value, str):
            break
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return {}
    if not isinstance(value, dict):
        return {}
    if value and all(str(key).isdigit() for key in value):
        logger.warning("Paramètre JSON corrompu (clés indexées) — ignoré")
        return {}
    return value


DEFAULT_SETTINGS: dict[str, dict[str, Any]] = {
    "invoice_prefix": {"value": "FA", "type": "string", "is_public": True},
    "quote_prefix": {"value": "DEV", "type": "string", "is_public": True},
    "order_prefix": {"value": "COM", "type": "string", "is_public": True},
    "delivery_prefix": {"value": "BL", "type": "string", "is_public": True},
    "currency_symbol_position": {"value": "after", "type": "string", "is_public": True},
    "date_format": {"value": "DD/MM/YYYY", "type": "string", "is_public": True},
    "tax_enabled": {"value": "true", "type": "boolean", "is_public": True},
    "discount_enabled": {"value": "true", "type": "boolean", "is_public": True},
    "payment_terms_days": {"value": "30", "type": "integer", "is_public": True},
    # Seuil de validation hiérarchique des demandes d'achat
    "purchase_approval_threshold": {
        "value": "500000",
        "type": "integer",
        "is_public": True,
        "description": "Seuil de validation hiérarchique des demandes d'achat (FCFA)",
    },
    # Conditions generales de vente (derniere page des devis et factures)
    "cgv_content": {
        "value": "",
        "type": "string",
        "is_public": True,
        "description": "Conditions Générales de Vente (page finale des devis et factures)",
    },
    # Configuration initiale de l'entreprise.
    #   - `company_configured` : l'étape a été terminée (ou tentée) ;
    #   - `company_setup_skipped` : l'utilisateur l'a reportée à plus tard.
    # La connexion ne ramène à l'écran que si aucun des deux n'est vrai. La
    # création d'un document, elle, dépend de la *complétude* réelle des
    # informations obligatoires (voir `app.core.services.company_profile`).
    # Valeurs booléennes Python : `SettingService.get` ne désérialise pas les
    # valeurs par défaut, un "false" textuel serait évalué comme vrai.
    "company_configured": {
        "value": False,
        "type": "boolean",
        "is_public": True,
        "description": "Profil de l'entreprise complété à l'installation",
    },
    "company_setup_skipped": {
        "value": False,
        "type": "boolean",
        "is_public": True,
        "description": "Configuration de l'entreprise reportée à plus tard",
    },
    # Opacité du filigrane des documents A4 (pourcentage 1-100)
    "watermark_opacity": {
        "value": "10",
        "type": "integer",
        "is_public": True,
        "description": "Opacité du filigrane des documents A4, en pourcentage (1–100)",
    },
    # URL du site du POS, affichée dans le QR code des tickets de caisse
    "pos_ticket_url": {
        "value": "",
        "type": "string",
        "is_public": True,
        "description": "URL publique affichée dans le QR code des tickets de caisse (POS)",
    },
    # Heure de clôture automatique des sessions de caisse (0–23)
    "pos_closing_hour": {
        "value": "0",
        "type": "integer",
        "is_public": True,
        "description": "Heure de clôture automatique des sessions de caisse (POS), de 0 à 23",
    },
    # Heure-valeur de l'écriture comptable des ventes PoS (0–23)
    "pos_accounting_writeup_hour": {
        "value": "0",
        "type": "integer",
        "is_public": True,
        "description": "Heure-valeur de l'écriture comptable des ventes (POS), de 0 à 23",
    },
    # Modèle d'impression des factures (clé stable : modele_1, modele_2, …)
    "doc_invoice_template": {
        "value": "modele_1",
        "type": "string",
        "is_public": False,
        "description": "Modèle utilisé pour imprimer les factures",
    },
    # Nomenclature des documents (préfixe / série / suffixe par type)
    "doc_nomenclature": {
        "value": {
            "quote": {
                "prefix": "DEV",
                "padding": 6,
                "reset": "year",
                "suffix_type": "none",
                "suffix_custom": "",
            },
            "order": {
                "prefix": "COM",
                "padding": 6,
                "reset": "year",
                "suffix_type": "none",
                "suffix_custom": "",
            },
            "invoice": {
                "prefix": "FAC",
                "padding": 6,
                "reset": "year",
                "suffix_type": "none",
                "suffix_custom": "",
            },
            "delivery": {
                "prefix": "BL",
                "padding": 6,
                "reset": "year",
                "suffix_type": "none",
                "suffix_custom": "",
            },
            "payment": {
                "prefix": "REC",
                "padding": 6,
                "reset": "year",
                "suffix_type": "none",
                "suffix_custom": "",
            },
            "expense": {
                "prefix": "DEP",
                "padding": 6,
                "reset": "never",
                "suffix_type": "none",
                "suffix_custom": "",
            },
            "product": {
                "prefix": "PRD",
                "padding": 6,
                "reset": "never",
                "suffix_type": "none",
                "suffix_custom": "",
            },
            "journal": {
                "prefix": "ECR",
                "padding": 6,
                "reset": "year",
                "suffix_type": "none",
                "suffix_custom": "",
            },
            # Numérotation des personnes et des pièces de paie
            "employee": {
                "prefix": "MAT",
                "padding": 4,
                "reset": "never",
                "suffix_type": "none",
                "suffix_custom": "",
            },
            "payroll_contract": {
                "prefix": "CTR",
                "padding": 6,
                "reset": "year",
                "suffix_type": "none",
                "suffix_custom": "",
            },
            "payslip": {
                "prefix": "PAIE",
                "padding": 6,
                "reset": "year",
                "suffix_type": "none",
                "suffix_custom": "",
            },
            "payroll_run": {
                "prefix": "LPAIE",
                "padding": 4,
                "reset": "year",
                "suffix_type": "none",
                "suffix_custom": "",
            },
        },
        "type": "json",
        "is_public": True,
        "description": "Nomenclature des documents : préfixe, longueur de série, période de réinitialisation et suffixe par type",
    },
    # ------------------------------------------------------------------ #
    # Communications — diffusion des documents (WhatsApp / e-mail)
    #
    # Ces paramètres sont éditables depuis Paramètres > Communications. Ils
    # prennent le pas sur les variables d'environnement ; les secrets sont
    # stockés ici mais **masqués** à la lecture (voir notifications/config.py).
    # ------------------------------------------------------------------ #
    "com_email_enabled": {
        "value": False,
        "type": "boolean",
        "is_public": False,
        "description": "Activer l'envoi des documents par e-mail",
    },
    "com_smtp_host": {"value": "", "type": "string", "is_public": False},
    "com_smtp_port": {"value": "587", "type": "integer", "is_public": False},
    "com_smtp_from": {"value": "", "type": "string", "is_public": False},
    "com_smtp_from_name": {"value": "", "type": "string", "is_public": False},
    "com_smtp_tls": {"value": True, "type": "boolean", "is_public": False},
    "com_smtp_user": {"value": "", "type": "string", "is_public": False},
    "com_smtp_password": {
        "value": "",
        "type": "string",
        "is_public": False,
        "description": "Mot de passe SMTP — masqué à la lecture",
    },
    "com_whatsapp_mode": {
        "value": "disabled",
        "type": "string",
        "is_public": False,
        "description": "disabled | cloud",
    },
    "com_wa_phone_number_id": {"value": "", "type": "string", "is_public": False},
    "com_wa_business_account_id": {"value": "", "type": "string", "is_public": False},
    "com_wa_template_invoice": {"value": "", "type": "string", "is_public": False},
    "com_wa_template_lang": {"value": "fr", "type": "string", "is_public": False},
    "com_wa_default_country": {"value": "+225", "type": "string", "is_public": False},
    "com_wa_access_token": {
        "value": "",
        "type": "string",
        "is_public": False,
        "description": "Jeton Meta — masqué à la lecture",
    },
    "com_wa_app_secret": {
        "value": "",
        "type": "string",
        "is_public": False,
        "description": "Secret d'application Meta (signature du webhook) — masqué",
    },
    "com_wa_verify_token": {
        "value": "",
        "type": "string",
        "is_public": False,
        "description": "Jeton de vérification du webhook Meta — masqué",
    },
    "com_public_base_url": {
        "value": "",
        "type": "string",
        "is_public": False,
        "description": "URL HTTPS publique de l'ERP (webhook WhatsApp)",
    },
    # --- Relances impayés (lot L5) -------------------------------------- #
    "dunning_enabled": {
        "value": True,
        "type": "boolean",
        "is_public": True,
        "description": "Activer les relances automatiques des factures échues",
    },
    "dunning_levels": {
        "value": "3,7,15",
        "type": "string",
        "is_public": True,
        "description": "Paliers de relance en jours après échéance (ex. 3,7,15)",
    },
    "dunning_channel": {
        "value": "queue",
        "type": "string",
        "is_public": True,
        "description": "Canal de relance : queue (file d'actions), email ou whatsapp_cloud",
    },
    "dunning_template": {
        "value": "",
        "type": "string",
        "is_public": False,
        "description": "Nom du modèle WhatsApp de relance (hors fenêtre 24 h)",
    },
}

_CACHE_TTL = 60.0
_CACHE: dict[tuple[int | None, str], tuple[float, Any]] = {}


def clear_cache() -> None:
    """Vide le cache mémoire des paramètres (tests, changement d'environnement)."""
    _CACHE.clear()


class SettingService:
    """Service pour lire/écrire les paramètres de configuration."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, key: str, default: Any = None) -> Any:
        """Récupère la valeur d'un paramètre (cache + entreprise + global).

        Le cache est indexé par ``(company_id, key)`` pour éviter qu'une
        entreprise lise le paramètre (déjà chargé) d'une autre.
        """
        # 1) Contexte tenant courant (défini par l'authentification)
        from app.core.tenant import get_current_company

        cid = get_current_company()

        # 2) Cache par (entreprise, clé) — entrées expirées après ``_CACHE_TTL``
        #    pour qu'une modification faite par un autre process (worker Celery,
        #    second worker uvicorn) soit prise en compte sans redémarrage.
        cache_key = (cid, key)
        cached = _CACHE.get(cache_key)
        if cached is not None:
            stored_at, stored_val = cached
            if (time.monotonic() - stored_at) < _CACHE_TTL:
                return stored_val
            _CACHE.pop(cache_key, None)

        # 3) Lecture DB — filtrée par le listener multi-tenant
        result = await self.session.execute(
            select(Setting).where(Setting.key == key).order_by(Setting.company_id)
        )
        setting: Setting | None = result.scalars().first()

        if setting is None:
            if key in DEFAULT_SETTINGS:
                val = DEFAULT_SETTINGS[key]["value"]
                _CACHE[cache_key] = (time.monotonic(), val)
                return val
            return default

        val = self._deserialize(setting.value, setting.type)
        if key == "doc_nomenclature":
            # Point unique de normalisation : les consommateurs reçoivent
            # toujours un dictionnaire, jamais une chaîne doublement encodée.
            val = as_mapping(val)
        _CACHE[cache_key] = (time.monotonic(), val)
        return val

    async def update(
        self,
        key: str,
        value: Any,
        type: str | None = None,
        is_public: bool | None = None,
        description: str | None = None,
        company_id: int | None = None,
    ) -> Setting | None:
        """Met a jour un parametre existant (None si introuvable)."""
        result = await self.session.execute(
            select(Setting).where(
                Setting.key == key,
                Setting.company_id == company_id,
            )
        )
        setting: Setting | None = result.scalars().first()
        if setting is None:
            return None
        setting.value = self._serialize(value, type or setting.type)
        if type:
            setting.type = type
        if is_public is not None:
            setting.is_public = is_public
        if description:
            setting.description = description
        await self.session.commit()
        await self.session.refresh(setting)
        # Invalide les entrées de cache de cette clé (toutes entreprises)
        for ck in [k for k in _CACHE if k[1] == key]:
            _CACHE.pop(ck, None)
        return setting

    async def set(
        self,
        key: str,
        value: Any,
        type: str = "string",
        is_public: bool = False,
        description: str | None = None,
        company_id: int | None = None,
    ) -> Setting:
        """Crée ou met à jour un paramètre."""
        serialized = self._serialize(value, type)
        result = await self.session.execute(
            select(Setting).where(
                Setting.key == key,
                Setting.company_id == company_id,
            )
        )
        setting: Setting | None = result.scalars().first()
        if setting is None:
            setting = Setting(
                key=key,
                value=serialized,
                type=type,
                is_public=is_public,
                description=description,
                company_id=company_id,
            )
            self.session.add(setting)
        else:
            setting.value = serialized
            setting.type = type
            setting.is_public = is_public
            if description:
                setting.description = description
        await self.session.commit()
        await self.session.refresh(setting)
        # Invalide les entrées de cache de cette clé (toutes entreprises)
        for ck in [k for k in _CACHE if k[1] == key]:
            _CACHE.pop(ck, None)
        return setting

    async def get_all(
        self,
        company_id: int | None = None,
        public_only: bool = False,
    ) -> dict[str, Any]:
        """Retourne tous les paramètres sous forme de dictionnaire."""
        stmt = select(Setting)
        if company_id is not None:
            stmt = stmt.where((Setting.company_id == company_id) | (Setting.company_id.is_(None)))
        if public_only:
            stmt = stmt.where(Setting.is_public.is_(True))
        result = await self.session.execute(stmt.order_by(Setting.key))
        output: dict[str, Any] = {}
        for s in result.scalars().all():
            value = self._deserialize(s.value, s.type)
            output[s.key] = as_mapping(value) if s.key == "doc_nomenclature" else value
        return output

    def _serialize(self, value: Any, type: str) -> str:
        if type == "json":
            return json.dumps(value)
        if type == "boolean":
            return "true" if value else "false"
        if type == "integer":
            return str(value)
        return str(value)

    def _deserialize(self, value: str, type: str) -> Any:
        if type == "json":
            try:
                return json.loads(value)
            except (TypeError, ValueError):
                # Un paramètre mal formé ne doit jamais faire échouer une page
                # entière. Les consommateurs de nomenclature le normalisent en
                # dictionnaire vide ; les autres reçoivent la valeur brute.
                logger.warning("Valeur JSON invalide dans les paramètres")
                return value
        if type == "boolean":
            return value.lower() in ("true", "1", "yes")
        if type == "integer":
            return int(value)
        return value
