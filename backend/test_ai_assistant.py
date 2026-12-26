"""
Suite autonome — assistant IA : demande client → brouillon de devis.

L'API et le service de devis sont réels ; le modèle est remplacé par des
réponses programmées. Exécution : ``cd backend ; python test_ai_assistant.py``
"""
import asyncio
import io
import os
import sys
import zipfile
from types import SimpleNamespace as NS

DB_NAME = "test_ai_assistant.db"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///./{DB_NAME}"
os.environ["FIRST_ADMIN_EMAIL"] = "admin@abc.com"
os.environ["FIRST_ADMIN_PASSWORD"] = "Admin@12345"

BACKEND = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BACKEND)
os.chdir(BACKEND)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if os.path.exists(DB_NAME):
    os.remove(DB_NAME)

import logging  # noqa: E402

logging.disable(logging.INFO)
CHECKS: list[bool] = []


def check(label: str, condition: object, detail: object = "") -> None:
    CHECKS.append(bool(condition))
    print(("  OK  " if condition else "  KO  ") + label + ("" if condition else f" — {detail}"))


class FakeLLM:
    """Rejoue les réponses prévues et garde trace des appels."""

    script: list = []
    calls: list = []

    async def _next(self, *args):
        FakeLLM.calls.append(args)
        answer = FakeLLM.script.pop(0)
        return await answer() if callable(answer) else answer

    async def structured(self, system, content, schema):
        return await self._next(content)

    async def turn(self, system, messages, tools):
        return await self._next(list(messages))


def say(text):
    return NS(content=[NS(type="text", text=text)])


def use(name, **args):
    return NS(content=[NS(type="tool_use", id=f"t_{name}", name=name, input=args)])


def want(text, designation, quantity=None, unit=None, cuts=()):
    return {"raw_text": text, "designation": designation, "search_terms": designation,
            "quantity": quantity, "unit": unit, "cuts": list(cuts)}


def match(line, product_id, quantity=None, confidence="high", alternatives=(), value_ids=(),
          cuts=(), issue=None):
    return {"line": line, "product_id": product_id, "confidence": confidence,
            "alternatives": list(alternatives), "value_ids": list(value_ids),
            "quantity": quantity, "cuts": list(cuts), "issue": issue}


def extracted(*lines, client=None):
    return {"client_name": client, "remarks": None, "lines": list(lines)}


