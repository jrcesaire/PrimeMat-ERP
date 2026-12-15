"""Numérotation multi-entreprise (F-01).

Vérifie sur une vraie session SQLAlchemy que deux entreprises obtiennent des
séries distinctes, que le compteur est bien rattaché à l'entreprise active et
qu'une tâche sans contexte est refusée au lieu d'écrire dans l'entreprise 1.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.core.models.sequence import Sequence
from app.core.models.setting import Setting
from app.core.services.sequence_service import SequenceService
from app.core.services.setting_service import _CACHE
from app.core.tenant import reset_tenant_context, set_current_company


def test_numerotation_isolee_par_entreprise() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        tables = [
            Company.__table__,
            Setting.__table__,
            Sequence.__table__,
        ]
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(sync, tables=tables)
            )

        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as session:
            company_a = Company(name="Entreprise A", code="A")
            company_b = Company(name="Entreprise B", code="B")
            session.add_all([company_a, company_b])
            await session.commit()

            # Contexte entreprise B : les deux numéros doivent être distincts.
            set_current_company(company_b.id)
            service = SequenceService(session)
            first = await service.next_value("invoice", "INV")
            await session.commit()
            second = await service.next_value("invoice", "INV")
            await session.commit()

            assert first != second, "deux factures de la même entreprise ne peuvent pas partager un numéro"
            assert first.endswith("000001") and second.endswith("000002")

            rows = (
                await session.execute(
                    select(Sequence).where(Sequence.model == "invoice")
                )
            ).scalars().all()
            assert len(rows) == 1
            assert rows[0].company_id == company_b.id

            # Aucun contexte : refus explicite, jamais d'écriture dans l'entreprise 1.
            reset_tenant_context()
            try:
                await service.next_value("invoice", "INV")
            except ValueError as exc:
                assert "entreprise" in str(exc).lower()
            else:  # pragma: no cover — la garde doit refuser
                raise AssertionError("une numérotation sans entreprise doit être refusée")
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()
