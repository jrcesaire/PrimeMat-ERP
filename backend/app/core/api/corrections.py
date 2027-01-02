"""Corrections du superadministrateur : chercher, prévoir, supprimer, rouvrir, modifier."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_company_id
from app.core.dependencies.permissions import require_superuser
from app.core.models.audit_log import AuditLog
from app.core.services.superadmin_correction import (
    ERASE,
    SPECS,
    CorrectionRefused,
    SuperadminCorrection,
    search,
)

router = APIRouter(dependencies=[Depends(require_superuser)])

Accounting = Literal["reverse", "erase"]


class CorrectionRequest(BaseModel):
    action: Literal["delete", "reopen"]
    accounting: Accounting = "reverse"
    #: Supprime aussi les pièces nées de celle-ci.
    linked: bool = False
    reason: str | None = Field(default=None, max_length=500)
    #: Référence recopiée : exigée pour effacer les écritures.
    confirmation: str | None = None


class EditRequest(BaseModel):
    values: dict[str, Any]
    reason: str | None = Field(default=None, max_length=500)


def _known(kind: str) -> str:
    if kind not in SPECS:
        raise HTTPException(status_code=404, detail="Type de pièce inconnu")
    return kind


def _refused(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=409, detail=str(exc))


@router.get("/types")
async def list_types() -> list[dict[str, Any]]:
    """Types de pièces, dans l'ordre d'affichage."""
    return [
        {"key": kind, "label": spec.label, "group": spec.group,
         "can_edit": bool(spec.fields), "accounting": bool(spec.sources or spec.stock)
         or kind in ("product", "journal_entry", "fixed_asset", "payroll_period")}
        for kind, spec in SPECS.items()
    ]


@router.get("/log")
async def list_corrections(
    session: SessionDep,
    company_id: int = Depends(get_current_company_id),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    """Corrections faites, la plus récente d'abord."""
    rows = (await session.execute(
        select(AuditLog)
        .where(AuditLog.company_id == company_id, AuditLog.action.like("superadmin.%"))
        .order_by(AuditLog.id.desc()).limit(limit)
    )).scalars().all()
    return [{
        "id": row.id, "action": row.action.removeprefix("superadmin."),
        "label": SPECS[row.entity_type].label if row.entity_type in SPECS else row.entity_type,
        "reference": (row.old_values or {}).get("reference"),
        "user": row.user_name, "created_at": row.created_at,
        "reason": (row.new_values or {}).get("reason"),
        "erased": (row.new_values or {}).get("accounting") == ERASE,
        "removed": (row.new_values or {}).get("removed") or [],
    } for row in rows]


@router.get("/{kind}")
async def list_records(
    kind: str,
    session: SessionDep,
    company_id: int = Depends(get_current_company_id),
    search_text: str = Query(default="", alias="search", max_length=100),
    record_id: int | None = Query(default=None, alias="id"),
    limit: int = Query(default=25, ge=1, le=100),
    skip: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    return await search(session, company_id, _known(kind), search_text, limit, skip, record_id)


@router.post("/{kind}/{record_id}/preview")
async def preview(
    kind: str, record_id: int, body: CorrectionRequest, session: SessionDep,
    company_id: int = Depends(get_current_company_id),
) -> dict[str, Any]:
    """Ce que la correction ferait ; rien n'est enregistré."""
    service = SuperadminCorrection(
        session, company_id, body.accounting if body.action == "delete" else "reverse",
        body.linked and body.action == "delete",
    )
    run = service.preview_delete if body.action == "delete" else service.preview_reopen
    try:
        return await run(_known(kind), record_id)
    except ValueError as exc:
        raise _refused(exc) from exc


@router.post("/{kind}/{record_id}")
async def apply(
    kind: str, record_id: int, body: CorrectionRequest, session: SessionDep,
    company_id: int = Depends(get_current_company_id),
) -> dict[str, Any]:
    """Applique la correction et la trace."""
    _known(kind)
    if body.action == "reopen":
        try:
            return await SuperadminCorrection(session, company_id).reopen(
                kind, record_id, body.reason
            )
        except ValueError as exc:
            raise _refused(exc) from exc
    service = SuperadminCorrection(session, company_id, body.accounting, body.linked)
    try:
        if body.accounting == ERASE:
            if not (body.reason or "").strip():
                raise CorrectionRefused("Indiquez le motif : il est obligatoire pour tout effacer.")
            title = service._title(kind, await service._row(kind, record_id))
            if (body.confirmation or "").strip() != title.strip():
                raise CorrectionRefused(f"Recopiez « {title} » pour confirmer l'effacement.")
        return await service.delete(kind, record_id, body.reason)
    except ValueError as exc:
        raise _refused(exc) from exc


@router.patch("/{kind}/{record_id}")
async def edit(
    kind: str, record_id: int, body: EditRequest, session: SessionDep,
    company_id: int = Depends(get_current_company_id),
) -> dict[str, Any]:
    """Modifie une fiche qui n'a pas d'écran de modification."""
    try:
        return await SuperadminCorrection(session, company_id).edit(
            _known(kind), record_id, body.values, body.reason
        )
    except ValueError as exc:
        raise _refused(exc) from exc


__all__ = ["router"]
