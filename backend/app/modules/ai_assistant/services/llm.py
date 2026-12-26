"""Accès au modèle d'IA, quel que soit le fournisseur.

Seul point du code qui parle à l'IA. Les deux clients rendent le même service :

- ``structured`` : une réponse JSON conforme à un schéma ;
- ``turn`` : un tour de conversation avec outils, rendu en blocs ``text`` et
  ``tool_use``.

Le reste du module écrit ses messages dans un format unique (blocs texte, image,
document) ; ``OpenAIClient`` les traduit pour les services compatibles OpenAI.
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import re
from types import SimpleNamespace
from typing import Any

from app.modules.ai_assistant.services.ai_config import AiConfig

logger = logging.getLogger(__name__)

MAX_TOKENS = 16_000
#: En deçà, une page de PDF est tenue pour un scan : elle est envoyée en image.
MIN_PAGE_TEXT = 40
PAGE_IMAGE_SIDE = 1600
#: Attente avant l'unique nouvel essai d'un service saturé.
RETRY_SECONDS = 4


class AIError(Exception):
    """Échec côté IA, avec un message présentable à l'utilisateur."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class KeyRefusedError(AIError):
    """Clé refusée : inutile d'essayer un modèle."""


def create_client(config: AiConfig) -> "AnthropicClient | OpenAIClient":
    if not config.configured:
        raise AIError(
            "L'assistant IA n'est pas configuré : renseignez le fournisseur et le modèle "
            "dans Paramètres > Assistant IA.", 503,
        )
    return client_for(config)


def client_for(config: AiConfig) -> "AnthropicClient | OpenAIClient":
    return (AnthropicClient if config.api_format == "anthropic" else OpenAIClient)(config)


def _reason(detail: str) -> str:
    """Motif donné par le fournisseur, prêt à compléter un message."""
    try:
        data = json.loads(detail)
        data = data[0] if isinstance(data, list) else data
        error = data.get("error") or data
        text = error if isinstance(error, str) else error.get("message") or error.get("detail")
    except (ValueError, AttributeError, IndexError, KeyError):
        return ""
    text = " ".join(str(text or "").split())
    return f" Réponse du fournisseur : « {text[:300]} »" if text else ""


def _status_error(code: int, detail: str) -> AIError:
    """Message utile à partir du code HTTP renvoyé par le fournisseur."""
    logger.warning("Erreur API IA %s : %s", code, " ".join(detail.split())[:500])
    if code in (401, 403):
        return KeyRefusedError(
            "Clé d'API refusée par le fournisseur d'IA. Recopiez-la en entier dans "
            "Paramètres > Assistant IA."
        )
    if code == 402:
        return AIError("Crédit épuisé chez le fournisseur d'IA.")
    if code == 404:
        return AIError(
            "Ce modèle n'est pas utilisable chez le fournisseur d'IA. Choisissez-en un autre dans "
            "Paramètres > Assistant IA." + _reason(detail)
        )
    if code == 413:
        return AIError("Document trop volumineux pour ce fournisseur d'IA.", 422)
    if code in (429, 503, 529):
        return AIError("Service IA saturé ou quota atteint. Réessayez dans une minute.", 503)
    return AIError("L'IA n'a pas pu traiter cette demande." + _reason(detail))


#: Modèles listés par les fournisseurs mais incapables de converser.
_NOT_CHAT = re.compile(
    r"embed|rerank|bge-|nvclip|whisper|tts|transcri|translate|speech|audio|voice|realtime|"
    r"imagen|image-|-image|dall-e|sora|veo|video|lyria|moderation|guard|safety|topic-control|"
    r"gliner|pii|calibration|starcoder|babbage|davinci|aqa|ocr", re.IGNORECASE,
)


def chat_models(names: list[str]) -> list[str]:
    """Modèles proposés au choix : ceux dont le nom n'annonce pas un autre usage."""
    return sorted(name for name in names if not _NOT_CHAT.search(name))


_TIMEOUT = "L'IA met trop de temps à répondre. Réessayez, ou augmentez le délai dans les paramètres."
_TOO_LONG = "Demande trop longue pour être traitée en une fois : divisez-la."


