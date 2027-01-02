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

#: Valeur renvoyée à la place d'un secret défini.
MASK = "••••••••"

#: Paramètres contenant un secret : l'API générique ne les renvoie jamais en
#: clair. Chacun a son propre écran, réservé aux habilités.
SECRET_KEYS = frozenset({
    "com_smtp_password", "com_wa_access_token", "com_wa_app_secret",
    "com_wa_verify_token", "ai_config",
})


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
    # Accord d'un responsable sur les dépenses : 0 = aucun accord demandé.
    "expense_approval_threshold": {
        "value": "0",
        "type": "integer",
        "is_public": False,
        "description": "Montant au-delà duquel une dépense attend l'accord d'un responsable",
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
    # Numéros émis sans internet par le poste relais d'une succursale :
    #   - ``marker`` : ajouté au code de l'établissement (``BL-AZGH-000004``) ;
    #   - ``user_code`` : le type porte le code de son auteur (``…-1226JK``) ;
    #   - ``prefix`` / ``suffix_type`` : remplacent ceux de la nomenclature.
    "doc_numbering_offline": {
        "value": {
            "marker": "H",
            "quote": {"user_code": True, "suffix_type": "mmaa"},
            "invoice": {"prefix": "INV", "suffix_type": "mmaa"},
        },
        "type": "json",
        "is_public": True,
        "description": "Composition des numéros émis sans internet par un poste relais",
    },
    # Postes relais : seuils d'alerte et durée visée sans contact (jours),
    # intervalle de relecture (minutes), ancienneté des devis emportés (jours).
    "relay_rules": {
        "value": {
            "alert_days": [3, 7, 12],
            "max_days": 14,
            "sync_minutes": 5,
            "quote_days": 90,
        },
        "type": "json",
        "is_public": True,
        "description": "Postes relais : alertes sans internet et rythme des échanges",
    },
    # Reste dû toléré à la livraison, par client et toutes succursales
    # confondues, avec l'accord d'un responsable. 0 = aucune exception.
    "delivery_credit_ceiling": {
        "value": 200000,
        "type": "integer",
        "is_public": True,
        "description": "Reste dû toléré à la livraison, par client, avec l'accord d'un responsable",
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
#: Cache par (entreprise, établissement, clé) — la portée fait partie de la clé
#: depuis que les paramètres sont hiérarchiques (D-07).
_CACHE: dict[tuple[int | None, int | None, str], tuple[float, Any]] = {}


def clear_cache() -> None:
    """Vide le cache mémoire des paramètres (tests, changement d'environnement)."""
    _CACHE.clear()


class SettingService:
    """Service pour lire/écrire les paramètres de configuration."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def resolve(
        self, key: str, default: Any = None
    ) -> tuple[Any, tuple[int | None, int | None] | None]:
        """Valeur **effective** d'un paramètre et portée de la règle retenue.

        Cascade (D-07) : établissement → entreprise → global, la valeur la plus
        spécifique l'emporte. Le second élément est le couple
        ``(company_id, agency_id)`` de la ligne gagnante — ``agency_id`` non nul
        signifie que l'établissement actif a sa propre valeur ; ``None`` signifie
        qu'aucune règle n'existe (valeur par défaut du code).
        """
        # 1) Contexte tenant courant (défini par l'authentification)
        from app.core.tenant import get_current_agency, get_current_company

        cid = get_current_company()
        aid = get_current_agency()

        # 2) Cache par (entreprise, établissement, clé)
        cache_key = (cid, aid, key)
        cached = _CACHE.get(cache_key)
        if cached is not None:
            stored_at, stored = cached
            if (time.monotonic() - stored_at) < _CACHE_TTL:
                return stored
            _CACHE.pop(cache_key, None)

        # 3) Lecture DB — la cascade est calculée ici : les filtres automatiques
        #    masqueraient le niveau global (company_id nul).
        from app.core.tenant import INCLUDE_ALL_AGENCIES, INCLUDE_ALL_TENANTS

        rows = (
            await self.session.execute(
                select(Setting)
                .where(Setting.key == key)
                .execution_options(
                    **{INCLUDE_ALL_TENANTS: True, INCLUDE_ALL_AGENCIES: True}
                )
            )
        ).scalars().all()

        row = self._pick(rows, cid, aid)
        if row is None:
            fallback = (
                DEFAULT_SETTINGS[key]["value"]
                if key in DEFAULT_SETTINGS
                else default
            )
            result: tuple[Any, tuple[int | None, int | None] | None] = (
                fallback,
                None,
            )
        else:
            value = self._deserialize(row.value, row.type)
            if key == "doc_nomenclature":
                # Point unique de normalisation : les consommateurs reçoivent
                # toujours un dictionnaire, jamais une chaîne doublement encodée.
                value = as_mapping(value)
            result = (value, (row.company_id, row.agency_id))

        _CACHE[cache_key] = (time.monotonic(), result)
        return result

    async def get(self, key: str, default: Any = None) -> Any:
        """Valeur effective du paramètre (global → entreprise → établissement)."""
        value, _ = await self.resolve(key, default)
        return value

    @staticmethod
    def _pick(
        rows: list[Setting], company_id: int | None, agency_id: int | None
    ) -> Setting | None:
        """Règle la plus spécifique visible dans le contexte (D-07).

        Les lignes d'un autre établissement sont écartées ; celles d'une autre
        entreprise aussi, sauf pour un superadministrateur (contexte ``None``),
        qui conserve son accès à tout.
        """
        candidates = [
            row
            for row in rows
            if (company_id is None or row.company_id in (None, company_id))
            and (agency_id is None or row.agency_id in (None, agency_id))
        ]
        if not candidates:
            return None
        # Score : entreprise (+1), établissement (+2) → la surcharge du site
        # l'emporte sur la règle de l'entreprise, qui l'emporte sur le global.
        return max(
            candidates,
            key=lambda row: (
                (row.company_id is not None) + (row.agency_id is not None),
                row.id,
            ),
        )

    async def update(
        self,
        key: str,
        value: Any,
        type: str | None = None,
        is_public: bool | None = None,
        description: str | None = None,
        company_id: int | None = None,
        agency_id: int | None = None,
    ) -> Setting | None:
        """Met a jour un parametre existant (None si introuvable).

        ``agency_id`` cible une **surcharge d'établissement** (D-07) ; laissé à
        ``None``, la mise à jour porte sur la règle de l'entreprise ou globale.
        """
        result = await self.session.execute(
            select(Setting).where(
                Setting.key == key,
                Setting.company_id == company_id,
                Setting.agency_id == agency_id,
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
        self._clear_cache(key)
        return setting

    async def set(
        self,
        key: str,
        value: Any,
        type: str = "string",
        is_public: bool = False,
        description: str | None = None,
        company_id: int | None = None,
        agency_id: int | None = None,
    ) -> Setting:
        """Crée ou met à jour un paramètre.

        ``agency_id`` écrit une **surcharge d'établissement** (D-07) : le site
        actif lira cette valeur, les autres continueront de lire la règle de
        l'entreprise. Laissé à ``None``, la portée reste l'entreprise (ou le
        global si ``company_id`` est nul).
        """
        serialized = self._serialize(value, type)
        result = await self.session.execute(
            select(Setting).where(
                Setting.key == key,
                Setting.company_id == company_id,
                Setting.agency_id == agency_id,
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
                agency_id=agency_id,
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
        self._clear_cache(key)
        return setting

    async def reset(
        self,
        key: str,
        company_id: int | None = None,
        agency_id: int | None = None,
    ) -> bool:
        """Supprime une règle **exactement** ciblée (D-07).

        « Revenir au réglage du groupe » : supprime la surcharge de
        l'établissement, la cascade reprend au niveau supérieur. Retourne
        ``False`` si la règle n'existait pas.
        """
        result = await self.session.execute(
            select(Setting).where(
                Setting.key == key,
                Setting.company_id == company_id,
                Setting.agency_id == agency_id,
            )
        )
        setting: Setting | None = result.scalars().first()
        if setting is None:
            return False
        await self.session.delete(setting)
        await self.session.commit()
        self._clear_cache(key)
        return True

    @staticmethod
    def _clear_cache(key: str) -> None:
        """Invalide toutes les portées d'une clé (toutes entreprises/sites)."""
        for ck in [k for k in _CACHE if k[2] == key]:
            _CACHE.pop(ck, None)

    async def get_all(
        self,
        company_id: int | None = None,
        public_only: bool = False,
        agency_id: int | None = None,
    ) -> dict[str, Any]:
        """Tous les paramètres **résolus** (cascade D-07), par clé."""
        from app.core.tenant import INCLUDE_ALL_AGENCIES, INCLUDE_ALL_TENANTS

        stmt = select(Setting).execution_options(
            **{INCLUDE_ALL_TENANTS: True, INCLUDE_ALL_AGENCIES: True}
        )
        if public_only:
            stmt = stmt.where(Setting.is_public.is_(True))
        rows = (await self.session.execute(stmt.order_by(Setting.key))).scalars().all()

        by_key: dict[str, list[Setting]] = {}
        for row in rows:
            by_key.setdefault(row.key, []).append(row)

        output: dict[str, Any] = {}
        for key, candidates in by_key.items():
            chosen = self._pick(candidates, company_id, agency_id)
            if chosen is None:
                continue
            value = self._deserialize(chosen.value, chosen.type)
            output[key] = as_mapping(value) if key == "doc_nomenclature" else value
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
