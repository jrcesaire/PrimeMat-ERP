"""Modèles de devis dessinés : schéma, gabarit imprimé, API et choix à l'impression."""
from __future__ import annotations

import asyncio
import copy
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core import database
from app.core.api import document_templates as api
from app.core.api import settings as settings_api
from app.core.dependencies.auth import get_current_active_user
from app.core.documents.custom_templates import builtin_key, quote_design
from app.core.documents.context import ContextBuilder
from app.core.documents.design import (
    Design,
    design_values,
    fill_text,
    shape_path,
    with_branch,
)
from app.core.documents.design_presets import preset
from app.core.documents.engine import DocumentEngine
from app.core.documents.preview import sample_quote_context
from app.core.models.company import Agency, Company
from app.core.models.document_template import DocumentTemplate
from app.core.models.setting import Setting
from app.core.schemas.company import PaymentInfo
from app.core.services import setting_service
from app.core.services.setting_service import SettingService

COMPANY = SimpleNamespace(
    name="Entreprise Témoin", logo=None, phone="01 02 03 04 05", email="contact@exemple.ci",
    address={"city": "Abidjan"}, rccm="RCCM-TEMOIN", ncc="NCC-TEMOIN", share_capital=None,
    currency_code="XOF",
)
LOGO = "data:image/png;base64,iVBORw0KGgo="


def blank() -> dict:
    return Design.model_validate(preset("vierge")).model_dump(mode="json")


def html(design: dict, company=COMPANY) -> str:
    context = {**sample_quote_context(company), "design": Design.model_validate(design)}
    return DocumentEngine().render_template(*DocumentEngine.quote_source(context))


# --------------------------------------------------------------------------- #
# Schéma
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("key", ["vierge", "modele_1", "modele_2", "modele_3"])
def test_les_points_de_depart_sont_valides_et_s_impriment(key) -> None:
    design = Design.model_validate(preset(key)).model_dump(mode="json")
    assert "Faîtière" in html(design)


def _rangee(design, **values):
    design["body"][0].update(values)


@pytest.mark.parametrize(
    "casser",
    [
        lambda d: d.update(body=[]),
        lambda d: _rangee(d, cells=[]),
        lambda d: _rangee(d, cells=[{"id": f"c{i}", "blocks": []} for i in range(10)]),
        lambda d: _rangee(d, fill="red;background:url(//x)"),
        lambda d: d["page"].update(color="expression(1)"),
        lambda d: _rangee(d, id='"><script>'),
        lambda d: d.update(inconnu=1),
        lambda d: d["shapes"].append({"id": "f", "pts": [], "closed": True}),
    ],
    ids=["sans tableau", "sans colonne", "10 colonnes", "css", "couleur", "id", "champ", "forme vide"],
)
def test_un_modele_invalide_est_refuse(casser) -> None:
    design = blank()
    casser(design)
    with pytest.raises(ValidationError):
        Design.model_validate(design)


def test_une_image_distante_est_refusee() -> None:
    design = blank()
    for src, valide in ((LOGO, True), ("https://exemple.ci/a.png", False), ("file:///etc/passwd", False)):
        essai = copy.deepcopy(design)
        essai["body"][0]["cells"][0]["blocks"].append({"id": "img", "type": "image", "src": src})
        if valide:
            Design.model_validate(essai)
        else:
            with pytest.raises(ValidationError):
                Design.model_validate(essai)


# --------------------------------------------------------------------------- #
# Gabarit
# --------------------------------------------------------------------------- #
def test_le_texte_saisi_ne_devient_pas_du_html() -> None:
    design = blank()
    design["body"][0]["cells"][0]["blocks"].append(
        {"id": "t", "type": "text", "text": "<script>alert(1)</script> {numero}"}
    )
    rendu = html(design)
    assert "<script>alert" not in rendu
    assert "&lt;script&gt;alert(1)&lt;/script&gt; DEV-000000" in rendu


