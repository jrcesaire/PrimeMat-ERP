"""Endpoints de l'assistant IA — demande client → brouillon de devis."""
from __future__ import annotations

from collections.abc import Awaitable
from typing import Annotated, TypeVar

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.api.deps import SessionDep
from app.core.config import settings
from app.core.dependencies.company import require_company_profile
from app.core.dependencies.permissions import require_permission
from app.core.models.company import Company
from app.core.models.user import User
from app.modules.ai_assistant.schemas import (
    AiStatus,
    LineUpdate,
    MessageCreate,
    PartnerUpdate,
    RequestListItem,
    RequestRead,
)
from app.modules.ai_assistant.services.ai_config import load_ai_config
from app.modules.ai_assistant.services.document_reader import read_document, text_block
from app.modules.ai_assistant.services.llm import AIError
from app.modules.ai_assistant.services.quote_request_service import QuoteRequestService

router = APIRouter()
T = TypeVar("T")

Creator = Annotated[User, Depends(require_permission("quote", "create"))]
Editor = Annotated[User, Depends(require_permission("quote", "edit"))]


async def _run(session: SessionDep, call: Awaitable[T]) -> T:
    """Traduit les erreurs métier en réponses HTTP lisibles."""
    try:
        return await call
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except AIError as exc:
        await session.rollback()
        raise HTTPException(exc.status_code, str(exc)) from exc
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    except (StaleDataError, IntegrityError) as exc:
        await session.rollback()
        raise HTTPException(
            409, "Cette demande vient d'être modifiée ailleurs. Rechargez-la et recommencez."
        ) from exc


@router.get("/status", response_model=AiStatus)
async def ai_status(session: SessionDep, _: Creator):
    config = await load_ai_config(session)
    return AiStatus(
        configured=config.configured, host=config.host, local=config.local,
        max_upload_mb=settings.ai_max_upload_mb,
    )


@router.get("/quote-requests", response_model=list[RequestListItem])
async def list_requests(session: SessionDep, user: Creator):
    return await _run(session, QuoteRequestService(session, user).list_recent())


@router.post(
    "/quote-requests", response_model=RequestRead, status_code=status.HTTP_201_CREATED
)
async def create_request(
    session: SessionDep,
    user: Creator,
    text: Annotated[str, Form()] = "",
    partner_id: Annotated[int | None, Form()] = None,
    file: Annotated[UploadFile | None, File()] = None,
    _company: Company = Depends(require_company_profile),
):
    """Analyse un texte et/ou un fichier, puis crée le brouillon de devis."""
    content, source_type, source_name = [], "text", None
    try:
        if file is not None:
            limit = settings.ai_max_upload_mb * 1024 * 1024
            data = await file.read(limit + 1)
            if len(data) > limit:
                raise HTTPException(
                    413, f"Fichier trop volumineux (maximum {settings.ai_max_upload_mb} Mo)."
                )
            source_name = file.filename or "document"
            source_type, block = read_document(source_name, data)
            content.append(block)
        if text.strip():
            content.append(text_block(text.strip()))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not content:
        raise HTTPException(400, "Collez un texte ou joignez un fichier.")
    service = QuoteRequestService(session, user)
    return await _run(session, service.analyze(source_type, source_name, content, partner_id))


@router.get("/quote-requests/{request_id}", response_model=RequestRead)
async def get_request(request_id: int, session: SessionDep, user: Creator):
    return await _run(session, QuoteRequestService(session, user).read(request_id))


@router.put("/quote-requests/{request_id}/partner", response_model=RequestRead)
async def set_partner(request_id: int, body: PartnerUpdate, session: SessionDep, user: Creator):
    """Choisit le client ; le brouillon est créé s'il ne l'était pas."""
    service = QuoteRequestService(session, user)
    return await _run(session, service.set_partner(request_id, body.partner_id))


@router.patch("/quote-requests/{request_id}/lines/{line_id}", response_model=RequestRead)
async def update_line(
    request_id: int, line_id: int, body: LineUpdate, session: SessionDep, user: Editor
):
    service = QuoteRequestService(session, user)
    return await _run(session, service.update_line(request_id, line_id, body))


@router.delete("/quote-requests/{request_id}/lines/{line_id}", response_model=RequestRead)
async def remove_line(request_id: int, line_id: int, session: SessionDep, user: Editor):
    return await _run(session, QuoteRequestService(session, user).remove_line(request_id, line_id))


@router.post("/quote-requests/{request_id}/undo", response_model=RequestRead)
async def undo(request_id: int, session: SessionDep, user: Editor):
    return await _run(session, QuoteRequestService(session, user).undo(request_id))


@router.post("/quote-requests/{request_id}/messages", response_model=RequestRead)
async def send_message(request_id: int, body: MessageCreate, session: SessionDep, user: Editor):
    """Ajuste le devis en langage naturel."""
    return await _run(session, QuoteRequestService(session, user).chat(request_id, body.message))
