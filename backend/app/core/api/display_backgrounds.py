"""
Images d'arrière-plan de l'interface.

- GET    /settings/backgrounds                  — bibliothèque de l'entreprise
- POST   /settings/backgrounds                  — ajout (JPEG, PNG ou WebP, ≤ 8 Mo)
- GET    /settings/backgrounds/{id}/{variant}   — fichier (``full``, ``blur``, ``thumb``)
- DELETE /settings/backgrounds/{id}             — suppression
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from pydantic import BaseModel

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.core.services.display_backgrounds import MAX_BYTES, DisplayBackgroundService
from app.core.tenant import get_current_company

router = APIRouter()


class BackgroundRead(BaseModel):
    id: str
    #: Niveaux de gris (0-255) des zones les plus sombres et les plus claires.
    dark: int
    light: int


def _service(session: SessionDep, user: User) -> DisplayBackgroundService:
    return DisplayBackgroundService(session, get_current_company() or user.company_id)


@router.get("", response_model=list[BackgroundRead])
async def list_backgrounds(
    session: SessionDep, user: User = Depends(get_current_active_user)
):
    return await _service(session, user).images()


@router.post("", response_model=BackgroundRead, status_code=status.HTTP_201_CREATED)
async def add_background(
    session: SessionDep,
    file: UploadFile,
    user: User = Depends(require_permission("setting", "edit")),
):
    try:
        # Un octet de plus que la limite suffit pour refuser sans tout lire.
        return await _service(session, user).add(await file.read(MAX_BYTES + 1))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{image_id}/{variant}")
async def read_background(
    session: SessionDep,
    image_id: str,
    variant: Literal["full", "blur", "thumb"],
    user: User = Depends(get_current_active_user),
):
    data = await _service(session, user).read(image_id, variant)
    if data is None:
        raise HTTPException(status_code=404, detail="Image introuvable")
    return Response(
        content=data,
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=604800, immutable"},
    )


@router.delete("/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_background(
    session: SessionDep,
    image_id: str,
    user: User = Depends(require_permission("setting", "edit")),
):
    if not await _service(session, user).delete(image_id):
        raise HTTPException(status_code=404, detail="Image introuvable")