def test_texte_a_trous() -> None:
    fields = {"ville": "Abidjan", "date": "01/01/2027", "ncc": ""}
    assert fill_text("{ville}, le {date}", fields) == "Abidjan, le 01/01/2027"
    assert fill_text("Avant\nNCC {ncc}\nAprès {autre}", fields) == "Avant\nAprès {autre}"


def test_valeurs_du_devis_d_exemple() -> None:
    values = design_values(sample_quote_context(COMPANY))
    assert values["fields"]["entreprise"] == "Entreprise Témoin"
    assert values["fields"]["rccm"] == "RCCM-TEMOIN"
    assert len([i for i in values["items"] if i["kind"] == "line"]) == 4


def test_trace_a_plusieurs_contours() -> None:
    def p(x, y, m=False):
        return {"x": x, "y": y, "ix": x, "iy": y, "ox": x, "oy": y, "m": m}

    design = blank()
    design["shapes"] = [
        {"id": "f", "fill": "#112233", "pts": [p(0, 0), p(9, 0), p(9, 9), p(2, 2, True), p(4, 2), p(4, 4)]}
    ]
    path = shape_path(Design.model_validate(design).shapes[0])
    assert path.count("M") == path.count("Z") == 2
    assert path in html(design)


def test_le_nom_n_est_ecrit_dans_l_en_tete_que_sans_logo() -> None:
    avec = SimpleNamespace(**{**vars(COMPANY), "logo": LOGO})
    nom = "<span>Entreprise Témoin</span>"
    for company, present in ((COMPANY, True), (avec, False)):
        rendu = DocumentEngine().render_template("quote.html", sample_quote_context(company))
        assert (nom in rendu) is present


SUCCURSALE = SimpleNamespace(
    name="Bouaké", address={"street": "Rue 12", "city": "Bouaké"}, phone="07 07", email="b@exemple.ci",
)


@pytest.mark.parametrize("modele", [None, "vierge", "modele_1", "modele_2", "modele_3"])
def test_le_devis_indique_sa_succursale_mais_pas_le_siege(modele) -> None:
    for branch in (SUCCURSALE, None):
        context = {**sample_quote_context(COMPANY), "branch": branch}
        if modele:
            context["design"] = preset(modele)
        rendu = DocumentEngine().render_template(*DocumentEngine.quote_source(context))
        assert ("Succursale : Bouaké | Rue 12, Bouaké | " in rendu) is bool(branch)
        assert ("b@exemple.ci" in rendu) is bool(branch)
        assert ("Succursale" in rendu) is bool(branch)


PAIEMENT = {
    "bank_name": "Banque Témoin", "rib": "CI000 01", "mobile_operator": "Wave",
    "mobile_number": "07 08", "qr": LOGO,
}


@pytest.mark.parametrize("modele", [None, "vierge", "modele_1", "modele_2", "modele_3"])
def test_le_devis_porte_les_informations_de_paiement(modele) -> None:
    for infos in (PAIEMENT, None):
        company = SimpleNamespace(**vars(COMPANY), payment_info=infos)
        context = {**sample_quote_context(company), "payment_details": None}
        if modele:
            context["design"] = preset(modele)
        rendu = DocumentEngine().render_template(*DocumentEngine.quote_source(context))
        for texte in ("Banque Témoin", "CI000 01", "Wave 07 08", LOGO, "Scannez pour payer"):
            assert (texte in rendu) is bool(infos), texte
        assert "IBAN :" not in rendu


