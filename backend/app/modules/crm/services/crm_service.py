"""Service CRM — logique métier des partenaires et chantiers."""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.services.copy_on_write import (
    copyable_values,
    ensure_local_copy,
    local_override,
)
from app.modules.crm.models.partner import Partner, Contact, PartnerAddress
from app.modules.crm.models.site import Site
from app.modules.crm.schemas import PartnerCreate, PartnerUpdate, SiteCreate
from app.modules.crm.services.auxiliary_account_service import (
    FIELDS,
    ROLES_BY_FIELD,
    AuxiliaryAccountService,
)

logger = logging.getLogger(__name__)


def set_main_address(partner: Partner, addresses: list[dict] | None) -> None:
    """Met à jour l'adresse principale avec les seuls champs fournis, ou la crée."""
    if not addresses:
        return
    if partner.addresses:
        main = next((a for a in partner.addresses if a.is_primary), partner.addresses[0])
        for field, value in addresses[0].items():
            setattr(main, field, value)
    else:
        partner.addresses.append(
            PartnerAddress(**addresses[0], company_id=partner.company_id)
        )


class CrmService:
    """Service du module CRM."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ------------------------------------------------------------------ #
    # Partenaires
    # ------------------------------------------------------------------ #
    async def create_partner(
        self, data: PartnerCreate, company_id: int | None = None
    ) -> Partner:
        partner = Partner()
        for field in ("name", "code", "role", "entity_type", "gender",
                      "phone", "email", "website", "tax_number",
                      "registration_number", "credit_limit",
                      "payment_terms_days", "default_discount", "delivery_days",
                      "other_type"):
            if getattr(data, field, None) is not None:
                setattr(partner, field, getattr(data, field))

        # Héritage du tenant multi-entreprise
        if company_id:
            partner.company_id = company_id
            for contact_data in data.contacts:
                contact = Contact(**contact_data.model_dump())
                contact.company_id = company_id
                partner.contacts.append(contact)
            for addr_data in data.addresses:
                addr = PartnerAddress(**addr_data.model_dump())
                addr.company_id = company_id
                partner.addresses.append(addr)
        else:
            for contact_data in data.contacts:
                partner.contacts.append(Contact(**contact_data.model_dump()))
            for addr_data in data.addresses:
                partner.addresses.append(PartnerAddress(**addr_data.model_dump()))

        self.check_other_type(partner)
        self.session.add(partner)
        await self.session.flush()
        await self._save(partner, data.model_dump(include=set(FIELDS)))
        return partner

    @staticmethod
    def check_other_type(partner: Partner) -> None:
        """Un « autre tiers » dit ce qu'il est ; les autres rôles n'ont pas de type."""
        kind = (partner.other_type or "").strip()
        partner.other_type = kind if partner.role == "other" and kind else None
        if partner.role == "other" and not kind:
            raise ValueError("Précisez le type de ce tiers (associé, bailleur…).")

    async def _save(self, partner: Partner, accounts: dict) -> None:
        """Attribue les comptes auxiliaires fournis, puis valide l'ensemble."""
        try:
            await AuxiliaryAccountService(self.session).assign(partner, accounts)
            await self.session.commit()
        except IntegrityError as exc:
            # Deux saisies simultanées du même numéro : la base tranche.
            await self.session.rollback()
            raise ValueError(
                "Ce compte auxiliaire vient d'être attribué à un autre tiers."
            ) from exc
        except ValueError:
            await self.session.rollback()
            raise
        await self.session.refresh(partner)

    async def get_partner(self, partner_id: int) -> Partner | None:
        return await self.session.get(Partner, partner_id)

    async def list_partners(
        self,
        skip: int = 0,
        limit: int = 100,
        role: str | None = None,
        search: str | None = None,
        archived: bool | None = None,
        sort: str | None = None,
        order: str = "asc",
    ) -> list[Partner]:
        """Partenaires paginés, filtrables et triables (lots L1/L7)."""
        from app.shared.query import apply_sort

        stmt = select(Partner)
        if role:
            stmt = stmt.where(Partner.role.in_((role, "both")))
        if archived is not None:
            stmt = stmt.where(Partner.is_active.is_(not archived))
        if search:
            like = f"%{search}%"
            stmt = stmt.where(
                (Partner.name.ilike(like))
                | (Partner.phone.ilike(like))
                | (Partner.email.ilike(like))
                | (Partner.customer_account.like(like))
                | (Partner.supplier_account.like(like))
                | (Partner.other_account.like(like))
                | (Partner.other_type.ilike(like))
            )
        stmt = apply_sort(
            stmt,
            {
                "name": Partner.name,
                "code": Partner.code,
                "role": Partner.role,
            },
            sort,
            order,
            default_column=Partner.name,
        )
        result = await self.session.execute(stmt.offset(skip).limit(limit))
        return list(result.scalars().all())

    async def count_partners(
        self,
        role: str | None = None,
        search: str | None = None,
        archived: bool | None = None,
    ) -> int:
        """Nombre total de partenaires (mêmes filtres que `list_partners`)."""
        from app.shared.query import count_query

        stmt = select(Partner.id)
        if role:
            stmt = stmt.where(Partner.role.in_((role, "both")))
        if archived is not None:
            stmt = stmt.where(Partner.is_active.is_(not archived))
        if search:
            like = f"%{search}%"
            stmt = stmt.where(
                (Partner.name.ilike(like))
                | (Partner.phone.ilike(like))
                | (Partner.email.ilike(like))
                | (Partner.customer_account.like(like))
                | (Partner.supplier_account.like(like))
                | (Partner.other_account.like(like))
                | (Partner.other_type.ilike(like))
            )
        return int((await self.session.execute(count_query(stmt))).scalar_one())

    async def local_copy(self, partner: Partner, agency_id: int) -> Partner:
        """Version de l'établissement, créée au besoin avec adresses et contacts."""
        root_id = partner.override_of_id or partner.id
        existing = await local_override(self.session, Partner, root_id, agency_id)
        if existing is not None:
            return existing
        await self.session.refresh(partner, ["addresses", "contacts"])
        copy = await ensure_local_copy(self.session, Partner, partner, agency_id)
        for model, rows in (
            (PartnerAddress, partner.addresses), (Contact, partner.contacts)
        ):
            for row in rows:
                self.session.add(model(**{**copyable_values(row), "partner_id": copy.id}))
        await self.session.flush()
        return copy

    async def update_partner(self, partner_id: int, data: PartnerUpdate) -> Partner | None:
        partner = await self.session.get(Partner, partner_id)
        if partner is None:
            return None
        values = data.model_dump(exclude_unset=True)
        accounts = {field: values.pop(field) for field in FIELDS if field in values}
        addresses = values.pop("addresses", None)
        if addresses:
            # La fiche peut déjà être en session sans ses adresses (contrôle
            # d'accès) : les charger ici, un accès différé échouerait.
            await self.session.refresh(partner, ["addresses"])
        for field, value in values.items():
            if value is not None:
                setattr(partner, field, value)
        try:
            self.check_other_type(partner)
        except ValueError:
            await self.session.rollback()
            raise
        set_main_address(partner, addresses)
        # Un compte ne survit pas au rôle qui le justifiait.
        for field, roles in ROLES_BY_FIELD.items():
            if partner.role not in roles and getattr(partner, field):
                accounts[field] = None
        await self.session.flush()
        await self._save(partner, accounts)
        return partner

    # ------------------------------------------------------------------ #
    # Chantiers (sites)
    # ------------------------------------------------------------------ #
    async def create_site(self, partner: Partner, data: SiteCreate) -> Site:
        site = Site(
            **data.model_dump(), partner_id=partner.id, company_id=partner.company_id
        )
        self.session.add(site)
        await self.session.commit()
        await self.session.refresh(site)
        return site

    async def list_sites(self, partner_id: int | None = None) -> list[Site]:
        stmt = select(Site).order_by(Site.id)
        if partner_id:
            stmt = stmt.where(Site.partner_id == partner_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_site(self, site_id: int) -> Site | None:
        return await self.session.get(Site, site_id)

    async def delete_site(self, site_id: int) -> bool:
        site = await self.session.get(Site, site_id)
        if site is None:
            return False
        await self.session.delete(site)
        await self.session.commit()
        return True