"""
Endpoints API du module CRM — partenaires, contacts, adresses, chantiers.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile, status
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.core.services.copy_on_write import (
    hide_overridden,
    local_override,
    overridden_socle_ids,
    restore_group_version,
)
from app.core.services.record_lifecycle import (
    RecordInUse,
    RecordLifecycle,
    SharedRecordReadOnly,
    http_detail,
)
from app.core.tenant import get_current_agency
from app.modules.crm.models.partner import Partner
from app.modules.crm.schemas import (
    ContactCreate,
    PartnerCreate,
    PartnerRead,
    PartnerUpdate,
    SiteCreate,
    SiteRead,
)
from app.modules.crm.services.auxiliary_account_service import AuxiliaryAccountService
from app.modules.crm.services.crm_service import CrmService
from app.modules.crm.services.export_service import CrmExportService
from app.modules.crm.services.import_service import CrmImportService
from app.shared.file_export import export_response
from app.shared.file_import import read_rows_from_bytes
from app.shared.pagination import Limit, set_total_count, Skip

router = APIRouter()


@router.get("/partners", response_model=list[PartnerRead])
async def list_partners(
    session: SessionDep,
    response: Response,
    skip: Skip = 0,
    limit: Limit = 100,
    role: str | None = None,
    search: str | None = None,
    archived: bool | None = None,
    sort: Literal["name", "code", "role"] | None = None,
    order: Literal["asc", "desc"] = "asc",
    _: User = Depends(require_permission("partner", "view")),
):
    """Partenaires paginés (total dans ``X-Total-Count``), triables (lot L7).

    Socle partagé (D-06) : lorsqu'un établissement personnalise un tiers, la
    version groupe est masquée de sa liste au profit de sa surcharge locale.

    ``archived`` absent : tous les tiers, pour retrouver un nom sur un ancien
    document. Les écrans de choix écartent les archivés.
    """
    service = CrmService(session)
    partners = await service.list_partners(
        skip=skip, limit=limit, role=role, search=search, archived=archived,
        sort=sort, order=order,
    )
    agency_id = get_current_agency()
    if agency_id is not None:
        partners = hide_overridden(
            partners, await overridden_socle_ids(session, Partner, agency_id)
        )
    set_total_count(
        response,
        await service.count_partners(role=role, search=search, archived=archived),
    )
    return partners


# Déclaré AVANT /partners/{partner_id} : sinon « export » serait capturé
# comme identifiant et renverrait 422.
@router.get("/partners/export")
async def export_partners(
    session: SessionDep,
    format: str = "xlsx",
    template: bool = False,
    role: str | None = None,
    _: User = Depends(require_permission("partner", "view")),
):
    """Export Excel / CSV des contacts (aller‑retour avec l'import).

    - ``format`` : ``xlsx`` (défaut) ou ``csv`` ;
    - ``template=1`` : en‑têtes seuls → modèle vierge à remplir ;
    - ``role`` : filtre repris de l'écran (``client`` / ``supplier`` / ``other``).
    """
    headers, rows = await CrmExportService(session).partners(
        include_rows=not template, role=role
    )
    return export_response(format, "Contacts", headers, rows)


@router.get("/partners/auxiliary-account")
async def suggest_auxiliary_account(
    session: SessionDep,
    kind: Literal["customer", "supplier", "other"] = "customer",
    root: str | None = None,
    user: User = Depends(get_current_active_user),
):
    """Comptes collectifs possibles et prochain numéro libre (4111 + 1 = 4111001)."""
    return await AuxiliaryAccountService(session).suggest(user.company_id, kind, root)


@router.post("/partners", response_model=PartnerRead, status_code=status.HTTP_201_CREATED)
async def create_partner(
    body: PartnerCreate,
    session: SessionDep,
    user: User = Depends(require_permission("partner", "create")),
):
    service = CrmService(session)
    try:
        return await service.create_partner(body, company_id=user.company_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/partners/import")
async def import_partners(
    file: UploadFile,
    session: SessionDep,
    user: User = Depends(require_permission("partner", "create")),
):
    """Import de clients/fournisseurs depuis un fichier .xlsx ou .csv.

    Colonnes attendues (première ligne d'en-têtes) ::
        nom | code | role (client/fournisseur/autre) | telephone | email | ville
        | adresse | type_entite (particulier/entreprise) | ncc | limite_credit
        | compte_client (ex. 4111001) | compte_fournisseur (ex. 4011001)
        | type_tiers (ex. Associé) | compte_autre (ex. 4711001)

    Upsert par nom : les partenaires existants sont mis à jour.
    """
    content = await file.read()
    rows = read_rows_from_bytes(file.filename or "import.csv", content)
    service = CrmImportService(session, company_id=user.company_id)
    return await service.import_partners(rows)


@router.get("/partners/{partner_id}", response_model=PartnerRead)
async def get_partner(
    partner_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("partner", "view")),
):
    service = CrmService(session)
    partner = await service.get_partner(partner_id)
    if partner is None:
        raise HTTPException(status_code=404, detail="Partenaire introuvable")

    # Surcharge locale : c'est elle que l'établissement doit voir (D-06).
    agency_id = get_current_agency()
    if agency_id is not None:
        root_id = partner.override_of_id or partner.id
        override = await local_override(session, Partner, root_id, agency_id)
        if override is not None:
            partner = override
    return partner


@router.put("/partners/{partner_id}", response_model=PartnerRead)
async def update_partner(
    partner_id: int,
    body: PartnerUpdate,
    session: SessionDep,
    _: User = Depends(require_permission("partner", "edit")),
):
    """Met à jour un partenaire — **copy-on-write** sur une ligne du socle.

    Modifier un tiers partagé depuis un établissement ne touche jamais la
    version groupe : une surcharge locale est créée puis modifiée (D-06).
    """
    service = CrmService(session)
    partner = await service.get_partner(partner_id)
    if partner is None:
        raise HTTPException(status_code=404, detail="Partenaire introuvable")

    agency_id = get_current_agency()
    target_id = partner.id
    if agency_id is not None and partner.agency_id is None:
        copy = await service.local_copy(partner, agency_id)
        target_id = copy.id

    try:
        updated = await service.update_partner(target_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Partenaire introuvable")
    return updated


@router.post(
    "/partners/{partner_id}/override",
    response_model=PartnerRead,
    status_code=status.HTTP_201_CREATED,
)
async def override_partner(
    partner_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("partner", "edit")),
):
    """Crée (ou retourne) la version locale d'un tiers du socle."""
    agency_id = get_current_agency()
    if agency_id is None:
        raise HTTPException(
            status_code=400,
            detail="Aucun établissement actif : impossible de personnaliser",
        )
    service = CrmService(session)
    partner = await service.get_partner(partner_id)
    if partner is None:
        raise HTTPException(status_code=404, detail="Partenaire introuvable")

    copy = await service.local_copy(partner, agency_id)
    await session.commit()
    await session.refresh(copy)
    return copy


@router.delete(
    "/partners/{partner_id}/override", status_code=status.HTTP_204_NO_CONTENT
)
async def restore_partner(
    partner_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("partner", "edit")),
):
    """« Rétablir la version groupe » : supprime la surcharge locale."""
    agency_id = get_current_agency()
    if agency_id is None:
        raise HTTPException(status_code=400, detail="Aucun établissement actif")

    service = CrmService(session)
    partner = await service.get_partner(partner_id)
    if partner is None:
        raise HTTPException(status_code=404, detail="Partenaire introuvable")

    root_id = partner.override_of_id or partner.id
    if not await restore_group_version(session, Partner, root_id, agency_id):
        raise HTTPException(
            status_code=404, detail="Aucune personnalisation à rétablir"
        )
    await session.commit()
    return None


@router.delete("/partners/{partner_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_partner(
    partner_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("partner", "delete")),
):
    """Supprime un tiers sans aucune transaction (409 ``record_in_use`` sinon).

    Le superadministrateur le supprime pour tous les établissements.
    """
    partner = await CrmService(session).get_partner(partner_id)
    if partner is None:
        raise HTTPException(status_code=404, detail="Partenaire introuvable")
    try:
        await RecordLifecycle(session, user).delete(partner)
    except (RecordInUse, SharedRecordReadOnly) as exc:
        raise HTTPException(status_code=409, detail=http_detail(exc)) from exc
    return None


