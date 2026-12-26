"""Assistant IA — réglages et dialogue avec les services compatibles OpenAI."""
from __future__ import annotations

import asyncio
import base64
import io
import json

import httpx
import pytest

from app.modules.ai_assistant.api import ai_settings
from app.modules.ai_assistant.services import llm as llm_module
from app.modules.ai_assistant.services import prompts
from app.modules.ai_assistant.services.ai_config import AiConfig, clean_url
from app.modules.ai_assistant.services.llm import (
    AIError,
    OpenAIClient,
    _pdf_parts,
    chat_models,
    conform,
    create_client,
    parse_json,
)
from app.core.services.setting_service import MASK

LOCAL = AiConfig(base_url="http://localhost:11434/v1", model="local")
CLOUD = AiConfig(base_url="https://api.exemple.com/v1", api_key="cle", model="m")
EXTRACTED = {"client_name": None, "remarks": None, "lines": [{
    "raw_text": "20 sacs", "designation": "ciment", "search_terms": "", "quantity": 20,
    "unit": "sac", "cuts": []}]}


def client(config, *answers):
    """Client dont le service rejoue ``answers`` ; garde les requêtes reçues."""
    seen, script = [], list(answers)

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request, json.loads(request.content) if request.content else None))
        answer = script.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    OpenAIClient._formats.clear()
    return OpenAIClient(config, httpx.MockTransport(handler)), seen


@pytest.fixture(autouse=True)
def _sans_attente(monkeypatch):
    monkeypatch.setattr(llm_module, "RETRY_SECONDS", 0)


def said(content=None, finish="stop", **message):
    return httpx.Response(200, json={"choices": [{
        "finish_reason": finish, "message": {"role": "assistant", "content": content, **message}}]})


def extract(llm, content=None):
    return asyncio.run(llm.structured(
        "consigne", content or [{"type": "text", "text": "20 sacs"}], prompts.EXTRACT_SCHEMA))


# --------------------------------- Réglages --------------------------------- #
@pytest.mark.parametrize(("typed", "expected"), [
    ("http://192.168.1.20:11434", "http://192.168.1.20:11434/v1"),
    ("localhost:1234/v1/", "http://localhost:1234/v1"),
    ("api.mistral.ai/v1/chat/completions", "https://api.mistral.ai/v1"),
    ("https://generativelanguage.googleapis.com/v1beta/openai",
     "https://generativelanguage.googleapis.com/v1beta/openai"),
    ("https://generativelanguage.googleapis.com",
     "https://generativelanguage.googleapis.com/v1beta/openai"),
    ("https://generativelanguage.googleapis.com/v1",
     "https://generativelanguage.googleapis.com/v1beta/openai"),
    ("openrouter.ai", "https://openrouter.ai/api/v1"),
    ("", ""),
])
def test_adresse(typed, expected):
    assert clean_url(typed, "openai") == expected


def test_adresse_invalide():
    with pytest.raises(ValueError):
        clean_url("file:///etc/passwd", "openai")


def test_configuration_complete():
    assert LOCAL.configured and LOCAL.local  # pas de clé pour un modèle local
    assert CLOUD.configured and not CLOUD.local
    assert not AiConfig(model="m").configured
    assert not AiConfig(api_format="anthropic", model="claude").configured
    assert AiConfig(api_format="anthropic", model="claude", api_key="k").host == "api.anthropic.com"
    with pytest.raises(AIError):
        create_client(AiConfig())


def test_cle_masquee_et_jamais_envoyee_ailleurs():
    assert CLOUD.masked()["api_key"] == MASK
    assert CLOUD.updated({"api_key": MASK, "model": "autre"}).api_key == "cle"
    assert CLOUD.updated({"api_key": MASK, "base_url": "https://autre.com/v1"}).api_key == ""
    assert CLOUD.updated({"base_url": "http://api.exemple.com/v1"}).api_key == ""
    assert CLOUD.updated({"api_key": "x", "base_url": "https://autre.com/v1"}).api_key == "x"


# ------------------------------ Réponse structurée ------------------------------ #
def test_demande_simple():
    llm, seen = client(CLOUD, said(json.dumps(EXTRACTED)))
    assert extract(llm) == EXTRACTED
    request, body = seen[0]
    assert str(request.url) == "https://api.exemple.com/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer cle"
    assert body["response_format"]["type"] == "json_schema"
    assert body["messages"][1]["content"] == "20 sacs"


def test_sans_cle_pas_d_entete():
    llm, seen = client(LOCAL, said(json.dumps(EXTRACTED)))
    extract(llm)
    assert "authorization" not in seen[0][0].headers


def test_format_refuse_puis_retenu():
    refus = httpx.Response(400, json={"error": "response_format"})
    llm, seen = client(CLOUD, refus, said(json.dumps(EXTRACTED)), said(json.dumps(EXTRACTED)))
    extract(llm)
    extract(llm)
    kinds = [body["response_format"]["type"] for _, body in seen]
    assert kinds == ["json_schema", "json_object", "json_object"]


def test_reponse_bavarde_et_approximative():
    text = ('<think>{hum}</think>Voici :\n```json\n{"lines": [{"raw_text": "20 sacs", '
            '"designation": "ciment", "quantity": "20,5"}]}\n```')
    llm, _ = client(LOCAL, said(text))
    line = extract(llm)["lines"][0]
    assert line["quantity"] == 20.5 and line["cuts"] == [] and line["unit"] is None


def test_conform():
    kind = {"type": "string", "enum": ["high", "low"]}
    assert conform("certain", kind) == "low"
    assert conform("beaucoup", {"anyOf": [{"type": "number"}, {"type": "null"}]}) is None
    with pytest.raises(ValueError):
        conform(None, {"type": "integer"})
    with pytest.raises(AIError):
        parse_json("désolé")


