"""Vendabilité catalogue (P1) — produit désactivé ou catégorie inactive."""

from __future__ import annotations

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.modules.catalogue.models.product import Product, ProductCategory
from app.modules.catalogue.services.product_agency_service import assert_available

import app.main  # noqa: E402, F401


def test_produit_non_vendable_refuse() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync, tables=list(Base.metadata.sorted_tables)
                )
            )

        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company = Company(name="GEA", code="GEA")
            session.add(company)
            await session.flush()
            category = ProductCategory(
                company_id=company.id, name="Ciment", code="CIM", is_active=False
            )
            product = Product(
                company_id=company.id,
                reference="CIM-50",
                name="Ciment 50 kg",
                sale_mode="unit",
                selling_price=5000,
                category_id=None,
            )
            session.add_all([product, category])
            await session.commit()

            await assert_available(session, product, None)

            product.enable_sales = False
            await session.commit()
            try:
                await assert_available(session, product, None)
            except ValueError as exc:
                assert "désactivée" in str(exc)
            else:  # pragma: no cover
                raise AssertionError("un produit non vendable doit être refusé")

            product.enable_sales = True
            product.category_id = category.id
            await session.commit()
            try:
                await assert_available(session, product, None)
            except ValueError as exc:
                assert "inactive" in str(exc)
            else:  # pragma: no cover
                raise AssertionError("une catégorie inactive doit être refusée")

            product.status = "archived"
            await session.commit()
            try:
                await assert_available(session, product, None)
            except ValueError as exc:
                assert "archivé" in str(exc)
            else:  # pragma: no cover
                raise AssertionError("un produit archivé doit être refusé")
    finally:
        await engine.dispose()
