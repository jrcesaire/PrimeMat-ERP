"""Paramètres hiérarchiques (D-07) : global → entreprise → établissement.

Vérifie, sur une vraie session SQLAlchemy, que la valeur la plus spécifique
l'emporte, que le cache est bien indexé par portée et que « revenir au réglage
du groupe » fait retomber la cascade au niveau supérieur.
"""

from __future__ import annotations

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Agency, Company
from app.core.models.setting import Setting
from app.core.services.setting_service import _CACHE, SettingService
from app.core.tenant import (
    reset_tenant_context,
    set_current_agency,
    set_current_company,
)


def test_cascade_des_parametres() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        tables = [Company.__table__, Agency.__table__, Setting.__table__]
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(sync, tables=tables)
            )

        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company = Company(name="GEA", code="GEA")
            session.add(company)
            await session.flush()
            hq = Agency(company_id=company.id, name="Siège", short_code="AZG")
            yop = Agency(company_id=company.id, name="Yopougon", short_code="YOP")
            other = Agency(company_id=company.id, name="Bouaké", short_code="BKE")
            session.add_all([hq, yop, other])
            await session.flush()

            # Trois niveaux pour la même clé.
            session.add_all(
                [
                    Setting(key="probe", value="global", type="string"),
                    Setting(
                        key="probe",
                        value="entreprise",
                        type="string",
                        company_id=company.id,
                    ),
                    Setting(
                        key="probe",
                        value="site",
                        type="string",
                        company_id=company.id,
                        agency_id=yop.id,
                    ),
                ]
            )
            await session.commit()

            service = SettingService(session)

            # 1) L'entreprise voit sa règle, le site surchargé voit la sienne.
            set_current_company(company.id)
            set_current_agency(hq.id)
            assert await service.get("probe") == "entreprise"
            assert await service.resolve("probe") == (
                "entreprise",
                (company.id, None),
            )

            set_current_agency(yop.id)
            assert await service.get("probe") == "site"
            assert await service.resolve("probe") == ("site", (company.id, yop.id))

            # 2) Un autre site retombe sur la règle de l'entreprise.
            set_current_agency(other.id)
            assert await service.get("probe") == "entreprise"

            # 3) Admin système sans contexte : la plus spécifique l'emporte.
            set_current_company(None)
            set_current_agency(None)
            assert await service.get("probe") == "site"

            # 4) Une clé inconnue renvoie le défaut fourni.
            assert await service.get("inconnue", "défaut") == "défaut"

            # 5) Écriture d'une surcharge : le cache de la clé est invalidé.
            set_current_company(company.id)
            set_current_agency(hq.id)
            assert await service.get("probe") == "entreprise"
            await service.set(
                "probe", "site-2", "string", False, None, company.id, hq.id
            )
            assert await service.get("probe") == "site-2"

            # 6) « Revenir au réglage du groupe ».
            assert await service.reset("probe", company.id, hq.id) is True
            assert await service.get("probe") == "entreprise"
            assert await service.reset("probe", company.id, hq.id) is False

            # 7) get_all applique la même cascade.
            set_current_agency(yop.id)
            assert (await service.get_all(company.id, False, yop.id))["probe"] == "site"
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()
