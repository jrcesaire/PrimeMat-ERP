"""Numérotation par établissement (D-03) : séries indépendantes et code court.

Vérifie, sur une vraie session SQLAlchemy :

- le compteur historique du siège est conservé et préfixé par son code ;
- un site qui n'a jamais numéroté ouvre **sa** série (000001) en héritant de la
  nomenclature de l'entreprise ;
- les deux séries avancent indépendamment ;
- sans établissement actif (tâches système), la composition reste celle d'avant
  le multi-établissement.
"""

from __future__ import annotations

import asyncio
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Agency, Company
from app.core.models.sequence import Sequence
from app.core.models.setting import Setting
from app.core.services.sequence_service import SequenceService
from app.core.services.setting_service import _CACHE
from app.core.tenant import (
    reset_tenant_context,
    set_current_agency,
    set_current_company,
)


def test_numerotation_independante_par_etablissement() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        tables = [
            Company.__table__,
            Agency.__table__,
            Setting.__table__,
            Sequence.__table__,
        ]
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(sync, tables=tables)
            )

        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company = Company(name="GEA", code="GEA")
            session.add(company)
            await session.flush()

            hq = Agency(
                company_id=company.id,
                name="Siège",
                code="AG-01",
                short_code="AZG",
                is_headquarters=True,
            )
            yop = Agency(
                company_id=company.id,
                name="Yopougon",
                code="AG-02",
                short_code="YOP",
            )
            session.add_all([hq, yop])
            # Les identifiants ne sont attribués qu'au flush : sans lui, la
            # séquence ci-dessous serait enregistrée sans établissement.
            await session.flush()
            assert hq.id is not None and yop.id is not None and hq.id != yop.id
            session.add(
                Setting(
                    key="doc_nomenclature",
                    value=json.dumps(
                        {
                            "quote": {
                                "prefix": "DEV",
                                "padding": 4,
                                "reset": "never",
                                "suffix_type": "none",
                            }
                        }
                    ),
                    type="json",
                    is_public=True,
                    company_id=company.id,
                )
            )
            # Compteur historique de l'entreprise, rattaché au siège.
            session.add(
                Sequence(
                    company_id=company.id,
                    agency_id=hq.id,
                    model="quote",
                    name="Devis",
                    prefix="DEV",
                    number_padding=4,
                    number_increment=1,
                    last_number=7,
                    reset="never",
                    is_active=True,
                    date_ranges={},
                )
            )
            await session.commit()

            service = SequenceService(session)
            set_current_company(company.id)

            # 1) Siège : poursuit sa série, préfixée par son code.
            set_current_agency(hq.id)
            assert await service.agency_code() == "AZG"
            assert await service.preview("quote", company.id) == "DEV-AZG-0008"
            assert await service.next_value("quote", company_id=company.id) == "DEV-AZG-0008"

            # 2) Site : série propre, préfixée par SON code.
            set_current_agency(yop.id)
            assert await service.agency_code() == "YOP"
            assert await service.preview("quote", company.id) == "DEV-YOP-0001"
            assert await service.next_value("quote", company_id=company.id) == "DEV-YOP-0001"
            assert await service.next_value("quote", company_id=company.id) == "DEV-YOP-0002"

            # 3) Retour au siège : son compteur n'a pas été touché par le site.
            set_current_agency(hq.id)
            assert await service.preview("quote", company.id) == "DEV-AZG-0009"

            rows = (
                await session.execute(
                    select(Sequence).execution_options(include_all_agencies=True)
                )
            ).scalars().all()
            per_agency = {(row.agency_id, row.model): row.last_number for row in rows}
            assert per_agency[(hq.id, "quote")] == 8
            assert per_agency[(yop.id, "quote")] == 2

            # 4) Sans établissement actif : composition historique, sans code.
            set_current_agency(None)
            assert "-AZG-" not in await service.preview("quote", company.id)
            assert "-YOP-" not in await service.preview("quote", company.id)
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()