@router.post("/partners/{partner_id}/archive", response_model=PartnerRead)
@router.post("/partners/{partner_id}/unarchive", response_model=PartnerRead)
async def archive_partner(
    partner_id: int,
    request: Request,
    session: SessionDep,
    user: User = Depends(require_permission("partner", "delete")),
):
    """Retire un tiers des listes de choix, ou l'y remet."""
    partner = await CrmService(session).get_partner(partner_id)
    if partner is None:
        raise HTTPException(status_code=404, detail="Partenaire introuvable")
    try:
        return await RecordLifecycle(session, user).set_archived(
            partner, request.url.path.endswith("/archive")
        )
    except SharedRecordReadOnly as exc:
        raise HTTPException(status_code=409, detail=http_detail(exc)) from exc


# ------------------------------------------------------------------ #
# Contacts
# ------------------------------------------------------------------ #
@router.post("/partners/{partner_id}/contacts", status_code=status.HTTP_201_CREATED)
async def add_contact(
    partner_id: int,
    body: ContactCreate,
    session: SessionDep,
    _: User = Depends(require_permission("partner", "edit")),
):
    service = CrmService(session)
    partner = await service.get_partner(partner_id)
    if partner is None:
        raise HTTPException(status_code=404, detail="Partenaire introuvable")
    from app.modules.crm.models.partner import Contact

    contact = Contact(
        **body.model_dump(), partner_id=partner_id, company_id=partner.company_id
    )
    session.add(contact)
    await session.commit()
    await session.refresh(contact)
    return contact


# ------------------------------------------------------------------ #
# Chantiers (sites)
# ------------------------------------------------------------------ #
@router.get("/sites", response_model=list[SiteRead])
async def list_sites(
    session: SessionDep,
    partner_id: int | None = None,
    _: User = Depends(require_permission("site", "view")),
):
    service = CrmService(session)
    return await service.list_sites(partner_id=partner_id)


@router.post("/sites", response_model=SiteRead, status_code=status.HTTP_201_CREATED)
async def create_site(
    body: SiteCreate,
    session: SessionDep,
    partner_id: int,
    _: User = Depends(require_permission("site", "create")),
):
    service = CrmService(session)
    partner = await service.get_partner(partner_id)
    if partner is None:
        raise HTTPException(status_code=404, detail="Partenaire introuvable")
    return await service.create_site(partner, body)