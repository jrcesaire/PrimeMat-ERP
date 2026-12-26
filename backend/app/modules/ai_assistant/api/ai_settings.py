"""Réglages de l'assistant IA (Paramètres > Assistant IA)."""
from __future__ import annotations

import asyncio
import base64
import io
from collections.abc import Awaitable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import SessionDep
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.modules.ai_assistant.schemas import AiConfigUpdate, AiTestResult
from app.modules.ai_assistant.services.ai_config import AiConfig, load_ai_config, save_ai_config
from app.modules.ai_assistant.services.llm import AIError, KeyRefusedError, client_for
from app.modules.ai_assistant.services.prompts import CHAT_SYSTEM, CHAT_TOOLS

router = APIRouter()

Viewer = Annotated[User, Depends(require_permission("setting", "view"))]
Editor = Annotated[User, Depends(require_permission("setting", "edit"))]

PROBE_SECONDS = 45
_PROBE_SCHEMA = {
    "type": "object",
    "properties": {"article": {"type": "string"}, "quantite": {"type": "number"}},
    "required": ["article", "quantite"],
    "additionalProperties": False,
}


async def _merged(session: SessionDep, body: AiConfigUpdate) -> AiConfig:
    try:
        return (await load_ai_config(session)).updated(body.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/settings")
async def get_settings(session: SessionDep, _: Viewer) -> dict[str, Any]:
    """Réglages en vigueur ; la clé n'est jamais renvoyée."""
    return (await load_ai_config(session)).masked()


@router.put("/settings")
async def update_settings(session: SessionDep, body: AiConfigUpdate, _: Editor) -> dict[str, Any]:
    config = await _merged(session, body)
    await save_ai_config(session, config)
    return config.masked()


@router.post("/settings/test", response_model=AiTestResult)
async def test_settings(session: SessionDep, body: AiConfigUpdate, _: Editor):
    """Essaie les réglages saisis, sans les enregistrer.

    Sans modèle choisi, se contente de lister ceux du fournisseur.
    """
    config = await _merged(session, body)
    await session.commit()  # libère la connexion pendant les appels réseau
    if config.api_format == "openai" and not config.base_url:
        raise HTTPException(422, "Indiquez l'adresse du service.")
    if config.api_format == "anthropic" and not config.api_key:
        raise HTTPException(422, "Indiquez la clé d'API.")
    client = client_for(config)

    models: list[str] = []
    try:
        models = await client.models()
    except AIError as exc:
        # Tous les services n'ont pas de liste : le modèle saisi tranchera.
        if not config.model or isinstance(exc, KeyRefusedError):
            return AiTestResult(ok=False, message=str(exc))
    if not config.model:
        return AiTestResult(
            ok=False, models=models,
            message="Service joint. Choisissez un modèle." if models
            else "Service joint, mais aucun modèle n'est disponible.",
        )
    try:
        answer = await client.structured(
            "Tu relèves l'article et la quantité demandés.",
            [{"type": "text", "text": "Je voudrais 20 sacs de ciment"}], _PROBE_SCHEMA,
        )
    except AIError as exc:
        return AiTestResult(ok=False, message=str(exc), models=models)
    if answer["quantite"] != 20:
        return AiTestResult(
            ok=False, models=models,
            message="Le modèle répond, mais comprend mal une demande simple : choisissez-en un autre.",
        )
    photos, tools = await _reads_photos(client), await _uses_tools(client)
    remarks = []
    if photos is False:
        remarks.append("il ne lit pas les photos")
    if tools is False:
        remarks.append("il ne permet pas d'ajuster le devis par conversation")
    if None in (photos, tools):
        remarks.append("le service est trop lent ou saturé pour vérifier les photos et ajustements")
    return AiTestResult(
        ok=True, models=models,
        message=f"Le modèle répond, mais {', et '.join(remarks)}." if remarks
        else "Le modèle répond correctement : textes, photos et ajustements.",
    )


async def _probe(call: Awaitable[Any]) -> Any:
    """Réponse du modèle ; ``False`` s'il refuse, ``None`` si l'essai n'aboutit pas."""
    try:
        return await asyncio.wait_for(call, PROBE_SECONDS)
    except TimeoutError:
        return None
    except AIError as exc:
        return None if exc.status_code in (503, 504) else False


async def _reads_photos(client: Any) -> bool | None:
    from PIL import Image, ImageDraw, ImageFont

    picture = Image.new("RGB", (640, 160), "white")
    ImageDraw.Draw(picture).text((30, 50), "35 brouettes", "black", ImageFont.load_default(48))
    buffer = io.BytesIO()
    picture.save(buffer, format="JPEG")
    image = {"type": "image", "source": {
        "type": "base64", "media_type": "image/jpeg",
        "data": base64.standard_b64encode(buffer.getvalue()).decode("ascii"),
    }}
    answer = await _probe(client.structured(
        "Tu relèves l'article et la quantité écrits sur la photo.", [image], _PROBE_SCHEMA))
    return answer["quantite"] == 35 if answer else answer


async def _uses_tools(client: Any) -> bool | None:
    ask = [{"role": "user", "content": "Retire la ligne 2 du devis."}]
    answer = await _probe(client.turn(CHAT_SYSTEM, ask, CHAT_TOOLS))
    return answer and any(b.type == "tool_use" and b.name == "remove_line" for b in answer.content)
