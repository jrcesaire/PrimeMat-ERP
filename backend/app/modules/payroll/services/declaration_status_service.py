"""Suivi des statuts de déclaration (brouillon → déposé → payé)."""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.payroll.models.declaration import (
    PayrollDeclaration,
    PayrollDeclarationLine,
)
from app.modules.payroll.services.declaration_snapshot_service import (
    DeclarationSnapshotService,
)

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
                "employee_count": 0,
                "generated_at": None,
                "filed_at": None,
                "paid_at": None,
                "notes": None,
                "line_count": 0,
            }
        return self._dict(declaration, await self._line_count(declaration.id))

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
        previous_status = declaration.status if declaration else "draft"
        if declaration is None:
            declaration = PayrollDeclaration(
                company_id=company_id,
                declaration_type=declaration_type,
                period_id=period_id,
                status="draft",
            )
            self.session.add(declaration)
            await self.session.flush()

        if status != previous_status and status not in _TRANSITIONS.get(
            previous_status, set()
        ):
            raise ValueError(
                f"Transition {previous_status} → {status} non autorisée."
            )

        # Figer le contenu lors de la première génération (ou pour une
        # déclaration historique générée avant l'ajout du snapshot).
        if declaration.generated_at is None and status in {"generated", "filed", "paid"}:
            await DeclarationSnapshotService(self.session).capture(
                company_id,
                declaration_type,
                period_id,
                declaration=declaration,
            )

        declaration.status = status
        if reference is not None:
            declaration.reference = reference
        if amount is not None:
            declaration.amount = amount
        if notes is not None:
            declaration.notes = notes
        now = datetime.now(UTC).replace(tzinfo=None)
        if status == "generated" and declaration.generated_at is None:
            declaration.generated_at = now
        if status == "filed" and declaration.filed_at is None:
            declaration.filed_at = now
        if status == "paid" and declaration.paid_at is None:
            declaration.paid_at = now
        await self.session.flush()
        await self.session.commit()
        return self._dict(declaration, await self._line_count(declaration.id))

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

    async def _line_count(self, declaration_id: int) -> int:
        result = await self.session.execute(
            select(func.count(PayrollDeclarationLine.id)).where(
                PayrollDeclarationLine.declaration_id == declaration_id
            )
        )
        return int(result.scalar_one() or 0)

    @staticmethod
    def _dict(declaration: PayrollDeclaration, line_count: int = 0) -> dict:
        return {
            "declaration_type": declaration.declaration_type,
            "period_id": declaration.period_id,
            "status": declaration.status,
            "reference": declaration.reference,
            "amount": float(declaration.amount or 0),
            "employee_count": int(declaration.employee_count or 0),
            "generated_at": (
                declaration.generated_at.isoformat()
                if declaration.generated_at
                else None
            ),
            "filed_at": (
                declaration.filed_at.isoformat() if declaration.filed_at else None
            ),
            "paid_at": (
                declaration.paid_at.isoformat() if declaration.paid_at else None
            ),
            "notes": declaration.notes,
            "line_count": line_count,
        }