@pytest.mark.parametrize(
    "gabarit", ["invoice.html", "invoice_modele_2.html", "invoice_modele_3.html"]
)
def test_la_facture_soldee_garde_le_rib_sans_qr(gabarit) -> None:
    class Facture:
        amount_total = amount_untaxed = 1000

        def __init__(self, paid):
            self.paid_amount = paid

        def __getattr__(self, name):
            return None

    company = SimpleNamespace(**vars(COMPANY), slogan=None, establishment=None, payment_info=PAIEMENT)
    for paid, qr in ((None, True), (400, True), (1000, False)):
        rendu = DocumentEngine().render_template(
            gabarit,
            {"invoice": Facture(paid), "company": company, "lines": [], "currency": "XOF"},
        )
        assert "CI000 01" in rendu
        assert (LOGO in rendu) is qr


def test_le_qr_doit_etre_une_image() -> None:
    assert PaymentInfo(qr=LOGO).qr == LOGO
    for qr in ("https://exemple.ci/qr.png", "data:image/svg+xml;base64,AAAA", 'x" onerror="'):
        with pytest.raises(ValidationError):
            PaymentInfo(qr=qr)


def test_un_modele_sans_succursale_la_recoit_une_seule_fois() -> None:
    design = blank()
    design["footer"] = design["footer"][:2]
    complete = with_branch(Design.model_validate(design))
    assert len(complete.footer) == 3
    assert with_branch(complete) is complete
    design["header"][0]["cells"][1]["blocks"].append(
        {"id": "t", "type": "text", "text": "Agence de {succursale}"}
    )
    assert len(with_branch(Design.model_validate(design)).footer) == 2


@pytest.mark.parametrize("socle", ["_model_base.html", "_model_base_modele_2.html"])
def test_le_pied_de_page_ne_recouvre_aucune_ligne(socle) -> None:
    """Chaque page porte la succursale, sous toutes les lignes du tableau."""
    import io

    import pypdfium2
    from playwright.async_api import Error

    context = {**sample_quote_context(COMPANY, long=True), "branch": SUCCURSALE, "doc_socle": socle}
    engine = DocumentEngine()
    html = engine.render_template("quote.html", context)
    try:
        document = pypdfium2.PdfDocument(io.BytesIO(engine._render_with_chromium(html)))
    except Error:
        pytest.skip("Chromium absent")

    def hauteurs(page, text):
        content = page.get_textpage()
        search, found = content.search(text), []
        while hit := search.get_next():
            found.append(content.get_charbox(hit[0])[1])
        return found

    assert len(document) > 1
    lignes = 0
    for page in document:
        (pied,) = hauteurs(page, "Succursale : Bouaké")
        tableau = hauteurs(page, "Faîtière") + hauteurs(page, "Tirefond")
        assert all(y > pied + 30 for y in tableau)
        assert pied < 60
        lignes += len(tableau)
    assert lignes == 16
    document.close()

    secours = engine._xhtml2pdf_safe_html(html)
    assert '<div class="cadre-page">' not in secours and secours.count("Succursale : Bouaké") == 1


def test_le_devis_du_modele_3_reprend_sa_mise_en_page() -> None:
    socle = "_model_base_modele_3.html"
    for cgv, en_pied in (("Mes conditions", True), ("Mes conditions " * 60, False)):
        context = {**sample_quote_context(COMPANY, cgv), "doc_socle": socle}
        template, values = DocumentEngine.quote_source(context)
        assert template == "quote_design.html"
        pied = [b.type for r in values["design"].footer for c in r.cells for b in c.blocks]
        assert ("terms" in pied) is en_pied
        assert "Mes conditions" in DocumentEngine().render_template(template, values)