@pytest.mark.parametrize(("answer", "status", "words"), [
    (httpx.Response(401), 502, "Clé"),
    (httpx.Response(404, json=[{"error": {"message": "no longer available"}}]), 502,
     "no longer available"),
    (httpx.Response(404, text="404 page not found"), 502, "pas utilisable"),
    (httpx.Response(429), 503, "saturé"),
    (httpx.ReadTimeout("lent"), 504, "trop de temps"),
    (httpx.ConnectError("refus"), 502, "injoignable"),
    (httpx.Response(200, text="<html>"), 502, "ne répond pas comme"),
    (said("{", finish="length"), 422, "trop longue"),
    (said(None, refusal="non"), 422, "refusé"),
])
def test_erreurs_lisibles(answer, status, words):
    llm, _ = client(CLOUD, answer, answer)
    with pytest.raises(AIError) as error:
        extract(llm)
    assert error.value.status_code == status and words in str(error.value)


def test_service_sature_un_nouvel_essai():
    llm, seen = client(CLOUD, httpx.Response(429), said(json.dumps(EXTRACTED)))
    assert extract(llm) == EXTRACTED and len(seen) == 2


def test_essai_distingue_incapable_et_sature():
    good = said('{"article": "brouettes", "quantite": 35}')
    for answers, expected in (([good], True), ([httpx.Response(400)] * 3, False),
                              ([httpx.Response(429)] * 2, None)):
        llm, _ = client(CLOUD, *answers)
        assert asyncio.run(ai_settings._reads_photos(llm)) is expected


def test_modele_sans_vision():
    llm, _ = client(LOCAL, *[httpx.Response(400) for _ in range(3)])
    image = {"type": "image", "source": {"media_type": "image/jpeg", "data": "AAAA"}}
    with pytest.raises(AIError, match="images"):
        extract(llm, [image])


# ------------------------------------ Outils ------------------------------------ #
def test_conversation_avec_outils():
    call = {"function": {"name": "remove_line", "arguments": '{"line_id": 2}'},
            "extra_content": {"google": {"thought_signature": "sig"}}}
    llm, seen = client(CLOUD, said(None, tool_calls=[call], reasoning_content="hum"),
                       said("<think>x</think>Fait."))
    messages = [{"role": "user", "content": "retire la ligne 2"}]
    answer = asyncio.run(llm.turn("consigne", messages, prompts.CHAT_TOOLS))
    block = answer.content[0]
    assert (block.type, block.name, block.input) == ("tool_use", "remove_line", {"line_id": 2})

    messages += [
        {"role": "assistant", "content": answer.content},
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": block.id, "content": "non", "is_error": True}]},
    ]
    answer = asyncio.run(llm.turn("consigne", messages, prompts.CHAT_TOOLS))
    assert [b.text for b in answer.content] == ["Fait."]
    sent = seen[1][1]["messages"]
    # Signature et réflexion renvoyées : certains fournisseurs les exigent.
    assert sent[2]["tool_calls"][0]["extra_content"] and sent[2]["reasoning_content"] == "hum"
    assert sent[3] == {"role": "tool", "tool_call_id": block.id, "content": "Erreur : non"}
    assert seen[0][1]["tools"][0]["function"]["parameters"]["type"] == "object"


def test_arguments_illisibles():
    call = {"id": "a", "function": {"name": "remove_line", "arguments": "{oups"}}
    llm, _ = client(CLOUD, said(None, tool_calls=[call]))
    answer = asyncio.run(llm.turn("c", [{"role": "user", "content": "x"}], prompts.CHAT_TOOLS))
    assert answer.content[0].input == {}


def test_modeles_sans_conversation_ecartes():
    names = ["gemini-3.5-flash-lite", "gemini-embedding-001", "nvidia/nemotron-3.5-embed-8b",
             "whisper-1", "gpt-5", "nvidia/nemotron-3.5-super-vl-120b-a12b", "gpt-image-1"]
    assert chat_models(names) == [
        "gemini-3.5-flash-lite", "gpt-5", "nvidia/nemotron-3.5-super-vl-120b-a12b"]


def test_liste_des_modeles():
    llm, _ = client(CLOUD, httpx.Response(200, json={"data": [{"id": "models/b"}, {"id": "a"}]}))
    assert asyncio.run(llm.models()) == ["a", "b"]
    llm, _ = client(CLOUD, httpx.Response(400))
    with pytest.raises(AIError, match="Clé"):
        asyncio.run(llm.models())


# -------------------------------------- PDF -------------------------------------- #
def test_pdf_scanne_converti_en_images():
    from PIL import Image

    buffer = io.BytesIO()
    page = Image.new("RGB", (800, 1100), "white")
    page.save(buffer, "PDF", save_all=True, append_images=[page])
    parts = _pdf_parts(buffer.getvalue())
    assert [p["type"] for p in parts] == ["image_url"] * 2
    data = base64.b64decode(parts[0]["image_url"]["url"].split(",")[1])
    assert max(Image.open(io.BytesIO(data)).size) == 1600


def test_pdf_avec_texte_envoye_en_texte():
    reportlab = pytest.importorskip("reportlab.pdfgen.canvas")
    buffer = io.BytesIO()
    canvas = reportlab.Canvas(buffer)
    canvas.drawString(50, 700, "20 sacs de ciment CPJ 35 et 30 barres de fer a beton HA10")
    canvas.save()
    parts = _pdf_parts(buffer.getvalue())
    assert parts[0]["type"] == "text" and "ciment" in parts[0]["text"]