# ------------------------------------------------------------------ #
# Lecture des réponses JSON
# ------------------------------------------------------------------ #
def parse_json(text: str) -> Any:
    """JSON d'une réponse, même entourée de réflexions ou de balises Markdown."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    start, end = text.find("{"), text.rfind("}")
    try:
        return json.loads(text[start:end + 1])
    except ValueError as exc:
        raise AIError("Réponse de l'IA illisible. Réessayez.") from exc


def conform(value: Any, schema: dict[str, Any]) -> Any:
    """Ramène ``value`` au schéma ; ``ValueError`` si c'est impossible.

    Certains fournisseurs ne garantissent pas le format demandé : un champ
    facultatif oublié ou un nombre écrit entre guillemets reste exploitable.
    """
    if "anyOf" in schema:
        try:
            return None if value in (None, "") else conform(value, schema["anyOf"][0])
        except (ValueError, OverflowError):
            return None  # valeur inexploitable : le vendeur complétera
    kind = schema["type"]
    if kind == "object":
        if not isinstance(value, dict):
            raise ValueError("objet attendu")
        return {name: conform(value.get(name), sub) for name, sub in schema["properties"].items()}
    if kind == "array":
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("liste attendue")
        return [conform(item, schema["items"]) for item in value]
    if kind == "string":
        text = "" if value is None else str(value)
        choices = schema.get("enum")
        # Valeur hors liste : la dernière est la plus prudente (« low »).
        return text if not choices or text in choices else choices[-1]
    if value is None or isinstance(value, bool):
        raise ValueError("nombre attendu")
    number = float(str(value).replace(",", "."))
    return int(number) if kind == "integer" else number


# ------------------------------------------------------------------ #
# Claude (API native)
# ------------------------------------------------------------------ #
class AnthropicClient:
    def __init__(self, config: AiConfig) -> None:
        from anthropic import AsyncAnthropic

        self._model = config.model
        self._client = AsyncAnthropic(
            api_key=config.api_key,
            base_url=config.base_url or None,
            timeout=config.timeout_seconds,
            max_retries=1,
        )

    async def models(self) -> list[str]:
        page = await self._call(self._client.models.list(limit=100))
        return chat_models([model.id for model in page.data])

    async def structured(
        self, system: str, content: list[dict[str, Any]], schema: dict[str, Any]
    ) -> dict[str, Any]:
        response = await self._create(
            system=system,
            messages=[{"role": "user", "content": content}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
        )
        return parse_json("".join(b.text for b in response.content if b.type == "text"))

    async def turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Any:
        return await self._create(system=system, messages=messages, tools=tools)

    async def _create(self, **params: Any) -> Any:
        response = await self._call(self._client.messages.create(
            model=self._model, max_tokens=MAX_TOKENS, **params
        ))
        if response.stop_reason == "refusal":
            raise AIError("L'IA a refusé de traiter ce contenu.", 422)
        if response.stop_reason == "max_tokens":
            raise AIError(_TOO_LONG, 422)
        return response

    @staticmethod
    async def _call(request: Any) -> Any:
        import anthropic

        try:
            return await request
        except anthropic.APITimeoutError as exc:
            raise AIError(_TIMEOUT, 504) from exc
        except anthropic.APIConnectionError as exc:
            raise AIError("Service IA injoignable. Vérifiez la connexion du serveur.") from exc
        except anthropic.APIStatusError as exc:
            raise _status_error(exc.status_code, str(exc.message)) from exc


# ------------------------------------------------------------------ #
# Services compatibles OpenAI, en ligne ou locaux
# ------------------------------------------------------------------ #
class _Rejected(Exception):
    """Requête refusée par le service : un autre format peut lui convenir."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status


