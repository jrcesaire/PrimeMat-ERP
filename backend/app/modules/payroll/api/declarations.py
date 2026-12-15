"""API Déclarations de paie — bordereau CNPS et état ITS."""
from __future__ import annotations

import asyncio
import io

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import SessionDep
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.modules.payroll.services.annual_declaration_service import (
    AnnualPayrollDeclarationService,
)
from app.modules.payroll.services.compliance_service import PayrollComplianceService
from app.modules.payroll.services.declaration_service import (
    PayrollDeclarationService,
)
from app.modules.payroll.services.declaration_status_service import (
    DeclarationStatusService,
)

router = APIRouter()


class DeclarationStatusIn(BaseModel):
    """Mise à jour du statut d'une déclaration mensuelle."""

    status: str
    reference: str | None = None
    amount: float | None = None
    notes: str | None = None


async def _load_cnps(company_id: int, period_id: int) -> dict:
    from app.core.documents.context import ContextBuilder

    return await ContextBuilder().load_cnps(company_id, period_id)


async def _load_its(company_id: int, period_id: int) -> dict:
    from app.core.documents.context import ContextBuilder

    return await ContextBuilder().load_its(company_id, period_id)


async def _load_cmu(company_id: int, period_id: int) -> dict:
    from app.core.documents.context import ContextBuilder

    return await ContextBuilder().load_cmu(company_id, period_id)


async def _load_fdfp(company_id: int, period_id: int) -> dict:
    from app.core.documents.context import ContextBuilder

    return await ContextBuilder().load_fdfp(company_id, period_id)


async def _load_dgi(company_id: int, period_id: int) -> dict:
    from app.core.documents.context import ContextBuilder

    return await ContextBuilder().load_dgi(company_id, period_id)


async def _load_disa(company_id: int, year: int) -> dict:
    from app.core.documents.context import ContextBuilder

    return await ContextBuilder().load_disa(company_id, year)


async def _load_dasc(company_id: int, year: int) -> dict:
    from app.core.documents.context import ContextBuilder

    return await ContextBuilder().load_dasc(company_id, year)


async def _load_state301(company_id: int, year: int) -> dict:
    from app.core.documents.context import ContextBuilder

    return await ContextBuilder().load_state301(company_id, year)


async def _load_its_regularization(company_id: int, year: int) -> dict:
    from app.core.documents.context import ContextBuilder

    return await ContextBuilder().load_its_regularization(company_id, year)


