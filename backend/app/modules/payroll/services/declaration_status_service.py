"""Suivi des statuts de déclaration (brouillon → déposé → payé)."""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.payroll.models.declaration import PayrollDeclaration

TYPES = {"cnps", "its", "cmu", "fdfp", "dgi"}
STATUSES = {"draft", "generated", "filed", "paid"}
_TRANSITIONS = {
    "draft": {"generated"},
    "generated": {"filed"},
    "filed": {"paid"},
    "paid": set(),
}


class DeclarationStatusService:
    """Persiste et expose l'avancement d'une déclaration mensuelle."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(
        self, company_id: int, declaration_type: str, period_id: int
    ) -> dict:
        declaration = await self._find(company_id, declaration_type, period_id)
        if declaration is None:
            return {
                "declaration_type": declaration_type,
                "period_id": period_id,
                "status": "draft",
                "reference": None,
                "amount": 0.0,
                "filed_at": None,
                "paid_at": None,
                "notes": None,
            }
        return self._dict(declaration)

    async def set_status(
        self,
        company_id: int,
        declaration_type: str,
        period_id: int,
        status: str,
        *,
        reference: str | None = None,
        amount: float | None = None,
        notes: str | None = None,
    ) -> dict:
        if declaration_type not in TYPES:
            raise ValueError(f"Type de déclaration inconnu : {declaration_type}")
        if status not in STATUSES:
            raise ValueError(f"Statut de déclaration inconnu : {status}")

        declaration = await self._find(company_id, declaration_type, period_id)
        if declaration is None:
            declaration = PayrollDeclaration(
                company_id=company_id,
                declaration_type=declaration_type,
                period_id=period_id,
                status="draft",
            )
            self.session.add(declaration)
            await self.session.flush()
        elif status != declaration.status and status not in _TRANSITIONS.get(
            declaration.status, set()
        ):
            raise ValueError(
                f"Transition {declaration.status} → {status} non autorisée."
            )

        declaration.status = status
        if reference is not None:
            declaration.reference = reference
        if amount is not None:
            declaration.amount = amount
        if notes is not None:
            declaration.notes = notes
        now = datetime.now(UTC)
        if status == "filed" and declaration.filed_at is None:
            declaration.filed_at = now
        if status == "paid" and declaration.paid_at is None:
            declaration.paid_at = now
        await self.session.flush()
        await self.session.commit()
        return self._dict(declaration)

    async def _find(
        self, company_id: int, declaration_type: str, period_id: int
    ) -> PayrollDeclaration | None:
        result = await self.session.execute(
            select(PayrollDeclaration).where(
                PayrollDeclaration.company_id == company_id,
                PayrollDeclaration.declaration_type == declaration_type,
                PayrollDeclaration.period_id == period_id,
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _dict(declaration: PayrollDeclaration) -> dict:
        return {
            "declaration_type": declaration.declaration_type,
            "period_id": declaration.period_id,
            "status": declaration.status,
            "reference": declaration.reference,
            "amount": float(declaration.amount or 0),
            "filed_at": (
                declaration.filed_at.isoformat() if declaration.filed_at else None
            ),
            "paid_at": (
                declaration.paid_at.isoformat() if declaration.paid_at else None
            ),
            "notes": declaration.notes,
        }
