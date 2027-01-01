"""Catégories de dépenses : liste par défaut, comptes admis, modification."""
from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenant import INCLUDE_ALL_AGENCIES
from app.modules.accounting.data import significant_code, to_digits
from app.modules.accounting.models.account import Account
from app.modules.accounting.services.account_service import (
    ACCOUNT_FETCH_LIMIT,
    AccountService,
)
from app.modules.finance.data import (
    DEFAULT_CATEGORIES,
    LEGACY_CATEGORIES,
    reserved_module,
)
from app.modules.finance.models.expense import Expense, ExpenseCategory
from app.modules.finance.schemas import ExpenseCategoryWrite


class ExpenseCategoryService:
    def __init__(self, session: AsyncSession, company_id: int):
        self.session = session
        self.company_id = company_id

    # -- Comptes admis ------------------------------------------------- #
    async def charge_accounts(self) -> list[Account]:
        """Comptes de charge de détail, actifs, qu'aucun module n'alimente."""
        accounts = AccountService(self.session)
        await accounts.ensure_seeded(self.company_id)
        digits, _ = await accounts.digits(self.company_id)
        rows = await accounts.list_accounts(
            self.company_id, account_class="6", limit=ACCOUNT_FETCH_LIMIT
        )
        rows = [row for row in rows if len(row.code) == digits]
        # Triés, les subdivisions d'un compte le suivent immédiatement.
        keys = sorted({significant_code(row.code) for row in rows})
        parents = {
            code for code, following in zip(keys, keys[1:]) if following.startswith(code)
        }
        return [
            row
            for row in rows
            if significant_code(row.code) not in parents
            and reserved_module(row.code) is None
            # Rabais obtenus (60x9) : ils diminuent les achats.
            and not (row.code.startswith("60") and row.code[3] == "9")
        ]

    async def _check_account(self, code: str) -> None:
        if module := reserved_module(code):
            raise ValueError(
                f"Le compte {code} est déjà alimenté par : {module}. "
                "Une dépense y serait comptée deux fois."
            )
        if code not in {row.code for row in await self.charge_accounts()}:
            raise ValueError(
                f"Le compte {code} ne convient pas : choisissez un compte de charge "
                "actif et sans subdivision."
            )

    # -- Liste --------------------------------------------------------- #
    async def _rows(self) -> list[ExpenseCategory]:
        return list(
            (
                await self.session.execute(
                    select(ExpenseCategory)
                    .where(ExpenseCategory.company_id == self.company_id)
                    .order_by(ExpenseCategory.position, ExpenseCategory.name)
                )
            ).scalars()
        )

    async def _create_defaults(self) -> None:
        names = {row.code for row in await self.charge_accounts()}
        digits, _ = await AccountService(self.session).digits(self.company_id)
        rows: list[ExpenseCategory] = []
        for position, (group, name, code) in enumerate(DEFAULT_CATEGORIES):
            account = to_digits(code, digits)
            if account not in names:
                account = to_digits(code[:3], digits)
            if account in names:
                rows.append(
                    ExpenseCategory(
                        company_id=self.company_id, name=name, group_name=group,
                        account_code=account, position=position,
                    )
                )
        try:
            async with self.session.begin_nested():
                self.session.add_all(rows)
        except IntegrityError:
            return  # Créées au même instant par une autre requête.
        by_name = {row.name: row for row in rows}
        for legacy, name in LEGACY_CATEGORIES.items():
            if category := by_name.get(name):
                await self.session.execute(
                    update(Expense)
                    .where(
                        Expense.company_id == self.company_id,
                        Expense.category_id.is_(None),
                        Expense.category == legacy,
                    )
                    .values(category_id=category.id, category=category.name)
                    .execution_options(synchronize_session=False)
                )
        await self.session.commit()

    async def categories(self) -> list[ExpenseCategory]:
        """Catégories de l'entreprise ; la liste par défaut est créée au besoin."""
        rows = await self._rows()
        if not rows:
            await self._create_defaults()
            rows = await self._rows()
        return rows

    async def list_with_usage(self) -> list[ExpenseCategory]:
        rows = await self.categories()
        usage = await self._usage()
        names = {
            code: name
            for code, name in (
                await self.session.execute(
                    select(Account.code, Account.name).where(
                        Account.company_id == self.company_id,
                        Account.code.in_({row.account_code for row in rows}),
                    )
                )
            ).all()
        }
        for row in rows:
            row.usage = usage.get(row.id, 0)
            row.account_name = names.get(row.account_code)
        return rows

    async def _usage(self) -> dict[int, int]:
        result = await self.session.execute(
            select(Expense.category_id, func.count(Expense.id))
            .where(Expense.company_id == self.company_id)
            .group_by(Expense.category_id)
            # Tous les établissements : la catégorie leur est commune.
            .execution_options(**{INCLUDE_ALL_AGENCIES: True})
        )
        return {category_id: count for category_id, count in result.all()}

    async def get(self, category_id: int) -> ExpenseCategory | None:
        return (
            await self.session.execute(
                select(ExpenseCategory).where(
                    ExpenseCategory.id == category_id,
                    ExpenseCategory.company_id == self.company_id,
                )
            )
        ).scalar_one_or_none()

    # -- Écriture ------------------------------------------------------ #
    async def _save(self) -> None:
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ValueError("Une catégorie porte déjà ce nom.") from exc

    async def _with_full_account(self, data: ExpenseCategoryWrite) -> ExpenseCategoryWrite:
        code = await AccountService(self.session).match_code(
            self.company_id, data.account_code
        )
        return data.model_copy(update={"account_code": code})

    async def create(self, data: ExpenseCategoryWrite) -> ExpenseCategory:
        rows = await self.categories()
        data = await self._with_full_account(data)
        await self._check_account(data.account_code)
        category = ExpenseCategory(
            company_id=self.company_id,
            position=max((row.position for row in rows), default=-1) + 1,
            **data.model_dump(),
        )
        self.session.add(category)
        await self._save()
        return category

    async def update(
        self, category: ExpenseCategory, data: ExpenseCategoryWrite
    ) -> ExpenseCategory:
        """Ne touche à aucune dépense déjà enregistrée."""
        data = await self._with_full_account(data)
        if data.account_code != category.account_code:
            await self._check_account(data.account_code)
        for field, value in data.model_dump().items():
            setattr(category, field, value)
        await self._save()
        return category

    async def delete(self, category: ExpenseCategory) -> None:
        if (await self._usage()).get(category.id):
            raise ValueError(
                "Cette catégorie a déjà servi : désactivez-la au lieu de la supprimer."
            )
        await self.session.delete(category)
        await self.session.commit()