async def _excel(
    kind: str, loader, company_id: int, period_id: int
) -> StreamingResponse:
    """Génère un classeur Excel de déclaration et le renvoie en flux."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    from app.core.documents.naming import content_disposition, document_filename

    try:
        context = await loader(company_id, period_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    data = context["declaration"]
    period = data["period"]

    wb = Workbook()
    ws = wb.active
    ws.title = kind.upper()[:31]
    ws["A1"] = f"Déclaration {kind.upper()} — {period['name']}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"Du {period['date_start']} au {period['date_end']}"

    if kind == "cnps":
        headers = ["Code", "Organisme", "Part salariale", "Part patronale", "Total"]
        rows = [
            [r["code"], r["name"], r["employee"], r["employer"], r["total"]]
            for r in data["registers"]
        ]
    elif kind == "its":
        headers = ["Salarié", "CNPS", "Parts", "Brut imposable", "ITS net"]
        rows = [
            [r["employee"], r.get("cnps_number"), r["parts"], r["gross"], r["its"]]
            for r in data["lines"]
        ]
    elif kind == "cmu":
        headers = [
            "Salarié",
            "N° CMU",
            "Personnes couvertes",
            "Part salariale",
            "Part employeur",
            "Total",
        ]
        rows = [
            [
                r["employee"],
                r.get("cmu_number"),
                r["covered_persons"],
                r["employee_share"],
                r["employer_share"],
                r["total"],
            ]
            for r in data["lines"]
        ]
    elif kind == "fdfp":
        headers = ["Salarié", "Base", "Apprentissage", "Formation", "Total"]
        rows = [
            [r["employee"], r["base"], r["apprenticeship"], r["training"], r["total"]]
            for r in data["lines"]
        ]
    else:
        headers = [
            "Salarié",
            "Base",
            "ITS",
            "Contribution nationale",
            "TAP",
            "TFP",
            "CE expatriés",
            "Total",
        ]
        rows = [
            [
                r["employee"],
                r["base"],
                r["its"],
                r["contribution_nationale"],
                r["apprenticeship"],
                r["training"],
                r["ce_expatriate"],
                r["total"],
            ]
            for r in data["lines"]
        ]

    ws.append([])
    ws.append(headers)
    for cell in ws[4]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append(row)
    for column in ws.columns:
        width = max(len(str(cell.value or "")) for cell in column) + 2
        ws.column_dimensions[column[0].column_letter].width = min(width, 42)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    filename = document_filename(f"{kind}_return", period["name"], "xlsx")
    return StreamingResponse(
        buffer,
        media_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition": content_disposition(filename, inline=False)
        },
    )


async def _excel_annual(
    kind: str, loader, company_id: int, year: int
) -> StreamingResponse:
    """Génère un classeur Excel de déclaration annuelle."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    from app.core.documents.naming import content_disposition, document_filename

    try:
        context = await loader(company_id, year)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    data = context["declaration"]
    label = str(data.get("year") or year)

    wb = Workbook()
    ws = wb.active
    ws.title = kind.upper()[:31]
    ws["A1"] = f"Déclaration {kind.upper()} — {label}"
    ws["A1"].font = Font(bold=True, size=14)

    if kind == "disa":
        headers = [
            "Salarié",
            "CNPS",
            "Type",
            "Mois",
            "Brut annuel",
            "Base retraite",
            "Base PF/AT/AM",
        ]
        rows = [
            [
                r["employee"],
                r.get("cnps_number"),
                r["salary_type"],
                r["months_worked"],
                r["gross_annual"],
                r["retirement_base"],
                r["other_branches_base"],
            ]
            for r in data["lines"]
        ]
    elif kind == "dasc":
        headers = ["Indicateur", "Montant"]
        rows = [
            ["Total I — déclaré", data["total_i_declared"]],
            ["Total II — payé", data["total_ii_paid"]],
            ["Total III — dû", data["total_iii_due"]],
            ["Total IV — régularisation", data["total_iv_regularization"]],
            ["Total V — solde", data["total_v_balance"]],
            ["À payer", data["amount_due"]],
        ]
    elif kind == "state301":
        headers = [
            "Nom",
            "Prénom",
            "Emploi",
            "CNPS",
            "Enfants",
            "Brut avant retraite",
            "Brut après retraite",
            "ITS retenu",
        ]
        rows = [
            [
                r["last_name"],
                r["first_name"],
                r.get("job_title"),
                r.get("cnps_number"),
                r["children"],
                r["gross_before_retirement"],
                r["gross_after_retirement"],
                r["its_withheld"],
            ]
            for r in data["lines"]
        ]
    else:
        headers = [
            "Salarié",
            "Parts",
            "Mois",
            "Brut annuel",
            "ITS retenu",
            "ITS dû",
            "Ajustement",
        ]
        rows = [
            [
                r["employee"],
                r["parts"],
                r["months"],
                r["gross_annual"],
                r["its_withheld"],
                r["its_due"],
                r["adjustment"],
            ]
            for r in data["lines"]
        ]

    ws.append([])
    ws.append(headers)
    for cell in ws[3]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append(row)
    for column in ws.columns:
        width = max(len(str(cell.value or "")) for cell in column) + 2
        ws.column_dimensions[column[0].column_letter].width = min(width, 42)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    filename = document_filename(f"{kind}_return", label, "xlsx")
    return StreamingResponse(
        buffer,
        media_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition": content_disposition(filename, inline=False)
        },
    )


async def _pdf(
    template: str, loader, company_id: int, reference_id: int
) -> StreamingResponse:
    """Rend un document de déclaration et le renvoie en flux."""
    from app.core.documents.engine import DocumentEngine
    from app.core.documents.naming import content_disposition

    try:
        context = await loader(company_id, reference_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    path = await asyncio.to_thread(
        DocumentEngine().render_to_pdf, template, context
    )
    with open(path, "rb") as handle:
        data = handle.read()
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/pdf",
        headers={
            "Content-Disposition": content_disposition(
                context.get("doc_filename") or "declaration.pdf"
            )
        },
    )


