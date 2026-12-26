"""Réglages de l'assistant IA (Paramètres > Assistant IA)."""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import SessionDep
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.modules.ai_assistant.schemas import AiConfigUpdate, AiTestResult
from app.modules.ai_assistant.services.ai_config import AiConfig, load_ai_config, save_ai_config
from app.modules.ai_assistant.services.llm import AIError, client_for

router = APIRouter()

Viewer = Annotated[User, Depends(require_permission("setting", "view"))]
Editor = Annotated[User, Depends(require_permission("setting", "edit"))]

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
        if not config.model:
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
    if answer.get("quantite") != 20:
        return AiTestResult(
            ok=False, models=models,
            message="Le modèle répond, mais comprend mal une demande simple : choisissez-en un autre.",
        )
    return AiTestResult(ok=True, message="Le modèle répond correctement.", models=models)
