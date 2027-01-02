"""
Service de numérotation — génère les numéros de documents uniques.

Nomenclature pilotée par le paramètre ``doc_nomenclature`` (JSON) :
    {"quote": {"prefix": "DEV", "padding": 6, "reset": "month",
               "suffix_type": "mmaa", "suffix_custom": ""}, ...}

Composition : PREFIX-CODE-SERIE-SUFFIXE — ex. ``DEV-YOP-000123-2609``
(reset mensuel, suffixe MMYY), ``DEV-YOP-000123-2026`` (suffixe AAAA),
``DEV-YOP-000123`` (sans suffixe) ou ``DEV-YOP-000123-GEA`` (personnalisé).
Le suffixe peut se placer avant la série (``suffix_position: before``) :
``DEV-YOP-2609-000123``.
``CODE`` est le **code court de l'établissement actif** (D-03) ; il est omis
lorsqu'aucun établissement n'est actif (tâches système, tests unitaires) et la
composition redevient alors ``DEV-000123``.

La table ``sequences`` conserve le compteur et la clé de période : **un
compteur par établissement**, le compteur étant remis à zéro quand la période
(mois / trimestre / semestre / année) change. La nomenclature reste commune à
l'entreprise et sert de modèle aux compteurs créés par les sites.
"""

from __future__ import annotations

import logging
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.company import Agency, Company
from app.core.models.sequence import Sequence
from app.core.models.user import User
from app.core.offline import is_offline
from app.core.relay import client as relay_client, state as relay_state
from app.core.services.user_code_service import assign_user_code
from app.core.tenant import (
    INCLUDE_ALL_AGENCIES,
    get_current_actor,
    get_current_agency,
    get_current_company,
)

logger = logging.getLogger(__name__)

#: Compteur des numéros émis sans internet, distinct de celui du serveur.
OFFLINE_COUNTER = ":offline"

VALID_RESETS = ("never", "month", "quarter", "semester", "year")