class OpenAIClient:
    #: (adresse, modèle) → premier format de réponse accepté, pour ne pas
    #: refaire à chaque demande les essais refusés.
    _formats: dict[tuple[str, str], int] = {}

    def __init__(self, config: AiConfig, transport: Any = None) -> None:
        self._config = config
        self._transport = transport

    async def models(self) -> list[str]:
        try:
            data = await self._request("GET", "/models")
        except _Rejected as exc:
            # Google répond 400, et non 401, à une clé invalide.
            raise _status_error(401 if exc.status == 400 else exc.status, str(exc)) from exc
        items = data.get("data") if isinstance(data, dict) else None
        # Google préfixe ses modèles (« models/… »), sans l'exiger en retour.
        return chat_models(
            [str(item["id"]).removeprefix("models/") for item in items or [] if item.get("id")]
        )

    async def structured(
        self, system: str, content: list[dict[str, Any]], schema: dict[str, Any]
    ) -> dict[str, Any]:
        parts = await asyncio.to_thread(_to_parts, content)
        messages = [
            {"role": "system", "content": (
                f"{system}\n\nRéponds uniquement par un objet JSON conforme à ce schéma, "
                f"sans aucun texte autour :\n{json.dumps(schema, ensure_ascii=False)}"
            )},
            {"role": "user", "content": (
                # Texte seul : la forme simple est la mieux acceptée.
                "\n\n".join(p["text"] for p in parts)
                if all(p["type"] == "text" for p in parts) else parts
            )},
        ]
        # Du plus strict au plus répandu : tous ne connaissent pas les schémas.
        formats: list[dict[str, Any]] = [
            {"response_format": {"type": "json_schema", "json_schema": {
                "name": "reponse", "strict": True, "schema": schema}}},
            {"response_format": {"type": "json_object"}},
            {},
        ]
        key = (self._config.base_url, self._config.model)
        rejected: _Rejected | None = None
        for index in range(self._formats.get(key, 0), len(formats)):
            try:
                message = await self._chat(messages, **formats[index])
            except _Rejected as exc:
                if exc.status not in (400, 422):
                    raise _status_error(exc.status, str(exc)) from exc
                rejected = exc
                continue
            self._formats[key] = index
            try:
                return conform(parse_json(_text_of(message)), schema)
            except (ValueError, OverflowError) as exc:
                raise AIError(
                    "Réponse incomplète de l'IA. Réessayez, ou choisissez un modèle plus capable."
                ) from exc
        logger.warning("Demande refusée par l'IA : %s", str(rejected)[:500])
        if any(part["type"] == "image_url" for part in parts):
            raise AIError(
                "Le modèle choisi ne sait peut-être pas lire les images. Collez la demande en "
                "texte, ou choisissez un modèle capable de lire les images.", 422,
            )
        raise AIError("L'IA n'a pas pu traiter cette demande." + _reason(str(rejected)))

    async def turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Any:
        payload: list[dict[str, Any]] = [{"role": "system", "content": system}]
        for message in messages:
            payload += _to_messages(message)
        try:
            answer = await self._chat(payload, tools=[
                {"type": "function", "function": {
                    "name": tool["name"], "description": tool["description"],
                    "parameters": tool["input_schema"],
                }} for tool in tools
            ])
        except _Rejected as exc:
            if exc.status in (400, 422):
                logger.warning("Outils refusés par l'IA : %s", str(exc)[:500])
                raise AIError(
                    "Le modèle choisi ne sait peut-être pas utiliser les outils de l'ERP. "
                    "Choisissez un modèle plus capable, ou corrigez les lignes à la main.", 422,
                ) from exc
            raise _status_error(exc.status, str(exc)) from exc
        return SimpleNamespace(content=_to_blocks(answer))

    # -------------------------------------------------------------- #
    async def _chat(self, messages: list[dict[str, Any]], **params: Any) -> dict[str, Any]:
        # Pas de « max_tokens » : le nom du paramètre varie selon les modèles.
        data = await self._request("POST", "/chat/completions", {
            "model": self._config.model, "messages": messages, **params,
        })
        try:
            choice = data["choices"][0]
            message = choice["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIError("Réponse de l'IA illisible. Réessayez.") from exc
        if choice.get("finish_reason") == "length":
            raise AIError(_TOO_LONG, 422)
        if message.get("refusal") or choice.get("finish_reason") == "content_filter":
            raise AIError("L'IA a refusé de traiter ce contenu.", 422)
        return message

    async def _request(self, method: str, path: str, body: Any = None) -> Any:
        import httpx

        headers = {}
        if self._config.api_key:
            headers["Authorization"] = f"Bearer {self._config.api_key}"
        limits = httpx.Timeout(self._config.timeout_seconds, connect=10)
        try:
            async with httpx.AsyncClient(timeout=limits, transport=self._transport) as http:
                for last in (False, True):
                    response = await http.request(
                        method, self._config.base_url + path, json=body, headers=headers
                    )
                    if last or response.status_code not in (429, 503):
                        break
                    await asyncio.sleep(RETRY_SECONDS)
        except httpx.ConnectTimeout as exc:
            raise AIError(self._unreachable()) from exc
        except httpx.TimeoutException as exc:
            raise AIError(_TIMEOUT, 504) from exc
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError) as exc:
            raise AIError(self._unreachable()) from exc
        if response.status_code >= 300:
            raise _Rejected(response.status_code, response.text)
        try:
            return response.json()
        except ValueError as exc:
            raise AIError("Cette adresse ne répond pas comme un service d'IA.") from exc

    def _unreachable(self) -> str:
        message = f"Service IA injoignable à l'adresse {self._config.base_url}."
        if self._config.local:
            message += " Vérifiez qu'il est démarré et accessible depuis le serveur de l'ERP."
        return message