async def main() -> int:  # noqa: PLR0915
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select

    from app.core.config import settings
    from app.core.database import AsyncSessionLocal, Base, engine
    from app.core.dependencies.company import require_company_profile
    from app.core.models.company import Company
    from app.core.services.seed_service import run_bootstrap_if_needed
    from app.main import app
    from app.modules.ai_assistant.services import quote_request_service as service
    from app.modules.ai_assistant.services.document_reader import read_document
    from app.modules.catalogue.models.product import Product, ProductUnit
    from app.modules.catalogue.models.variant import (
        ProductProperty, ProductPropertyLink, ProductPropertyValue,
    )
    from app.modules.crm.models.partner import Partner
    from app.modules.sales.models.quote import Quote

    service.create_client = lambda config: FakeLLM()
    app.dependency_overrides[require_company_profile] = lambda: None
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await run_bootstrap_if_needed()

    async with AsyncSessionLocal() as session:
        cid = (await session.execute(select(Company.id))).scalars().first()
        sac = ProductUnit(company_id=cid, name="sac", code="SACT")
        color = ProductProperty(company_id=cid, name="Couleur")
        session.add_all([sac, color])
        await session.flush()
        bleu = ProductPropertyValue(company_id=cid, property_id=color.id, value="Bleu",
                                    price_per_meter_delta=500)
        rouge = ProductPropertyValue(company_id=cid, property_id=color.id, value="Rouge")

        def product(ref, name, **extra):
            return Product(company_id=cid, reference=ref, name=name, status="active", **extra)

        ciment = product("T-CIM", "Ciment CPJ 35 sac 50 kg", selling_price=5000,
                         sale_unit_id=sac.id)
        fer10 = product("T-HA10", "Fer à béton HA10 barre 12 m", selling_price=4000)
        fer12 = product("T-HA12", "Fer à béton HA12 barre 12 m", selling_price=6000)
        tole = product("T-BAC", "Tôle bac alu-zinc", price_per_meter=3000,
                       sell_by_length=True, sale_mode="length")
        archive = product("T-OLD", "Ciment ancien", selling_price=1)
        archive.status = "archived"
        sans_prix = product("T-ZERO", "Brouette")
        client_a = Partner(company_id=cid, name="ETS Kouassi", role="client")
        client_b = Partner(company_id=cid, name="Client B", role="client")
        other = Company(name="Autre SARL", code="AUT", currency_code="XOF")
        session.add_all([bleu, rouge, ciment, fer10, fer12, tole, archive, sans_prix,
                         client_a, client_b, other])
        await session.flush()
        foreign = Product(company_id=other.id, reference="X", name="Ciment étranger",
                          selling_price=1, status="active")
        session.add_all([foreign, ProductPropertyLink(
            company_id=cid, product_id=tole.id, property_id=color.id)])
        await session.commit()
        P = NS(ciment=ciment.id, fer10=fer10.id, fer12=fer12.id, tole=tole.id, old=archive.id,
               zero=sans_prix.id, foreign=foreign.id, bleu=bleu.id, rouge=rouge.id,
               a=client_a.id, b=client_b.id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        res = await http.post("/api/v1/core/auth/login", json={
            "email": "admin@abc.com", "password": "Admin@12345"})
        http.headers["Authorization"] = f"Bearer {res.json()['access_token']}"
        root = "/api/v1/ai/quote-requests"

        async def send(text="demande", expect=201, script=(), **data):
            FakeLLM.script = list(script)
            r = await http.post(root, data={"text": text, **data})
            check(f"envoi → {expect}", r.status_code == expect, r.text[:300])
            return r.json()

        async def chat(rid, *script, expect=200):
            FakeLLM.script, FakeLLM.calls = list(script), []
            r = await http.post(f"{root}/{rid}/messages", json={"message": "ajuste"})
            check(f"message → {expect}", r.status_code == expect, r.text[:300])
            return r.json()

        async def quote(qid):
            return (await http.get(f"/api/v1/sales/quotes/{qid}")).json()

        print("\n[1] Demande → brouillon, client reconnu par son nom")
        d = await send(script=[
            extracted(
                want("20 sacs ciment", "ciment", 20, "sac"), want("fer de 10", "fer de 10", 30),
                want("10 tôles bleues de 6m", "tôle bleue", 10),
                want("5 seaux de colle", "colle carrelage", 5), client="ets kouassi",
            ),
            {"lines": [
                match(0, P.ciment, 20), match(1, P.fer10, 30, "low", [P.fer12]),
                match(2, P.tole, 10, value_ids=[P.bleu], cuts=[{"quantity": 10, "length": 6}]),
                match(3, None, 5),
            ]},
        ])
        rid, lines = d["id"], d["lines"]
        check("client associé", d["partner_id"] == P.a)
        check("brouillon créé", d["quote"] and d["quote"]["status"] == "draft", d["messages"])
        check("lignes sûres dans le devis, douteuses dehors",
              [x["ready"] for x in lines] == [True, False, True, False])
        check("prix ERP, écart de couleur compris",
              d["quote"]["amount_total"] == 20 * 5000 + 60 * 3500, d["quote"])
        check("suggestions proposées", [s["product_id"] for s in lines[1]["suggestions"]]
              == [P.fer10, P.fer12])
        sent = str(FakeLLM.calls)
        check("ni archive, ni autre entreprise, ni prix envoyés à l'IA",
              "Ciment ancien" not in sent and "étranger" not in sent and "5000" not in sent)

        print("\n[2] Corrections manuelles et apprentissage")
        qid = d["quote"]["id"]
        url = f"{root}/{rid}/lines"
        d = (await http.patch(f"{url}/2", json={"quantity": 40})).json()
        check("changer la quantité ne valide pas un produit douteux", not d["lines"][1]["ready"])
        d = (await http.patch(f"{url}/2", json={"product_id": P.fer12})).json()
        check("produit choisi → dans le devis", d["lines"][1]["subtotal"] == 40 * 6000, d)
        for pid in (P.old, P.foreign, 99999):
            r = await http.patch(f"{url}/4", json={"product_id": pid})
            check(f"produit {pid} refusé", r.status_code == 400, r.text)
        d = (await http.delete(f"{url}/4")).json()
        check("ligne retirée", len(d["lines"]) == 3)
        d = (await http.post(f"{root}/{rid}/undo")).json()
        check("annulation", len(d["lines"]) == 4)

        print("\n[3] Chatbot")
        d = await chat(rid, use("update_line", line_id=1, quantity=50),
                       use("set_global_discount", discount_percent=10), say("Fait."))
        q = await quote(qid)
        expected = (50 * 5000 + 40 * 6000 + 60 * 3500) * 0.9
        check("quantité et remise appliquées", abs(q["amount_total"] - expected) < 0.01, q)
        check("même devis mis à jour", d["quote"]["id"] == qid)
        d = await chat(rid, use("add_line", product_id=P.foreign, quantity=1), say("Impossible."))
        result = FakeLLM.calls[1][0][-1]["content"][0]
        check("produit forgé : erreur renvoyée au modèle", result.get("is_error"))
        check("devis intact", len((await quote(qid))["lines"]) == 3)
        d = await chat(rid, use("add_line", product_id=P.tole, quantity=5), say("Quelle longueur ?"))
        check("tôle sans longueur refusée", len(d["lines"]) == 4)
        d = await chat(rid, use("set_tax", tax_percent=18), say("Fait."))
        check("TVA", abs(d["quote"]["tax_amount"] - expected * 0.18) < 0.01, d["quote"])
        before = (await quote(qid))["amount_total"]
        await chat(rid, *[use("set_tax", tax_percent=0)] * 8, expect=422)
        check("boucle interrompue sans effet", (await quote(qid))["amount_total"] == before)

        print("\n[4] Devis modifié dans l'éditeur, puis repris par le chatbot")
        body = {"lines": [
            {"product_id": P.ciment, "quantity": 7, "unit_price": 4500, "description": "Livré",
             "section_name": "Gros œuvre"},
            {"description": "Transport", "quantity": 1, "unit_price": 15000},
        ], "tax_percent": 0}
        await http.put(f"/api/v1/sales/quotes/{qid}", json=body)
        d = (await http.get(f"{root}/{rid}")).json()
        check("lignes de l'éditeur reprises, en attente conservée",
              [x["ready"] for x in d["lines"]] == [True, True, False], d["lines"])
        line_id = d["lines"][0]["id"]
        d = await chat(rid, use("update_line", line_id=line_id, quantity=10), say("Fait."))
        q = await quote(qid)
        check("prix négocié, texte et ligne libre préservés",
              q["amount_total"] == 10 * 4500 + 15000 and q["lines"][0]["description"] == "Livré", q)
        check("section préservée", q["lines"][0]["section_name"] == "Gros œuvre", q["lines"])
        body["lines"][0].update(quantity=10, section_name="Toiture")
        await http.put(f"/api/v1/sales/quotes/{qid}", json=body)
        d = await chat(rid, use("set_tax", tax_percent=0), say("Fait."))
        check("section renommée seule : reprise aussi",
              (await quote(qid))["lines"][0]["section_name"] == "Toiture")

        async def concurrent_edit():
            r = await http.patch(f"{url}/{line_id}", json={"quantity": 11})
            check("correction pendant la réponse de l'IA", r.status_code == 200, r.text)
            return use("update_line", line_id=line_id, quantity=99)
        await chat(rid, concurrent_edit, say("Fait."), expect=409)
        check("correction manuelle conservée", (await quote(qid))["lines"][0]["quantity"] == 11)

        # Statut posé en base : avec deux entreprises, l'ERP refuse qu'un
        # super-administrateur sans entreprise active confirme un devis.
        async with AsyncSessionLocal() as session:
            (await session.get(Quote, qid)).status = "confirmed"
            await session.commit()
        r = await http.patch(f"{url}/{line_id}", json={"quantity": 1})
        check("devis confirmé verrouillé", r.status_code == 409, r.text)

        print("\n[5] Libellé appris, client choisi après coup, prix absent")
        d = await send(script=[
            extracted(want("Fer de 10 x 8", "Fer de 10", 8), want("brouette", "brouette", 1),
                      want("ciment 2 t", "ciment", 2, "tonne")),
            {"lines": [match(0, P.fer10, 8, "low"), match(1, P.zero, 1),
                       match(2, P.ciment, 2, issue="Unité demandée : tonne")]},
        ])
        check("correction passée réutilisée",
              d["lines"][0]["product_id"] == P.fer12 and d["lines"][0]["ready"])
        check("pas de devis sans client", d["quote"] is None)
        check("doute d'unité signalé", "tonne" in (d["lines"][2]["issue"] or ""))
        d = (await http.put(f"{root}/{d['id']}/partner", json={"partner_id": P.b})).json()
        check("devis créé au choix du client", d["quote"]["amount_total"] == 8 * 6000, d["quote"])
        check("prix absent signalé", "Prix absent" in (d["lines"][1]["issue"] or ""))
        d = (await http.patch(f"{root}/{d['id']}/lines/3", json={"quantity": 40})).json()
        check("quantité corrigée → ligne acceptée", d["lines"][2]["ready"])
        listed = (await http.get(root)).json()
        check("historique", len(listed) == 2 and listed[0]["partner_name"] == "Client B", listed)

        print("\n[6] Réglages du fournisseur")
        config = "/api/v1/ai/settings"
        check("non configuré au départ", not (await http.get("/api/v1/ai/status")).json()["configured"])
        r = await http.put(config, json={
            "api_format": "openai", "base_url": "https://api.exemple.com/v1",
            "api_key": "cle-secrete", "model": "m"})
        check("clé enregistrée, jamais renvoyée",
              r.status_code == 200 and "cle-secrete" not in r.text and r.json()["configured"], r.text)
        r = await http.get("/api/v1/ai/status")
        check("destinataire annoncé au vendeur",
              r.json()["host"] == "api.exemple.com" and not r.json()["local"], r.text)
        await http.post("/api/v1/core/settings/", json={"key": "com_smtp_password", "value": "mdp-smtp"})
        listed = (await http.get("/api/v1/core/settings/?limit=500")).text
        one = (await http.get("/api/v1/core/settings/ai_config")).text
        check("secrets absents de l'API générique",
              "ai_config" in listed and "cle-secrete" not in listed + one and "mdp-smtp" not in listed)
        r = await http.put(config, json={"base_url": "ftp://x"})
        check("adresse invalide refusée", r.status_code == 422, r.text)
        r = await http.put(config, json={"base_url": "http://192.168.1.9:11434", "model": "local"})
        check("modèle local : sans clé, l'ancienne est oubliée",
              r.json()["api_key"] == "" and r.json()["configured"] and r.json()["local"], r.text)
        r = await http.post(f"{config}/test", json={"base_url": "http://127.0.0.1:9"})
        check("essai : service injoignable expliqué",
              r.status_code == 200 and "injoignable" in r.json()["message"], r.text)

        print("\n[7] Refus et fichiers")
        await send(text=" ", expect=400)
        await send(script=[extracted()], expect=422)
        r = await http.post(root, files={"file": ("x.exe", b"MZ")})
        check("format refusé", r.status_code == 400)
        r = await http.post(root, files={"file": ("x.txt", b"a" * (11 * 1024 * 1024))})
        check("fichier trop gros refusé", r.status_code == 413)
        settings.ai_daily_requests = 2
        await send(expect=429)
        http.headers.pop("Authorization")
        check("authentification requise", (await http.get(root)).status_code in (401, 403))

    from openpyxl import Workbook
    from PIL import Image
    from pypdf import PdfWriter

    def saved(write):
        buffer = io.BytesIO()
        write(buffer)
        return buffer.getvalue()

    book = Workbook()
    book.active.append(["Ciment", 20])
    check("Excel lu", "Ciment | 20" in read_document("a.xlsx", saved(book.save))[1]["text"])
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    xml = (f"<w:document {ns}><w:body><w:p><w:r><w:t>Bonjour</w:t></w:r></w:p><w:tbl><w:tr>"
           "<w:tc><w:p><w:r><w:t>Fer 10</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>30</w:t>"
           "</w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>")

    def write_docx(buffer):
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("word/document.xml", xml)
    check("Word lu", read_document("a.docx", saved(write_docx))[1]["text"] == "Bonjour\nFer 10 | 30")
    photo = saved(lambda b: Image.new("RGBA", (4000, 3000)).save(b, "PNG"))
    check("photo convertie", read_document("a.png", photo)[1]["source"]["media_type"] == "image/jpeg")
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    check("PDF accepté", read_document("a.pdf", saved(writer.write))[0] == "pdf")
    writer.encrypt("secret")
    for name, data in (("a.pdf", saved(writer.write)), ("a.jpg", b"non"), ("a.docx", b"non"),
                       ("a.xlsx", b"non")):
        try:
            read_document(name, data)
            check(f"{name} illisible refusé", False)
        except ValueError:
            check(f"{name} illisible refusé", True)

    await engine.dispose()
    os.remove(DB_NAME)
    failed = CHECKS.count(False)
    print(f"\n{len(CHECKS)} vérifications, {failed} échec(s)")
    if not failed:
        print("TOUTES LES VÉRIFICATIONS SONT PASSÉES")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