@router.get("/declarations/cnps")
async def cnps_declaration(
    period_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("report", "view")),
):
    """Bordereau CNPS d'une période (base, part salariale, part patronale)."""
    try:
        return await PayrollDeclarationService(session).cnps_bordereau(
            user.company_id, period_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/declarations/its")
async def its_declaration(
    period_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("report", "view")),
):
    """État ITS d'une période (impôt retenu par salarié)."""
    try:
        return await PayrollDeclarationService(session).its_declaration(
            user.company_id, period_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/declarations/cmu")
async def cmu_declaration(
    period_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("report", "view")),
):
    """Déclaration CMU d'une période (personnes couvertes, parts)."""
    try:
        return await PayrollDeclarationService(session).cmu_declaration(
            user.company_id, period_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/declarations/fdfp")
async def fdfp_declaration(
    period_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("report", "view")),
):
    """Déclaration FDFP d'une période (apprentissage + formation)."""
    try:
        return await PayrollDeclarationService(session).fdfp_declaration(
            user.company_id, period_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/declarations/dgi")
async def dgi_declaration(
    period_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("report", "view")),
):
    """Déclaration DGI mensuelle (ITS + CN + FDFP + CE)."""
    try:
        return await PayrollDeclarationService(session).dgi_declaration(
            user.company_id, period_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/declarations/compliance")
async def payroll_compliance(
    session: SessionDep,
    user: User = Depends(require_permission("report", "view")),
):
    """Tableau de bord conformité paie : alertes et échéances."""
    return await PayrollComplianceService(session).dashboard(user.company_id)


@router.get("/declarations/annual/disa")
async def annual_disa(
    year: int,
    session: SessionDep,
    user: User = Depends(require_permission("report", "view")),
):
    """DISA — déclaration individuelle des salaires annuels."""
    try:
        return await AnnualPayrollDeclarationService(session).disa(
            user.company_id, year
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/declarations/annual/dasc")
async def annual_dasc(
    year: int,
    session: SessionDep,
    user: User = Depends(require_permission("report", "view")),
):
    """DASC — régularisation annuelle des cotisations CNPS."""
    try:
        return await AnnualPayrollDeclarationService(session).dasc(
            user.company_id, year
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/declarations/annual/state-301")
async def annual_state_301(
    year: int,
    session: SessionDep,
    user: User = Depends(require_permission("report", "view")),
):
    """État 301 — rémunérations et ITS annuels par salarié."""
    try:
        return await AnnualPayrollDeclarationService(session).state_301(
            user.company_id, year
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/declarations/annual/its-regularization")
async def annual_its_regularization(
    year: int,
    session: SessionDep,
    user: User = Depends(require_permission("report", "view")),
):
    """Régularisation annuelle de l'ITS."""
    try:
        return await AnnualPayrollDeclarationService(session).its_regularization(
            user.company_id, year
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/declarations/annual/disa/pdf")
async def annual_disa_pdf(
    year: int,
    user: User = Depends(require_permission("report", "view")),
):
    """DISA au format PDF."""
    return await _pdf("disa_return.html", _load_disa, user.company_id, year)


@router.get("/declarations/annual/dasc/pdf")
async def annual_dasc_pdf(
    year: int,
    user: User = Depends(require_permission("report", "view")),
):
    """DASC au format PDF."""
    return await _pdf("dasc_return.html", _load_dasc, user.company_id, year)


@router.get("/declarations/annual/state-301/pdf")
async def annual_state_301_pdf(
    year: int,
    user: User = Depends(require_permission("report", "view")),
):
    """État 301 au format PDF."""
    return await _pdf("state301_return.html", _load_state301, user.company_id, year)


@router.get("/declarations/annual/its-regularization/pdf")
async def annual_its_regularization_pdf(
    year: int,
    user: User = Depends(require_permission("report", "view")),
):
    """Régularisation annuelle ITS au format PDF."""
    return await _pdf(
        "its_regularization_return.html",
        _load_its_regularization,
        user.company_id,
        year,
    )


@router.get("/declarations/annual/disa/excel")
async def annual_disa_excel(
    year: int,
    user: User = Depends(require_permission("report", "view")),
):
    """DISA au format Excel."""
    return await _excel_annual("disa", _load_disa, user.company_id, year)


@router.get("/declarations/annual/dasc/excel")
async def annual_dasc_excel(
    year: int,
    user: User = Depends(require_permission("report", "view")),
):
    """DASC au format Excel."""
    return await _excel_annual("dasc", _load_dasc, user.company_id, year)


@router.get("/declarations/annual/state-301/excel")
async def annual_state_301_excel(
    year: int,
    user: User = Depends(require_permission("report", "view")),
):
    """État 301 au format Excel."""
    return await _excel_annual("state301", _load_state301, user.company_id, year)


@router.get("/declarations/annual/its-regularization/excel")
async def annual_its_regularization_excel(
    year: int,
    user: User = Depends(require_permission("report", "view")),
):
    """Régularisation annuelle ITS au format Excel."""
    return await _excel_annual(
        "its", _load_its_regularization, user.company_id, year
    )


@router.get("/declarations/cnps/pdf")
async def cnps_declaration_pdf(
    period_id: int,
    user: User = Depends(require_permission("report", "view")),
):
    """Bordereau CNPS au format PDF."""
    return await _pdf("cnps_return.html", _load_cnps, user.company_id, period_id)


@router.get("/declarations/its/pdf")
async def its_declaration_pdf(
    period_id: int,
    user: User = Depends(require_permission("report", "view")),
):
    """État ITS au format PDF."""
    return await _pdf("its_return.html", _load_its, user.company_id, period_id)


@router.get("/declarations/cmu/pdf")
async def cmu_declaration_pdf(
    period_id: int,
    user: User = Depends(require_permission("report", "view")),
):
    """Déclaration CMU au format PDF."""
    return await _pdf("cmu_return.html", _load_cmu, user.company_id, period_id)


@router.get("/declarations/fdfp/pdf")
async def fdfp_declaration_pdf(
    period_id: int,
    user: User = Depends(require_permission("report", "view")),
):
    """Déclaration FDFP au format PDF."""
    return await _pdf("fdfp_return.html", _load_fdfp, user.company_id, period_id)


@router.get("/declarations/dgi/pdf")
async def dgi_declaration_pdf(
    period_id: int,
    user: User = Depends(require_permission("report", "view")),
):
    """Déclaration DGI au format PDF."""
    return await _pdf("dgi_return.html", _load_dgi, user.company_id, period_id)


@router.get("/declarations/cnps/excel")
async def cnps_declaration_excel(
    period_id: int,
    user: User = Depends(require_permission("report", "view")),
):
    """Bordereau CNPS au format Excel."""
    return await _excel("cnps", _load_cnps, user.company_id, period_id)


@router.get("/declarations/its/excel")
async def its_declaration_excel(
    period_id: int,
    user: User = Depends(require_permission("report", "view")),
):
    """État ITS au format Excel."""
    return await _excel("its", _load_its, user.company_id, period_id)


@router.get("/declarations/cmu/excel")
async def cmu_declaration_excel(
    period_id: int,
    user: User = Depends(require_permission("report", "view")),
):
    """Déclaration CMU au format Excel."""
    return await _excel("cmu", _load_cmu, user.company_id, period_id)


@router.get("/declarations/fdfp/excel")
async def fdfp_declaration_excel(
    period_id: int,
    user: User = Depends(require_permission("report", "view")),
):
    """Déclaration FDFP au format Excel."""
    return await _excel("fdfp", _load_fdfp, user.company_id, period_id)


@router.get("/declarations/dgi/excel")
async def dgi_declaration_excel(
    period_id: int,
    user: User = Depends(require_permission("report", "view")),
):
    """Déclaration DGI au format Excel."""
    return await _excel("dgi", _load_dgi, user.company_id, period_id)


async def _monthly_amount(
    session: SessionDep, company_id: int, period_id: int, declaration_type: str
) -> float:
    service = PayrollDeclarationService(session)
    if declaration_type == "its":
        data = await service.its_declaration(company_id, period_id)
        return float(data.get("total_its") or 0)
    method = {
        "cnps": service.cnps_bordereau,
        "cmu": service.cmu_declaration,
        "fdfp": service.fdfp_declaration,
        "dgi": service.dgi_declaration,
    }.get(declaration_type)
    if method is None:
        raise ValueError(f"Type de déclaration inconnu : {declaration_type}")
    data = await method(company_id, period_id)
    return float(data.get("grand_total") or 0)


@router.get("/declarations/{declaration_type}/status")
async def declaration_status(
    declaration_type: str,
    period_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("report", "view")),
):
    """Statut de dépôt/paiement d'une déclaration mensuelle."""
    try:
        return await DeclarationStatusService(session).get(
            user.company_id, declaration_type, period_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/declarations/{declaration_type}/status")
async def update_declaration_status(
    declaration_type: str,
    period_id: int,
    payload: DeclarationStatusIn,
    session: SessionDep,
    user: User = Depends(require_permission("payslip", "edit")),
):
    """Fait avancer une déclaration (généré → déposé → payé)."""
    try:
        amount = payload.amount
        if amount is None:
            amount = await _monthly_amount(
                session, user.company_id, period_id, declaration_type
            )
        return await DeclarationStatusService(session).set_status(
            user.company_id,
            declaration_type,
            period_id,
            payload.status,
            reference=payload.reference,
            amount=amount,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
