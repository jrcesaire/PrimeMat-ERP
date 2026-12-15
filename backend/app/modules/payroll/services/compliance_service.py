"""Tableau de bord de conformité paie — alertes et échéances."""
from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.payroll.models.employee import Employee
from app.modules.payroll.models.payslip import Payslip
from app.modules.payroll.services.settings_service import PayrollSettingsService
from app.shared.enums import EmployeeStatus


class PayrollComplianceService:
    """Contrôles de conformité et prochaines échéances déclaratives."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def dashboard(self, company_id: int) -> dict:
        settings = await PayrollSettingsService(self.session).get(company_id)
        params = PayrollSettingsService.context_params(settings)

        employees = list(
            (
                await self.session.execute(
                    select(Employee).where(
                        Employee.company_id == company_id,
                        Employee.status == EmployeeStatus.ACTIVE.value,
                    )
                )
            )
            .scalars()
            .all()
        )
        missing_cnps = [e.full_name for e in employees if not e.cnps_number]
        missing_cmu = [e.full_name for e in employees if not e.cmu_number]
        expatriates = [e.full_name for e in employees if e.is_expatriate]

        alerts: list[dict] = []
        if missing_cnps:
            alerts.append(
                {
                    "code": "missing_cnps",
                    "level": "warning",
                    "message": f"{len(missing_cnps)} salarié(s) sans numéro CNPS.",
                    "employees": missing_cnps,
                }
            )
        if missing_cmu:
            alerts.append(
                {
                    "code": "missing_cmu",
                    "level": "warning",
                    "message": f"{len(missing_cmu)} salarié(s) sans numéro CMU.",
                    "employees": missing_cmu,
                }
            )
        if not params.get("CNPS_AT_RATE"):
            alerts.append(
                {
                    "code": "missing_at_rate",
                    "level": "error",
                    "message": "Taux AT/MP non renseigné dans les paramètres.",
                }
            )

        today = date.today()
        cnps_day = int(settings.get("cnps_monthly") or 15)
        dgi_day = int(settings.get("dgi_monthly_center") or 15)
        next_cnps = self._next_month_day(today, cnps_day)
        next_dgi = self._next_month_day(today, dgi_day)

        open_payslips = 0
        result = await self.session.execute(
            select(func.count(Payslip.id)).where(
                Payslip.company_id == company_id,
                Payslip.state.in_(("draft", "verify")),
            )
        )
        open_payslips = int(result.scalar_one() or 0)

        return {
            "as_of": today.isoformat(),
            "employee_count": len(employees),
            "expatriate_count": len(expatriates),
            "open_payslips": open_payslips,
            "alerts": alerts,
            "deadlines": [
                {
                    "code": "cnps_monthly",
                    "label": "Déclaration CNPS mensuelle",
                    "due_date": next_cnps.isoformat(),
                },
                {
                    "code": "dgi_monthly",
                    "label": "Déclaration DGI mensuelle (ITS)",
                    "due_date": next_dgi.isoformat(),
                },
            ],
            "settings_version": settings.get("version"),
        }

    @staticmethod
    def _next_month_day(today: date, day: int) -> date:
        """Prochaine occurrence du jour ``day`` (mois courant ou suivant)."""
        candidate = today.replace(day=min(day, 28))
        if candidate >= today:
            return candidate
        year = today.year + (1 if today.month == 12 else 0)
        month = 1 if today.month == 12 else today.month + 1
        return date(year, month, min(day, 28))
