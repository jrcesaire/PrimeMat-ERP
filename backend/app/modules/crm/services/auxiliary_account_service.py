"""Comptes auxiliaires des tiers.

Le compte auxiliaire identifie le grand livre d'un client, d'un fournisseur ou d'un
autre tiers (associé, bailleur, organisme…).
Il se forme du compte collectif suivi du numéro du tiers, sur une longueur fixe
réglée par l'entreprise : client n° 1 au compte 4111 → ``4111001`` sur sept chiffres.
Sans longueur fixe, un logiciel qui complète les comptes par des zéros confondrait
41111 (n° 1) et 411110 (n° 10). Les écritures restent centralisées au compte collectif (411,
401) ; le tiers porté par chaque ligne les rattache à son grand livre.
"""
from __future__ import annotations

from typing import Any, Literal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.relay import state as relay_state
from app.core.tenant import INCLUDE_ALL_AGENCIES
from app.modules.accounting.data import (
    auxiliary_roots,
    get_chart,
    other_partner_roots,
    significant_code,
)
from app.modules.crm.models.partner import Partner
from app.modules.crm.services.partner_family import partner_family

PartnerKind = Literal["customer", "supplier", "other"]

#: Champ du tiers, nature et rôles concernés, par type de compte.
FIELDS: dict[str, PartnerKind] = {
    "customer_account": "customer",
    "supplier_account": "supplier",
    "other_account": "other",
}
_COLUMNS = {
    "customer": Partner.customer_account,
    "supplier": Partner.supplier_account,
    "other": Partner.other_account,
}
_ROLES = {
    "customer": ("client", "both"),
    "supplier": ("supplier", "both"),
    "other": ("other",),
}
_NOUNS = {"customer": "client", "supplier": "fournisseur", "other": "autre tiers"}

#: Rôles qui justifient chaque champ de compte.
ROLES_BY_FIELD = {field: _ROLES[kind] for field, kind in FIELDS.items()}

_EVERYWHERE = {INCLUDE_ALL_AGENCIES: True}


def max_number(root: str, digits: int) -> int:
    """Plus grand numéro attribuable (4111 sur sept chiffres → 999)."""
    return 10 ** (digits - len(root)) - 1


def compose_account(root: str, number: int, digits: int) -> str:
    """Compte auxiliaire : ``4111`` et 1 sur sept chiffres → ``4111001``."""
    return f"{root}{number:0{digits - len(root)}d}"


class AuxiliaryAccountService:
    """Attribution et contrôle des comptes auxiliaires."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _digits(self, company_id: int) -> int:
        from app.modules.accounting.services.account_service import AccountService

        return (await AccountService(self.session).digits(company_id))[1]

    async def _roots(self, company_id: int, kind: PartnerKind) -> list[dict[str, str]]:
        """Comptes collectifs utilisables, le plus courant en tête."""
        # Import différé : la comptabilité dépend elle-même des tiers.
        from app.modules.accounting.services.account_service import AccountService

        template = await AccountService(self.session).company_template(company_id)
        labels = {significant_code(code): label for code, label, _ in get_chart(template)}
        if kind == "other":
            return [
                {"code": code, "label": labels[code]}
                for code in other_partner_roots(template)
            ]
        return [
            {"code": code, "label": labels.get(code, code)}
            for code in auxiliary_roots(template, kind)
        ]

    async def suggest(
        self, company_id: int, kind: PartnerKind, root: str | None = None
    ) -> dict[str, Any]:
        """Prochain numéro libre pour un compte collectif."""
        roots = await self._roots(company_id, kind)
        digits = await self._digits(company_id)
        codes = [item["code"] for item in roots]
        if kind == "other" and root not in codes:
            # Aucun compte ne s'impose pour un « autre tiers » : il se choisit.
            return {
                "kind": kind, "roots": roots, "root": "",
                "length": digits, "number": None, "account": None,
            }
        chosen = root if root in codes else codes[0]
        column = _COLUMNS[kind]
        used = await self.session.execute(
            select(column)
            .where(Partner.company_id == company_id, column.like(f"{chosen}%"))
            .execution_options(**_EVERYWHERE)
        )
        taken = {int(account[len(chosen):]) for account in used.scalars()}
        number = max(taken, default=0) + 1
        if number > max_number(chosen, digits):
            # Fin de série : on reprend le premier numéro resté libre.
            number = next(
                (n for n in range(1, max_number(chosen, digits) + 1) if n not in taken), 0
            )
        return {
            "kind": kind,
            "roots": roots,
            "root": chosen,
            "length": digits,
            # ``None`` : tous les numéros de ce compte collectif sont pris.
            "number": number or None,
            "account": compose_account(chosen, number, digits) if number else None,
        }

    async def assign(self, partner: Partner, values: dict[str, Any]) -> None:
        """Attribue les comptes demandés (sans commit) ; ``None`` les retire.

        ``values`` ne contient que les champs réellement fournis. Le compte est
        porté par toutes les fiches du tiers.
        """
        if relay_state.active():
            # Deux succursales prendraient le même numéro : le serveur attribue
            # le compte quand la fiche lui parvient.
            return
        for field, kind in FIELDS.items():
            if field not in values:
                continue
            account = "".join(str(values[field] or "").split()) or None
            if account is not None:
                account = await self._checked(partner, kind, account)
            if account == getattr(partner, field):
                continue
            family = await partner_family(self.session, partner)
            await self.session.execute(
                update(Partner)
                .where(Partner.id.in_(family))
                .values({field: account})
                .execution_options(synchronize_session="evaluate", **_EVERYWHERE)
            )

    async def _checked(self, partner: Partner, kind: PartnerKind, account: str) -> str:
        """Compte contrôlé, ramené à sa longueur fixe (``41111`` → ``4111001``)."""
        noun = _NOUNS[kind]
        if partner.role not in _ROLES[kind]:
            raise ValueError(
                f"« {partner.name} » n'est pas un {noun} : aucun compte auxiliaire "
                f"{noun} ne peut lui être attribué."
            )
        roots = [item["code"] for item in await self._roots(partner.company_id, kind)]
        digits = await self._digits(partner.company_id)
        root = next((code for code in roots if account.startswith(code)), None)
        number = account[len(root):] if root else ""
        if root is None and kind == "other":
            raise ValueError(
                f"Compte « {account} » invalide pour un autre tiers : choisissez un "
                "compte de détail des classes 1 à 5, hors comptes clients et "
                f"fournisseurs, par exemple {compose_account('4711', 1, digits)}."
            )
        if not (number.isascii() and number.isdigit() and int(number) > 0):
            raise ValueError(
                f"Compte auxiliaire {noun} « {account} » invalide : il se compose du "
                f"compte collectif ({', '.join(roots)}) suivi du numéro du {noun}, "
                f"par exemple {compose_account(roots[0], 1, digits)}."
            )
        if int(number) > max_number(root, digits):
            raise ValueError(
                f"Compte auxiliaire {noun} « {account} » trop long : le compte "
                f"{root} accepte les numéros 1 à {max_number(root, digits)}."
            )
        account = compose_account(root, int(number), digits)

        family = await partner_family(self.session, partner)
        owner = await self.session.scalar(
            select(func.min(Partner.name))
            .where(
                Partner.company_id == partner.company_id,
                _COLUMNS[kind] == account,
                Partner.id.not_in(family),
            )
            .execution_options(**_EVERYWHERE)
        )
        if owner is not None:
            raise ValueError(
                f"Le compte auxiliaire {account} est déjà attribué à « {owner} »."
            )
        return account
