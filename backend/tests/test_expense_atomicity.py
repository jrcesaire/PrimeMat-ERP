"""Lot 2 — une dépense ne doit jamais exister sans écriture.

Le test injecte une panne comptable et vérifie le rollback complet ; il vérifie
aussi le refus des montants nuls/négatifs.
"""

from __future__ import annotations

import asyncio

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.core.services.setting_service import _CACHE
from app.core.tenant import reset_tenant_context, set_current_company
from app.modules.accounting.services.posting_service import PostingService
from app.modules.finance.models.expense import Expense
from app.modules.finance.schemas import ExpenseWrite
from app.modules.finance.services.expense_category_service import (
    ExpenseCategoryService,
)
from app.modules.finance.services.expense_service import ExpenseService

import app.main  # noqa: E402, F401


def test_expense_amount_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        ExpenseWrite(label="Carburant", category_id=1, amount=0)
    with pytest.raises(ValidationError):
        ExpenseWrite(label="Carburant", category_id=1, amount=-100)


def test_expense_posting_failure_rolls_back(monkeypatch) -> None:
    asyncio.run(_scenario(monkeypatch))


async def _scenario(monkeypatch) -> None:
    _CACHE.clear()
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
            set_current_company(company.id)
            await session.commit()

            category = (await ExpenseCategoryService(session, company.id).categories())[0]
            company_id = company.id

            async def boom(self, expense):  # noqa: ANN001
                raise RuntimeError("panne comptable simulée")

            monkeypatch.setattr(PostingService, "post_expense", boom)
            try:
                await ExpenseService(session, company_id).create_expense(
                    ExpenseWrite(label="Carburant", category_id=category.id, amount=25000)
                )
            except RuntimeError:
                pass
            else:
                raise AssertionError("L'échec comptable doit être propagé.")

            await session.rollback()
            count = await session.scalar(select(func.count()).select_from(Expense))
            assert count == 0, "La dépense ne doit pas rester sans écriture."
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()