class SequenceService:
    """Génère des numéros de documents uniques, par établissement."""

    def __init__(self, session: AsyncSession):
        self.session = session
        #: Code court par établissement (évite une requête par numéro).
        self._agency_codes: dict[int, str] = {}

    async def _resolve_company(self, company_id: int | None) -> int:
        """Entreprise cible de la numérotation.

        Le contexte de requête est la source par défaut. Une tâche de fond
        (cron, import, script de test) doit passer ``company_id``. À défaut de
        contexte, une base **mono-entreprise** est résolue sans ambiguïté ;
        une base multi-entreprises est refusée plutôt que d'écrire dans
        l'entreprise 1 (collision entre sociétés).
        """
        resolved = company_id if company_id is not None else get_current_company()
        if resolved is not None:
            return int(resolved)
        ids = list((await self.session.execute(select(Company.id))).scalars().all())
        if len(ids) == 1:
            return int(ids[0])
        raise ValueError(
            "Aucune entreprise active : la numérotation nécessite un "
            "contexte d'entreprise (company_id explicite pour une tâche "
            "de fond)."
        )

    async def agency_code(self, agency_id: int | None = None) -> str:
        """Code de numérotation (3 caractères) de l'établissement.

        ``""`` sans établissement actif : la composition reste alors celle
        d'avant le multi-établissement (``DEV-000123``).
        """
        target = agency_id if agency_id is not None else get_current_agency()
        if target is None:
            return ""
        if target in self._agency_codes:
            return self._agency_codes[target]
        result = await self.session.execute(
            select(Agency.short_code).where(Agency.id == target)
        )
        code = (result.scalar_one_or_none() or "").strip().upper()
        self._agency_codes[target] = code
        return code

    async def next_value(
        self,
        model: str,
        prefix: str | None = None,
        company_id: int | None = None,
    ) -> str:
        """Prochaine référence complète — ex. ``DEV-YOP-000001-2609``.

        ``prefix`` sert de repli si aucune nomenclature n'est configurée.
        ``company_id`` est résolu depuis le contexte de la requête lorsqu'il
        n'est pas fourni : une tâche système doit fixer explicitement
        l'entreprise, sinon la numérotation est refusée plutôt que d'utiliser
        silencieusement l'entreprise 1 (collision entre sociétés).
        """
        company_id = await self._resolve_company(company_id)
        offline = is_offline()
        if relay_state.active():
            # Poste relais : la série du serveur tant qu'il répond, sinon celle
            # réservée aux coupures.
            number = await relay_client.next_number(model, get_current_actor()[0])
            if number:
                return number
            offline = True
        seq = await self._get_or_create(
            f"{model}{OFFLINE_COUNTER}" if offline else model, company_id, prefix, model
        )
        cfg, code = await self._rule(model, offline)
        current = self._advance(seq, cfg) + seq.number_increment
        seq.last_number = current
        await self.session.flush()
        return self._compose(cfg, seq, current, code)

    async def next_number(self, model: str, company_id: int | None = None) -> str:
        """Compatibilité — identique à ``next_value`` (config-driven)."""
        return await self.next_value(model, company_id=company_id)

    async def preview(
        self, model: str, company_id: int | None = None, *, offline: bool | None = None
    ) -> str:
        """Aperçu de la prochaine référence SANS consommer le compteur.

        ``offline`` : référence émise sans internet (à défaut, le mode courant).
        """
        company_id = await self._resolve_company(company_id)
        if offline is None:
            offline = is_offline() or (relay_state.active() and not relay_state.online)
        seq = await self._find(f"{model}{OFFLINE_COUNTER}" if offline else model, company_id)
        # Site jamais utilisé : l'aperçu reprend la nomenclature modèle, comme
        # le fera la création du compteur au premier document.
        template = None if seq is not None else await self._template(model, company_id)
        cfg, code = await self._rule(model, offline)
        reset = str(cfg.get("reset") or "never").lower()
        if reset not in VALID_RESETS:
            reset = "never"
        current = seq.last_number if seq else 0
        key = self._period_key(reset, date.today())
        if key is not None and (seq is None or (seq.date_ranges or {}).get("last_period") != key):
            current = 0
        increment = seq.number_increment if seq else (template.number_increment if template else 1)
        if not increment:
            increment = 1
        return self._compose(
            cfg,
            seq,
            current + increment,
            code,
            template,
        )

    # ------------------------------------------------------------------ #
    # Nomenclature (configuration par type de document)
    # ------------------------------------------------------------------ #
    async def _get_config(self, model: str) -> dict:
        """Lit la nomenclature **effective** du type (défauts + surcharges).

        Les valeurs par défaut de ``doc_nomenclature`` (``DEFAULT_SETTINGS``) sont
        fusionnées avec la valeur enregistrée : une nomenclature **vide** ou
        **partielle** ne fait donc plus perdre les préfixes et réglages connus
        (un enregistrement incomplet historiquement masquait tout).

        Tolère la valeur renvoyée en dict ou en chaîne JSON (double
        sérialisation possible via l'API des paramètres).
        """
        from app.core.services.setting_service import (
            DEFAULT_SETTINGS,
            SettingService,
            as_mapping,
        )

        defaults = as_mapping(DEFAULT_SETTINGS.get("doc_nomenclature", {}).get("value"))
        stored = as_mapping(await SettingService(self.session).get("doc_nomenclature", None))
        data = {**defaults, **stored}

        entry = data.get(model)
        if isinstance(entry, dict):
            return entry
        if data:
            # Type inconnu de la nomenclature : repli neutre, le préfixe vient
            # alors de la ``Sequence`` (créée avec le préfixe demandé).
            return {"padding": 6, "reset": "never", "suffix_type": "none"}
        return {}

    async def _rule(self, model: str, offline: bool) -> tuple[dict, str]:
        """Nomenclature du type et code d'établissement, selon le mode.

        Sans internet, la nomenclature en vigueur reste la base ; le paramètre
        ``doc_numbering_offline`` la complète. Un numéro hors ligne se
        reconnaît toujours : il porte le code de son auteur, le marqueur après
        le code de l'établissement, ou un préfixe à part.
        """
        cfg = await self._get_config(model)
        code = await self.agency_code()
        if not offline:
            return cfg, code

        from app.core.services.setting_service import (
            DEFAULT_SETTINGS,
            SettingService,
            as_mapping,
        )

        rules = {
            **DEFAULT_SETTINGS["doc_numbering_offline"]["value"],
            **as_mapping(await SettingService(self.session).get("doc_numbering_offline")),
        }
        own = as_mapping(rules.get(model))
        prefix = str(own.get("prefix") or "").strip().strip("-").upper()
        merged = {**cfg}
        if own.get("suffix_type"):
            merged["suffix_type"] = own["suffix_type"]
        author = await self._author_code() if own.get("user_code") else ""
        merged["author"] = author
        distinct = bool(prefix) and prefix != str(cfg.get("prefix") or "").strip("- ").upper()
        if prefix:
            merged["prefix"] = prefix
        if not author and not distinct:
            code += str(rules.get("marker") or "").strip().strip("-").upper() or "H"
        return merged, code

    async def _author_code(self) -> str:
        """Code de l'utilisateur courant ; attribué s'il n'en a pas encore."""
        user_id, _ = get_current_actor()
        user = await self.session.get(User, user_id) if user_id else None
        return await assign_user_code(self.session, user) if user else ""

    @staticmethod
    def _resolve_suffix(cfg: dict) -> str:
        """Suffixe courant : MMYY (mmaa), YYYY (aaaa) ou texte personnalisé."""
        stype = str(cfg.get("suffix_type") or "none").lower()
        today = date.today()
        if stype == "mmaa":
            return today.strftime("%m%y")
        if stype == "aaaa":
            return today.strftime("%Y")
        if stype == "custom":
            return str(cfg.get("suffix_custom") or "").strip()
        return ""

    @staticmethod
    def _period_key(reset: str, today: date) -> str | None:
        """Clé de la période courante (None = pas de reset)."""
        if reset == "month":
            return today.strftime("%Y%m")
        if reset == "quarter":
            return f"{today.year}-T{(today.month - 1) // 3 + 1}"
        if reset == "semester":
            return f"{today.year}-S{1 if today.month <= 6 else 2}"
        if reset == "year":
            return today.strftime("%Y")
        return None

    def _compose(
        self,
        cfg: dict,
        seq: Sequence | None,
        current: int,
        agency_code: str = "",
        fallback: Sequence | None = None,
    ) -> str:
        """Compose la référence : [PREFIX]-[CODE]-SERIE[-SUFFIXE].

        ``suffix_position: before`` place le suffixe avant la série :
        ``DEV-AZG-1226-000012``.
        """
        source = seq if seq is not None else fallback
        prefix = str(cfg.get("prefix") or "").strip().strip("-")
        if not prefix and source is not None:
            prefix = (source.prefix or "").strip().strip("-")
        padding = int(cfg.get("padding") or (source.number_padding if source else 6) or 6)
        number_str = str(current).rjust(padding, "0")
        # Code court de l'établissement (D-03) : segment distinct du préfixe,
        # pour que deux sites ne puissent jamais produire le même numéro.
        code = (agency_code or "").strip().strip("-").upper()
        # Hors ligne, le code de l'auteur se colle au suffixe : ``1226JK``.
        suffix = self._resolve_suffix(cfg) + str(cfg.get("author") or "")
        tail = (
            (suffix, number_str)
            if cfg.get("suffix_position") == "before"
            else (number_str, suffix)
        )
        return "-".join(part for part in (prefix, code, *tail) if part)

    def _advance(self, seq: Sequence, cfg: dict) -> int:
        """Applique le reset périodique — renvoie le compteur de base."""
        reset = str(cfg.get("reset") or "never").lower()
        if reset not in VALID_RESETS:
            reset = "never"
        seq.reset = reset
        seq.number_padding = int(cfg.get("padding") or seq.number_padding or 6)
        current = seq.last_number
        key = self._period_key(reset, date.today())
        if key is not None:
            ranges = dict(seq.date_ranges or {})
            if ranges.get("last_period") != key:
                ranges["last_period"] = key
                seq.date_ranges = ranges
                current = 0
        return current

    async def _find(
        self, model: str, company_id: int, *, for_update: bool = False
    ) -> Sequence | None:
        """Compteur de l'établissement actif (le filtre tenant s'applique)."""
        stmt = select(Sequence).where(
            Sequence.model == model,
            Sequence.company_id == company_id,
            Sequence.is_active.is_(True),
        )
        if for_update:
            # Le compteur est souvent déjà en mémoire (chargé avec
            # l'entreprise) : sans relecture, une vente qui attendait le verrou
            # reprenait l'ancien numéro et échouait sur un doublon.
            await self.session.flush()
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def _template(self, model: str, company_id: int) -> Sequence | None:
        """Nomenclature de référence : premier compteur connu de l'entreprise.

        Lecture volontairement **hors périmètre établissement** : le site qui
        n'a pas encore de compteur doit hériter des réglages configurés
        (préfixe, longueur, réinitialisation) — jamais de son compteur.
        """
        stmt = (
            select(Sequence)
            .where(Sequence.model == model, Sequence.company_id == company_id)
            .order_by(Sequence.id)
            .limit(1)
            .execution_options(**{INCLUDE_ALL_AGENCIES: True})
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def _get_or_create(
        self, model: str, company_id: int, prefix: str | None, template_model: str
    ) -> Sequence:
        """Compteur ``model``, créé au besoin d'après celui de ``template_model``."""
        seq = await self._find(model, company_id, for_update=True)
        if seq is None:
            template = await self._template(template_model, company_id)
            seq = Sequence(
                company_id=company_id,
                # Estampillé aussi par le listener de flush ; explicite pour les
                # sessions sans contexte d'établissement (tâches, tests).
                agency_id=get_current_agency(),
                model=model,
                name=template.name if template else f"Sequence {model}",
                prefix=((template.prefix if template else "") or prefix or model.upper())[:10],
                suffix=(template.suffix if template else "") or "",
                number_padding=(template.number_padding if template else 4) or 4,
                number_increment=(template.number_increment if template else 1) or 1,
                last_number=0,
                reset=(template.reset if template else "never") or "never",
                is_active=True,
            )
            try:
                async with self.session.begin_nested():
                    self.session.add(seq)
            except IntegrityError:
                # Deux premières pièces au même instant : l'autre a créé le compteur.
                seq = await self._find(model, company_id, for_update=True)
                if seq is None:
                    raise
        elif prefix and not seq.prefix:
            seq.prefix = prefix
        return seq
