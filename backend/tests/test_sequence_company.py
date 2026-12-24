"""Numérotation multi-entreprise (F-01).

Vérifie sur une vraie session SQLAlchemy que deux entreprises obtiennent des
séries distinctes, que le compteur est bien rattaché à l'entreprise active et
qu'une tâche sans contexte est refusée au lieu d'écrire dans l'entreprise 1.
Vérifie aussi que deux factures peuvent porter la même référence dans deux
entreprises différentes : l'unicité est désormais ``(company_id, reference)``.
"""

from __future__ import annotations

import asyncio
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.core.models.sequence import Sequence
from app.core.services.sequence_service import SequenceService
from app.core.services.setting_service import _CACHE
from app.core.tenant import reset_tenant_context, set_current_company
from app.modules.crm.models.partner import Partner
from app.modules.invoicing.models.invoice import Invoice

import app.main  # noqa: E402, F401  (enregistre tous les modèles)


def test_numerotation_isolee_par_entreprise() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(sync)
            )

        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company_a = Company(name="Entreprise A", code="A")
            company_b = Company(name="Entreprise B", code="B")
            session.add_all([company_a, company_b])
            await session.flush()
            partner_a = Partner(
                company_id=company_a.id,
                name="Client A",
                role="client",
                entity_type="entreprise",
            )
            partner_b = Partner(
                company_id=company_b.id,
                name="Client B",
                role="client",
                entity_type="entreprise",
            )
            session.add_all([partner_a, partner_b])
            await session.commit()

            # Chaque entreprise possède son propre compteur.
            service = SequenceService(session)
            set_current_company(company_a.id)
            ref_a = await service.next_value("invoice", "INV")
            ref_a2 = await service.next_value("invoice", "INV")
            await session.commit()
            set_current_company(company_b.id)
            ref_b = await service.next_value("invoice", "INV")
            await session.commit()

            assert ref_a.endswith("000001")
            assert ref_a2.endswith("000002")
            assert ref_b.endswith("000001")

            reset_tenant_context()
            rows = (
                await session.execute(
                    select(Sequence).where(Sequence.model == "invoice")
                )
            ).scalars().all()
            assert len(rows) == 2
            assert {row.company_id for row in rows} == {company_a.id, company_b.id}

            # Les deux entreprises peuvent porter la même référence : l'unicité
            # est limitée à ``(company_id, reference)``.
            session.add_all(
                [
                    Invoice(
                        company_id=company_a.id,
                        reference=ref_a,
                        partner_id=partner_a.id,
                        status="draft",
                        invoice_date=date.today(),
                        amount_untaxed=10,
                        amount_total=10,
                    ),
                    Invoice(
                        company_id=company_b.id,
                        reference=ref_b,
                        partner_id=partner_b.id,
                        status="draft",
                        invoice_date=date.today(),
                        amount_untaxed=10,
                        amount_total=10,
                    ),
                ]
            )
            await session.commit()
            invoices = (
                await session.execute(select(Invoice).order_by(Invoice.id))
            ).scalars().all()
            assert {inv.company_id for inv in invoices} == {
                company_a.id,
                company_b.id,
            }

            # Aucun contexte : refus explicite, jamais d'écriture dans l'entreprise 1.
            try:
                await service.next_value("invoice", "INV")
            except ValueError as exc:
                assert "entreprise" in str(exc).lower()
            else:  # pragma: no cover — la garde doit refuser
                raise AssertionError(
                    "une numérotation sans entreprise doit être refusée"
                )
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()
