"""Snapshot immuable des déclarations de paie mensuelles."""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.payroll.models.declaration import (
    PayrollDeclaration,
    PayrollDeclarationLine,
)
from app.modules.payroll.services.declaration_service import (
    PayrollDeclarationService,
)

_TYPES = {"cnps", "its", "cmu", "fdfp", "dgi"}


class DeclarationSnapshotService:
    """Calcule puis fige les lignes d'une déclaration au moment de sa génération."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def capture(
        self,
        company_id: int,
        declaration_type: str,
        period_id: int,
        declaration: PayrollDeclaration | None = None,
    ) -> dict:
        if declaration_type not in _TYPES:
            raise ValueError(f"Type de déclaration inconnu : {declaration_type}")
        if declaration is None:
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

        data = await self._compute(company_id, declaration_type, period_id)
        specs = self._build_lines(declaration_type, data)

        declaration.snapshot = data
        declaration.amount = self._amount(declaration_type, data)
        declaration.employee_count = int(data.get("employee_count") or 0)
        declaration.generated_at = datetime.now(UTC).replace(tzinfo=None)

        await self.session.execute(
            delete(PayrollDeclarationLine).where(
                PayrollDeclarationLine.declaration_id == declaration.id
            )
        )
        for spec in specs:
            self.session.add(
                PayrollDeclarationLine(
                    company_id=company_id,
                    declaration_id=declaration.id,
                    **spec,
                )
            )
        await self.session.flush()
        return {"declaration": declaration, "line_count": len(specs)}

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
                "lines": [],
            }

        result = await self.session.execute(
            select(PayrollDeclarationLine)
            .where(PayrollDeclarationLine.declaration_id == declaration.id)
            .order_by(PayrollDeclarationLine.sort_order)
        )
        lines = list(result.scalars().all())
        return {
            **self._declaration_dict(declaration),
            "line_count": len(lines),
            "lines": [self._line_dict(line) for line in lines],
        }

    async def _compute(
        self, company_id: int, declaration_type: str, period_id: int
    ) -> dict:
        service = PayrollDeclarationService(self.session)
        if declaration_type == "cnps":
            return await service.cnps_bordereau(company_id, period_id)
        if declaration_type == "its":
            return await service.its_declaration(company_id, period_id)
        if declaration_type == "cmu":
            return await service.cmu_declaration(company_id, period_id)
        if declaration_type == "fdfp":
            return await service.fdfp_declaration(company_id, period_id)
        return await service.dgi_declaration(company_id, period_id)

    @staticmethod
    def _amount(declaration_type: str, data: dict) -> float:
        if declaration_type == "its":
            return float(data.get("total_its") or 0)
        return float(data.get("grand_total") or 0)

    @staticmethod
    def _build_lines(declaration_type: str, data: dict) -> list[dict]:
        specs: list[dict] = []
        order = 0

        def add(**spec) -> None:
            nonlocal order
            spec.setdefault("line_type", "employee")
            spec.setdefault("base", 0)
            spec.setdefault("employee_amount", 0)
            spec.setdefault("employer_amount", 0)
            spec.setdefault("amount", 0)
            spec.setdefault("quantity", 0)
            spec["sort_order"] = order
            specs.append(spec)
            order += 1

        if declaration_type == "cnps":
            for register in data.get("registers") or []:
                branches = register.get("branches") or []
                if not branches:
                    add(
                        line_type="register",
                        code=register.get("code"),
                        label=register.get("name"),
                        category="cnps",
                        employee_amount=register.get("employee", 0),
                        employer_amount=register.get("employer", 0),
                        amount=register.get("total", 0),
                        payload=register,
                    )
                    continue
                for branch in branches:
                    add(
                        line_type="register",
                        code=f"CNPS_{branch.get('code')}",
                        label=f"{register.get('name')} — {branch.get('code')}",
                        category="cnps",
                        employee_amount=branch.get("employee", 0),
                        employer_amount=branch.get("employer", 0),
                        amount=branch.get("total", 0),
                        payload={"register": register, "branch": branch},
                    )
        elif declaration_type == "its":
            for row in data.get("lines") or []:
                add(
                    employee_id=row.get("employee_id"),
                    code="ITS",
                    label=f"ITS — {row.get('employee')}",
                    category="its",
                    base=row.get("gross", 0),
                    employee_amount=row.get("its", 0),
                    amount=row.get("its", 0),
                    payload=row,
                )
        elif declaration_type == "cmu":
            for row in data.get("lines") or []:
                add(
                    employee_id=row.get("employee_id"),
                    code="CMU",
                    label=f"CMU — {row.get('employee')}",
                    category="cmu",
                    employee_amount=row.get("employee_share", 0),
                    employer_amount=row.get("employer_share", 0),
                    amount=row.get("total", 0),
                    quantity=row.get("covered_persons", 0),
                    payload=row,
                )
        elif declaration_type == "fdfp":
            for row in data.get("lines") or []:
                add(
                    employee_id=row.get("employee_id"),
                    code="TAP",
                    label=f"Taxe d'apprentissage — {row.get('employee')}",
                    category="fdfp",
                    base=row.get("base", 0),
                    employer_amount=row.get("apprenticeship", 0),
                    amount=row.get("apprenticeship", 0),
                    payload=row,
                )
                add(
                    employee_id=row.get("employee_id"),
                    code="TFP",
                    label=f"Formation professionnelle — {row.get('employee')}",
                    category="fdfp",
                    base=row.get("base", 0),
                    employer_amount=row.get("training", 0),
                    amount=row.get("training", 0),
                    payload=row,
                )
        else:
            components = (
                ("ITS", "its", "employee"),
                ("CN", "contribution_nationale", "employer"),
                ("TAP", "apprenticeship", "employer"),
                ("TFP", "training", "employer"),
                ("CE_EXPAT", "ce_expatriate", "employer"),
            )
            for row in data.get("lines") or []:
                for code, key, side in components:
                    value = float(row.get(key) or 0)
                    if value == 0:
                        continue
                    add(
                        employee_id=row.get("employee_id"),
                        code=code,
                        label=f"{code} — {row.get('employee')}",
                        category="dgi",
                        base=row.get("base", 0),
                        employee_amount=value if side == "employee" else 0,
                        employer_amount=value if side == "employer" else 0,
                        amount=value,
                        payload={"line": row, "component": key},
                    )
        return specs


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
    def _declaration_dict(declaration: PayrollDeclaration) -> dict:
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
        }

    @staticmethod
    def _line_dict(line: PayrollDeclarationLine) -> dict:
        return {
            "id": line.id,
            "employee_id": line.employee_id,
            "line_type": line.line_type,
            "code": line.code,
            "label": line.label,
            "category": line.category,
            "base": float(line.base or 0),
            "employee_amount": float(line.employee_amount or 0),
            "employer_amount": float(line.employer_amount or 0),
            "amount": float(line.amount or 0),
            "quantity": float(line.quantity or 0),
            "sort_order": line.sort_order,
            "payload": line.payload,
        }

