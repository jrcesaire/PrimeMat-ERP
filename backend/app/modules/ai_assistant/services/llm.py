"""Accès au modèle Claude (API Anthropic).

Seul point du code qui parle au fournisseur : le reste du module reçoit des
dictionnaires ou des blocs de réponse, et les tests branchent un faux client.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)

MAX_TOKENS = 16_000


class AIError(Exception):
    """Échec côté IA, avec un message présentable à l'utilisateur."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class LLMClient:
    """Enveloppe minimale autour du SDK Anthropic."""

    def __init__(self) -> None:
        if not settings.ai_configured:
            raise AIError(
                "L'assistant IA n'est pas configuré : renseignez ANTHROPIC_API_KEY "
                "dans le fichier .env du serveur.",
                503,
            )
        from anthropic import AsyncAnthropic

        self._client = AsyncAnthropic(
            api_key=settings.anthropic_api_key,
            base_url=settings.anthropic_base_url or None,
            timeout=settings.ai_timeout_seconds,
            max_retries=1,
        )

    async def structured(
        self, system: str, content: list[dict[str, Any]], schema: dict[str, Any]
    ) -> dict[str, Any]:
        """Appel dont la réponse respecte ``schema``."""
        response = await self._create(
            system=system,
            messages=[{"role": "user", "content": content}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
        )
        text = "".join(b.text for b in response.content if b.type == "text")
        try:
            return json.loads(text)
        except ValueError as exc:
            raise AIError("Réponse de l'IA illisible. Réessayez.") from exc

    async def turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Any:
        """Un tour de conversation avec outils."""
        return await self._create(system=system, messages=messages, tools=tools)

    async def _create(self, **params: Any) -> Any:
        import anthropic

        try:
            response = await self._client.messages.create(
                model=settings.ai_model, max_tokens=MAX_TOKENS, **params
            )
        except anthropic.APITimeoutError as exc:
            raise AIError("L'IA met trop de temps à répondre. Réessayez.", 504) from exc
        except anthropic.APIConnectionError as exc:
            raise AIError("Service IA injoignable. Vérifiez la connexion du serveur.") from exc
        except anthropic.APIStatusError as exc:
            logger.warning("Erreur API IA %s : %s", exc.status_code, exc.message)
            if exc.status_code in (401, 403):
                raise AIError("Clé API de l'IA refusée. Vérifiez ANTHROPIC_API_KEY.") from exc
            if exc.status_code in (429, 529):
                raise AIError("Service IA saturé. Réessayez dans une minute.", 503) from exc
            raise AIError("L'IA n'a pas pu traiter cette demande.") from exc

        if response.stop_reason == "refusal":
            raise AIError("L'IA a refusé de traiter ce contenu.", 422)
        if response.stop_reason == "max_tokens":
            raise AIError(
                "Demande trop longue pour être traitée en une fois : divisez-la.", 422
            )
        return response
