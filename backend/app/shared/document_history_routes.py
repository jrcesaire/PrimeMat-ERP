"""Routes « historique » communes aux documents commerciaux."""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.core.services import document_history


class HistoryNote(BaseModel):
    text: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=document_history.NOTE_MAX_LENGTH
        ),
    ]


def add_history_routes(
    router: APIRouter, path: str, kind: str, model: Any, not_found: str
) -> None:
    """Ajoute la lecture de l'historique et l'ajout d'une note interne.

    Voir le document suffit : les coûts et les marges n'y figurent jamais.
    """

    async def load(session: Any, document_id: int) -> Any:
        # Requête (et non ``session.get``) : le périmètre de l'établissement
        # actif s'applique toujours.
        document = (
            await session.execute(select(model).where(model.id == document_id))
        ).scalar_one_or_none()
        if document is None:
            raise HTTPException(status_code=404, detail=not_found)
        return document

    @router.get(f"{path}/{{document_id}}/history", name=f"get_{kind}_history")
    async def read(
        document_id: int,
        session: SessionDep,
        limit: int = Query(default=200, ge=1, le=2000),
        _: User = Depends(require_permission(kind, "view")),
    ):
        """Historique du document : auteurs, dates et modifications."""
        document = await load(session, document_id)
        return await document_history.read_history(session, kind, document, limit)

    @router.post(
        f"{path}/{{document_id}}/history/notes",
        status_code=status.HTTP_201_CREATED,
        name=f"add_{kind}_note",
    )
    async def write(
        document_id: int,
        body: HistoryNote,
        session: SessionDep,
        _: User = Depends(require_permission(kind, "view")),
    ):
        """Ajoute une note interne, jamais visible du client ni modifiable."""
        document = await load(session, document_id)
        await document_history.add_note(session, kind, document, body.text)
        return {"ok": True}
