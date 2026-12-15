"""Déclarations annuelles de paie — DISA, DASC, État 301, régularisation ITS.

Les montants sont reconstruits à partir des bulletins de l'année. Les taux et
plafonds sont lus dans le jeu de paramètres actif à la date de clôture ; ils ne
sont pas codés dans ce service.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.payroll.models.payslip import Payslip
from app.modules.payroll.services.rule_engine import _compute_scale
from app.modules.payroll.services.settings_service import PayrollSettingsService


class AnnualPayrollDeclarationService:
    """DISA, DASC, État 301 et régularisation annuelle ITS."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _settings(self, company_id: int, year: int) -> dict:
        return await PayrollSettingsService(self.session).get(
            company_id, date(year, 12, 31)
        )

    async def _payslips(self, company_id: int, year: int) -> list[Payslip]:
        result = await self.session.execute(
            select(Payslip)
            .options(
                selectinload(Payslip.lines),
                selectinload(Payslip.employee),
                selectinload(Payslip.contract),
                selectinload(Payslip.worked_days),
            )
            .where(
                Payslip.company_id == company_id,
                Payslip.date_from >= date(year, 1, 1),
                Payslip.date_to <= date(year, 12, 31),
            )
            .order_by(Payslip.employee_id, Payslip.date_from)
        )
        return list(result.scalars().all())

    @staticmethod
    def _line_total(payslip: Payslip, code: str) -> float:
        return sum(
            float(line.total or 0)
            for line in payslip.lines
            if (line.code or "").upper() == code
        )

    @staticmethod
    def _category_total(payslip: Payslip, category: str) -> float:
        return sum(
            float(line.total or 0)
            for line in payslip.lines
            if (line.category_code or "").upper() == category
        )

    @staticmethod
    def _employee_name(payslip: Payslip) -> str:
        employee = payslip.employee
        return employee.full_name if employee else payslip.number

    @staticmethod
    def _months(payslips: list[Payslip]) -> int:
        return len({(p.date_from.year, p.date_from.month) for p in payslips})

    @staticmethod
    def _days(payslips: list[Payslip]) -> float:
        total = 0.0
        for payslip in payslips:
            worked = sum(float(w.number_of_days or 0) for w in payslip.worked_days)
            total += worked or 30.0
        return total

    def _group(self, payslips: list[Payslip]) -> dict[int, list[Payslip]]:
        grouped: dict[int, list[Payslip]] = {}
        for payslip in payslips:
            grouped.setdefault(payslip.employee_id, []).append(payslip)
        return grouped

    async def disa(self, company_id: int, year: int) -> dict:
        """DISA : salaires annuels par salarié et bases plafonnées par branche."""
        settings = await self._settings(company_id, year)
        params = PayrollSettingsService.context_params(settings)
        retirement_ceiling = params["CNPS_RET_CEILING"]
        other_ceiling = params["CNPS_OTHER_CEILING"]
        payslips = await self._payslips(company_id, year)

        lines: list[dict] = []
        for employee_id, group in self._group(payslips).items():
            employee = group[0].employee
            gross_annual = sum(float(p.gross or 0) for p in group)
            retirement_base = sum(
                min(float(p.gross or 0), retirement_ceiling) for p in group
            )
            other_base = sum(
                min(float(p.gross or 0), other_ceiling) for p in group
            )
            contract = group[0].contract
            wage_type = (getattr(contract, "wage_type", None) or "monthly").lower()
            salary_type = {"hourly": "H", "daily": "J", "monthly": "M"}.get(
                wage_type, "M"
            )
            lines.append(
                {
                    "employee_id": employee_id,
                    "employee": employee.full_name if employee else str(employee_id),
                    "cnps_number": getattr(employee, "cnps_number", None),
                    "birth_year": (
                        employee.birth_date.year
                        if employee and employee.birth_date
                        else None
                    ),
                    "hire_date": (
                        str(employee.hire_date)
                        if employee and employee.hire_date
                        else None
                    ),
                    "departure_date": (
                        str(employee.end_date)
                        if employee and employee.end_date
                        else None
                    ),
                    "salary_type": salary_type,
                    "months_worked": self._months(group),
                    "days_worked": round(self._days(group), 2),
                    "gross_annual": round(gross_annual, 2),
                    "retirement_base": round(retirement_base, 2),
                    "other_branches_base": round(other_base, 2),
                    "branches": "PF,AT,AV,AM",
                }
            )

        return {
            "year": year,
            "employee_count": len(lines),
            "lines": sorted(lines, key=lambda item: item["employee"]),
            "totals": {
                "gross_annual": round(sum(item["gross_annual"] for item in lines), 2),
                "retirement_base": round(
                    sum(item["retirement_base"] for item in lines), 2
                ),
                "other_branches_base": round(
                    sum(item["other_branches_base"] for item in lines), 2
                ),
            },
        }

    async def dasc(self, company_id: int, year: int) -> dict:
        """DASC : régularisation annuelle des cotisations CNPS."""
        disa = await self.disa(company_id, year)
        settings = await self._settings(company_id, year)
        params = PayrollSettingsService.context_params(settings)
        payslips = await self._payslips(company_id, year)

        declared_employee = 0.0
        declared_employer = 0.0
        for payslip in payslips:
            declared_employee += sum(
                self._line_total(payslip, code)
                for code in ("CNPS_SAL",)
            )
            declared_employer += sum(
                self._line_total(payslip, code)
                for code in (
                    "CNPS_PAT",
                    "CNPS_PF_PAT",
                    "CNPS_MAT_PAT",
                    "CNPS_AT_PAT",
                )
            )

        retirement_base = float(disa["totals"]["retirement_base"])
        other_base = float(disa["totals"]["other_branches_base"])
        annual_retirement = retirement_base * (
            params["CNPS_RET_SAL_RATE"] + params["CNPS_RET_PAT_RATE"]
        ) / 100
        annual_other = other_base * (
            params["CNPS_PF_RATE"]
            + params["CNPS_MATERNITY_RATE"]
            + params["CNPS_AT_RATE"]
        ) / 100
        total_i = declared_employee + declared_employer
        total_ii = 0.0  # les paiements CNPS ne sont pas suivis dans la paie
        total_iii = annual_retirement + annual_other
        total_iv = total_iii - total_i
        total_v = total_i - total_ii

        return {
            "year": year,
            "employee_count": disa["employee_count"],
            "total_i_declared": round(total_i, 2),
            "total_ii_paid": round(total_ii, 2),
            "total_iii_due": round(total_iii, 2),
            "total_iv_regularization": round(total_iv, 2),
            "total_v_balance": round(total_v, 2),
            "amount_due": round(total_iv + total_v, 2),
            "detail": {
                "employee_declared": round(declared_employee, 2),
                "employer_declared": round(declared_employer, 2),
                "retirement_base": round(retirement_base, 2),
                "other_branches_base": round(other_base, 2),
                "annual_retirement": round(annual_retirement, 2),
                "annual_other": round(annual_other, 2),
            },
            "note": (
                "Total II = 0 : les paiements CNPS ne sont pas saisis dans la paie. "
                "Complétez-le avec les règlements réellement effectués."
            ),
        }


    async def state_301(self, company_id: int, year: int) -> dict:
        """État 301 : rémunérations et ITS par salarié, + liste des sortants."""
        settings = await self._settings(company_id, year)
        threshold = float(settings.get("state_301_threshold") or 235_000)
        payslips = await self._payslips(company_id, year)

        lines: list[dict] = []
        departed: list[dict] = []
        for employee_id, group in self._group(payslips).items():
            employee = group[0].employee
            gross = sum(float(p.gross or 0) for p in group)
            retirement = sum(self._line_total(p, "CNPS_SAL") for p in group)
            its = sum(self._category_total(p, "IMPOT") for p in group)
            if gross > threshold:
                lines.append(
                    {
                        "employee_id": employee_id,
                        "last_name": getattr(employee, "last_name", ""),
                        "first_name": getattr(employee, "first_name", ""),
                        "job_title": getattr(employee, "job_title", None),
                        "address": getattr(employee, "address", None),
                        "cnps_number": getattr(employee, "cnps_number", None),
                        "period": f"01/01/{year} - 31/12/{year}",
                        "children": int(getattr(employee, "dependents", 0) or 0),
                        "gross_before_retirement": round(gross, 2),
                        "gross_after_retirement": round(gross - retirement, 2),
                        "its_withheld": round(its, 2),
                    }
                )
            if employee and employee.end_date and employee.end_date.year == year:
                departed.append(
                    {
                        "employee_id": employee_id,
                        "employee": employee.full_name,
                        "departure_date": str(employee.end_date),
                        "salary": round(gross, 2),
                        "notice_days": None,
                        "leave_days": None,
                        "termination_nature": "non renseigné",
                        "termination_amount": 0.0,
                    }
                )

        return {
            "year": year,
            "threshold": threshold,
            "employee_count": len(lines),
            "lines": sorted(lines, key=lambda item: (item["last_name"], item["first_name"])),
            "departed": departed,
        }

    async def its_regularization(self, company_id: int, year: int) -> dict:
        """Régularisation annuelle de l'ITS (méthode par annualisation)."""
        settings = await self._settings(company_id, year)
        params = PayrollSettingsService.context_params(settings)
        brackets = settings.get("its_brackets") or []
        ricf_half = params["RICF_HALF"]
        payslips = await self._payslips(company_id, year)

        lines: list[dict] = []
        total_withheld = 0.0
        total_due = 0.0
        for employee_id, group in self._group(payslips).items():
            employee = group[0].employee
            gross = sum(float(p.gross or 0) for p in group)
            withheld = sum(self._category_total(p, "IMPOT") for p in group)
            months = max(1, self._months(group))
            monthly_base = gross / months
            tax_annual = _compute_scale(brackets, monthly_base) * months
            parts = float(getattr(employee, "tax_parts", 1) or 1)
            ricf = max(0.0, parts - 1) * 2 * ricf_half * months
            due = max(0.0, tax_annual - ricf)
            total_withheld += withheld
            total_due += due
            lines.append(
                {
                    "employee_id": employee_id,
                    "employee": employee.full_name if employee else str(employee_id),
                    "parts": parts,
                    "months": months,
                    "gross_annual": round(gross, 2),
                    "its_withheld": round(withheld, 2),
                    "its_due": round(due, 2),
                    "adjustment": round(due - withheld, 2),
                }
            )

        return {
            "year": year,
            "method": "annualisation",
            "employee_count": len(lines),
            "total_withheld": round(total_withheld, 2),
            "total_due": round(total_due, 2),
            "total_adjustment": round(total_due - total_withheld, 2),
            "lines": sorted(lines, key=lambda item: item["employee"]),
        }