# ------------------------------------------------------------------ #
# Traduction des messages
# ------------------------------------------------------------------ #
#: Champs d'une réponse à renvoyer tels quels au tour suivant : Gemini
#: (signatures) et DeepSeek (réflexion) refusent la suite sans eux.
_REPLAYED = ("role", "content", "tool_calls", "reasoning_content", "reasoning_details")


def _text_of(message: dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content or ""


def _to_blocks(message: dict[str, Any]) -> list[SimpleNamespace]:
    calls = message.get("tool_calls") or []
    for number, call in enumerate(calls):
        call["id"] = call.get("id") or f"call_{number}"
        call.setdefault("type", "function")
    source = {k: message[k] for k in _REPLAYED if message.get(k) is not None}
    source.update(role="assistant", content=message.get("content"))
    text = re.sub(r"<think>.*?</think>", "", _text_of(message), flags=re.DOTALL).strip()
    blocks = [SimpleNamespace(type="text", text=text, source=source)] if text else []
    for call in calls:
        arguments = call["function"].get("arguments") or "{}"
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except ValueError:
                arguments = None
        blocks.append(SimpleNamespace(
            type="tool_use", id=call["id"], name=call["function"]["name"], source=source,
            # Arguments illisibles : l'outil les refuse et le modèle corrige.
            input=arguments if isinstance(arguments, dict) else {},
        ))
    return blocks


def _to_messages(message: dict[str, Any]) -> list[dict[str, Any]]:
    content = message["content"]
    if isinstance(content, str):
        return [message]
    if message["role"] == "assistant":
        return [content[0].source]
    return [
        {"role": "tool", "tool_call_id": result["tool_use_id"], "content": (
            f"Erreur : {result['content']}" if result.get("is_error") else result["content"]
        )}
        for result in content
    ]


def _to_parts(content: list[dict[str, Any]]) -> list[dict[str, Any]]:
    parts: list[dict[str, Any]] = []
    for block in content:
        if block["type"] == "text":
            parts.append({"type": "text", "text": block["text"]})
        elif block["type"] == "image":
            source = block["source"]
            parts.append(_image_part(source["media_type"], source["data"]))
        else:
            parts += _pdf_parts(base64.b64decode(block["source"]["data"]))
    return parts


def _image_part(media_type: str, data: str) -> dict[str, Any]:
    return {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{data}"}}


def _pdf_parts(content: bytes) -> list[dict[str, Any]]:
    """PDF en texte si chaque page en contient, sinon une image par page.

    L'envoi direct d'un PDF n'existe que chez quelques fournisseurs.
    """
    import pypdfium2
    from pypdf import PdfReader

    try:
        pages = [
            page.extract_text(extraction_mode="layout").strip()
            for page in PdfReader(io.BytesIO(content)).pages
        ]
    except Exception:  # noqa: BLE001 — texte inexploitable : on passe par l'image
        pages = []
    if pages and all(len(re.sub(r"\s", "", page)) >= MIN_PAGE_TEXT for page in pages):
        return [{"type": "text", "text": "\n\n".join(pages)}]

    parts = []
    try:
        document = pypdfium2.PdfDocument(content)
        try:
            for page in document:
                scale = min(PAGE_IMAGE_SIDE / max(page.get_size()), 4)
                buffer = io.BytesIO()
                page.render(scale=scale).to_pil().convert("RGB").save(
                    buffer, format="JPEG", quality=85
                )
                parts.append(_image_part(
                    "image/jpeg", base64.standard_b64encode(buffer.getvalue()).decode("ascii")
                ))
        finally:
            document.close()
    except pypdfium2.PdfiumError as exc:
        raise AIError("PDF illisible ou endommagé.", 422) from exc
    return parts