def test_la_succursale_vient_du_document() -> None:
    agences = {1: Agency(name="Siège", is_headquarters=True), 2: Agency(name="Bouaké", is_headquarters=False)}

    class Session:
        async def get(self, _, key):
            return agences.get(key)

    def nom(agency_id):
        document = SimpleNamespace(agency_id=agency_id)
        branch = asyncio.run(ContextBuilder._load_branch(Session(), document))
        return branch and branch.name

    assert [nom(None), nom(1), nom(2), nom(9)] == [None, None, "Bouaké", None]


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #
def test_le_filigrane_passe_sur_les_fonds_et_sous_les_textes(monkeypatch, tmp_path) -> None:
    """Un tableau à fonds pleins laisse voir le filigrane, sans perdre son texte."""
    import io

    import pypdfium2
    from PIL import Image
    from playwright.async_api import Error

    fichier = tmp_path / "watermark.png"
    Image.new("RGB", (100, 100), "#ff0000").save(fichier)
    monkeypatch.setattr(DocumentEngine, "_watermark_file", lambda self: str(fichier))
    monkeypatch.setattr(DocumentEngine, "_watermark_opacity", lambda self: 1.0)
    monkeypatch.setattr(DocumentEngine, "_watermark_saturation", lambda self: 1.0)

    design = preset("modele_2").model_dump()
    for row in design["body"]:
        for cell in row["cells"]:
            for block in cell["blocks"]:
                if block["type"] == "items":
                    block.update(fill="#00ff00", head_fill="#00ff00", color="#000000")
    context = sample_quote_context(COMPANY, long=True) | {"design": Design.model_validate(design)}
    engine = DocumentEngine()
    try:
        page = engine._render_with_chromium(
            engine.render_to_html(*engine.quote_source(context)).replace(
                "<!--FILIGRANE-->", engine._watermark_html()
            )
        )
    except Error:
        pytest.skip("Chromium absent")
    document = pypdfium2.PdfDocument(io.BytesIO(page))
    assert len(document) > 1
    for index in range(2):
        image = document[index].render(scale=1).to_pil().convert("RGB")
        width, height = image.size
        centre = image.crop((width // 4, height // 3, width * 3 // 4, height * 2 // 3))
        pixels = [color for _, color in centre.getcolors(centre.width * centre.height)]
        assert not any(g > 200 and r < 60 for r, g, b in pixels), "fond au-dessus du filigrane"
        assert any(r < 90 for r, g, b in pixels), "texte caché par le filigrane"
    document.close()


def test_sans_logo_le_client_reste_sous_le_bandeau_du_modele_3() -> None:
    import io

    import pypdfium2
    from playwright.async_api import Error

    engine = DocumentEngine()
    context = {
        **sample_quote_context(SimpleNamespace(name="Sans logo")),
        "doc_socle": "_model_base_modele_3.html",
    }
    try:
        pdf = engine._render_with_chromium(engine.render_template(*engine.quote_source(context)))
    except Error:
        pytest.skip("Chromium absent")
    page = pypdfium2.PdfDocument(io.BytesIO(pdf))[0]
    content = page.get_textpage()
    index, _ = content.search("Client d'exemple").get_next()
    top = (page.get_height() - content.get_charbox(index)[3]) * 96 / 72
    assert top > 188, "le client est imprimé sur le bandeau"


@pytest.fixture
def base(monkeypatch):
    """Base en mémoire : deux entreprises, l'API vue par l'une ou l'autre."""
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(database, "AsyncSessionLocal", sessions)
    user = SimpleNamespace(id=1, company_id=1, is_superuser=True, user_roles=[])
    app = FastAPI()
    app.include_router(api.router, prefix="/m")
    app.include_router(settings_api.router, prefix="/s")

    async def session():
        async with sessions() as current:
            yield current

    app.dependency_overrides[database.get_session] = session
    app.dependency_overrides[get_current_active_user] = lambda: user

    def run(scenario):
        async def main():
            async with engine.begin() as connection:
                await connection.run_sync(
                    database.Base.metadata.create_all,
                    tables=[m.__table__ for m in (Company, DocumentTemplate, Setting)],
                )
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                await scenario(client, sessions, user)
            await engine.dispose()

        asyncio.run(main())

    setting_service.clear_cache()
    yield run
    setting_service.clear_cache()


def test_creer_modifier_choisir_supprimer(base) -> None:
    async def scenario(client, sessions, user):
        body = {"name": "  Mon devis ", "base": "modele_2", "design": blank()}
        created = await client.post("/m", json=body)
        assert created.status_code == 201, created.text
        key = created.json()["value"]
        assert (created.json()["label"], created.json()["custom"]) == ("Mon devis", True)

        listed = (await client.get("/m")).json()["templates"]
        assert [t["value"] for t in listed] == ["modele_1", "modele_2", "modele_3", key]

        body["design"]["page"]["margin_x"] = 50
        body["name"] = "Renommé"
        assert (await client.put(f"/m/{key}", json=body)).status_code == 200
        read = (await client.get(f"/m/{key}")).json()
        assert (read["name"], read["base"]) == ("Renommé", "modele_2")
        # Ce qui est relu est exactement ce qui a été envoyé, réglages par défaut compris.
        assert read["design"] == body["design"]

        # Choisi : il imprime les devis, et son modèle associé les autres documents.
        async with sessions() as session:
            session.add(Setting(key="doc_invoice_template", value=key))
            await session.commit()
            assert await builtin_key(session, key) == "modele_2"
        assert (await quote_design(1)).page.margin_x == 50
        assert await quote_design(2) is None
        assert (await client.delete(f"/m/{key}")).status_code == 409

        async with sessions() as session:
            await SettingService(session).set("doc_invoice_template", "modele_1")
            await session.commit()
        assert await quote_design(1) is None
        assert (await client.delete(f"/m/{key}")).status_code == 204
        assert (await client.get(f"/m/{key}")).status_code == 404

    base(scenario)


def test_choisir_un_modele_sur_une_base_neuve(base) -> None:
    """Le premier choix crée le réglage, le suivant le modifie."""

    async def scenario(client, sessions, user):
        url = "/s/doc_invoice_template"
        assert (await client.get(url)).json()["scope"] == "default"
        for value in ("modele_3", "modele_2"):
            answer = await client.put(url, json={"value": value})
            assert answer.status_code == 200, answer.text
            assert (await client.get(url)).json()["value"] == value
        async with sessions() as session:
            rows = (await session.execute(select(Setting))).scalars().all()
        assert [(row.key, row.value) for row in rows] == [("doc_invoice_template", "modele_2")]
        assert (await client.put("/s/inconnu", json={"value": "x"})).status_code == 404

    base(scenario)


def test_les_modeles_d_une_entreprise_restent_les_siens(base) -> None:
    async def scenario(client, sessions, user):
        body = {"name": "Privé", "base": "modele_1", "design": blank()}
        key = (await client.post("/m", json=body)).json()["value"]
        user.company_id = 2
        assert not any(t["custom"] for t in (await client.get("/m")).json()["templates"])
        for answer in (
            await client.get(f"/m/{key}"),
            await client.get(f"/m/{key}/preview"),
            await client.put(f"/m/{key}", json=body),
            await client.delete(f"/m/{key}"),
        ):
            assert answer.status_code == 404

    base(scenario)


def test_les_modeles_fournis_ne_se_modifient_pas(base) -> None:
    async def scenario(client, sessions, user):
        body = {"name": "x", "base": "modele_1", "design": blank()}
        assert (await client.get("/m/modele_1")).status_code == 200
        assert (await client.put("/m/modele_1", json=body)).status_code == 404
        assert (await client.delete("/m/modele_1")).status_code == 404
        assert (await client.post("/m", json={**body, "name": "  "})).status_code == 422

    base(scenario)


def test_un_modele_illisible_n_empeche_pas_l_impression(base) -> None:
    async def scenario(client, sessions, user):
        async with sessions() as session:
            session.add(DocumentTemplate(company_id=1, name="x", base="modele_1", design={"version": 9}))
            session.add(Setting(key="doc_invoice_template", value="perso_1"))
            await session.commit()
        assert await quote_design(1) is None

    base(scenario)
