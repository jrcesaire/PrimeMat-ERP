"""Poste relais : échanges, périmètre d'une succursale et droits d'écriture."""
from __future__ import annotations

import os
import subprocess
import sys
from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from tests.test_lots_1_2 import _ctx, _run

from app.core.api.relay import PushRequest, sync_push
from app.core.models.company import Agency, Company
from app.core.models.relay import Relay, RelayConflict
from app.core.models.setting import Setting
from app.core.models.user import User
from app.core.relay import client, files, guard, spec
from app.core.relay.server import Deposit, scope_of
from app.core.services.setting_service import clear_cache
from app.core.tenant import reset_tenant_context
from app.modules.catalogue.models.product import Product
from app.modules.crm.models.partner import Partner
from app.modules.sales.models.quote import Quote, QuoteLine

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _clean():
    clear_cache()
    yield
    reset_tenant_context()
    clear_cache()


@pytest.mark.parametrize("scenario", ["relay_scenario.py", "relay_sales_scenario.py"])
def test_parcours_serveur_et_relais(tmp_path, scenario):
    """Deux ERP réels : en ligne, coupure, retour, modifications des deux côtés."""
    done = subprocess.run(
        [sys.executable, str(Path(__file__).with_name(scenario)), str(tmp_path)],
        cwd=BACKEND, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=400,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONPATH": str(BACKEND)},
    )
    assert "PARCOURS COMPLET" in done.stdout, done.stdout[-1500:] + done.stderr[-3000:]


# ------------------------------------------------------------------ #
# Garde du poste relais
# ------------------------------------------------------------------ #
@pytest.mark.parametrize(("method", "path", "expected"), [
    ("GET", "/api/v1/payments/payments", True),
    ("POST", "/api/v1/sales/quotes", True),
    ("POST", "/api/v1/sales/quotes/", True),
    ("PUT", "/api/v1/sales/quotes/10000001", True),
    ("PUT", "/api/v1/crm/partners/3", True),
    ("POST", "/api/v1/core/auth/login", True),
    ("POST", "/api/v1/sales/quotes/3/confirm", True),
    ("POST", "/api/v1/sales/quotes/3/invoice", False),
    ("POST", "/api/v1/sales/orders/3/confirm", True),
    ("POST", "/api/v1/sales/orders/3/close", False),
    ("DELETE", "/api/v1/sales/orders/3", False),
    ("POST", "/api/v1/delivery/notes/from-order", True),
    ("POST", "/api/v1/delivery/notes/3/status", True),
    ("PATCH", "/api/v1/delivery/notes/3/schedule", True),
    ("POST", "/api/v1/delivery/notes/3/return", False),
    ("POST", "/api/v1/stock/movements", True),
    ("POST", "/api/v1/stock/warehouses", False),
    ("POST", "/api/v1/sales/pos/sales", False),
    ("DELETE", "/api/v1/sales/quotes/3", False),
    ("POST", "/api/v1/crm/partners/import", False),
    ("PUT", "/api/v1/core/settings/relay_rules", False),
    ("POST", "/api/v1/core/auth/change-password", False),
    ("POST", "/api/v1/payments/payments", False),
])
def test_ecritures_admises_sur_un_relais(method, path, expected):
    assert guard.allowed(method, path) is expected


def test_adresse_du_serveur():
    assert client.check_url("erp.exemple.ci/") == "https://erp.exemple.ci"
    assert client.check_url("http://127.0.0.1:8001/x") == "http://127.0.0.1:8001"
    for wrong in ("http://erp.exemple.ci", "ftp://erp.exemple.ci", "https://"):
        with pytest.raises(ValueError):
            client.check_url(wrong)


@pytest.mark.parametrize(("key", "expected"), [
    ("watermark.png", True), ("cgv.pdf", True), ("products/8/a1.webp", True),
    ("backgrounds/1/a-full.webp", True), ("depenses/3/recu.pdf", False),
    ("products/../secret", False), ("products/8/../../x", False), ("autre.pdf", False),
])
def test_fichiers_envoyes(key, expected):
    assert files.allowed(key) is expected


# ------------------------------------------------------------------ #
# Périmètre et dépôts
# ------------------------------------------------------------------ #
async def _world(c):
    """Deux succursales et une seconde entreprise ; un relais pour la première."""
    here = Agency(company_id=c.company_id, name="Azaguié", short_code="AZG")
    away = Agency(company_id=c.company_id, name="Ailleurs", short_code="AIL")
    rival = Company(name="Rivale", code="RIV", currency_code="XOF")
    c.s.add_all([here, away, rival])
    await c.s.flush()

    def user(name, company, agency=None, **more):
        item = User(
            email=f"{name}@exemple.ci", first_name=name, last_name="X", company_id=company,
            agency_id=agency, password_hash=f"$2b$12${name}", **more,
        )
        c.s.add(item)
        return item

    c.jean = user("jean", c.company_id, here.id)
    c.loin = user("loin", c.company_id, away.id)
    c.chef = user("chef", c.company_id, here.id, is_superuser=True)
    c.rival = user("rival", rival.id)
    c.relay = Relay(company_id=c.company_id, agency_id=here.id, name="R", slot=1)
    c.socle = Partner(company_id=c.company_id, name="Commun", role="client")
    c.hidden = Partner(company_id=c.company_id, name="D'ailleurs", role="client", agency_id=away.id)
    c.foreign = Partner(company_id=rival.id, name="Rival", role="client")
    c.product = Product(company_id=c.company_id, name="Ciment", reference="P1")
    c.s.add_all([
        c.relay, c.socle, c.hidden, c.foreign, c.product,
        Setting(company_id=c.company_id, key="com_smtp_password", value="secret", type="string"),
        Setting(company_id=c.company_id, key="un_token_quelconque", value="secret", type="string"),
        Setting(company_id=c.company_id, key="visible", value="oui", type="string"),
    ])
    await c.s.flush()
    c.here, c.away = here.id, away.id
    await c.s.commit()


def _quote_doc(c, **more):
    return {
        "id": 10_000_001, "reference": "DEV-AZG-000001-0127JK", "partner_id": c.socle.id,
        "status": "draft", "quote_date": "2027-01-02", "currency_code": "XOF",
        "amount_untaxed": "100", "discount_amount": "0", "tax_amount": "0",
        "shipping_amount": "0", "shipping_included": False, "amount_total": "100",
        "metadata_json": {}, "created_by": c.jean.id,
        "_children": {"quote_lines": [{
            "id": 2_000_000_001, "quote_id": 10_000_001, "product_id": c.product.id,
            "description": "Ciment", "quantity": "1", "sell_by_length": False,
            "unit_price": "100", "discount_percent": "0", "total_length": "0",
            "subtotal": "100", "position": 0, "_children": {"quote_line_cuts": []},
        }], "audit_logs": []},
        **more,
    }


def test_un_relais_ne_recoit_que_sa_succursale():
    async def scenario():
        async with _ctx() as c:
            await _world(c)
            for agency, age, status in (
                (c.here, 1, "confirmed"), (c.here, 200, "confirmed"),
                (c.here, 200, "draft"), (c.away, 1, "draft"),
            ):
                c.s.add(Quote(
                    company_id=c.company_id, agency_id=agency, partner_id=c.socle.id,
                    reference=f"D{agency}-{age}-{status}", status=status,
                    quote_date=date.today() - timedelta(days=age), currency_code="XOF",
                    updated_at=datetime.utcnow() - timedelta(days=age),
                    salesperson_id=c.rival.id,
                ))
            await c.s.commit()
            scope = await scope_of(c.s, c.relay)
            async def column(name, key):
                return {doc[key] for doc in (await scope.docs(name)).values()}

            assert await column("partners", "name") == {"Client", "Commun"}
            assert await column("settings", "key") == {"visible"}
            hashes = {
                doc["email"][:4]: doc["password_hash"]
                for doc in (await scope.docs("users")).values()
            }
            assert hashes == {"jean": "$2b$12$jean", "loin": "!", "chef": "!"}
            quotes = (await scope.docs("quotes")).values()
            assert {doc["reference"] for doc in quotes} == {
                f"D{c.here}-1-confirmed", f"D{c.here}-200-draft"}
            # Une référence hors périmètre est effacée, pas envoyée cassée.
            assert {doc["salesperson_id"] for doc in quotes} == {None}
    _run(scenario())


def test_depot_dun_devis_et_appartenance_imposee():
    async def scenario():
        async with _ctx() as c:
            await _world(c)
            deposit = Deposit(c.s, c.relay)
            doc = _quote_doc(c, company_id=c.rival.company_id, agency_id=c.away)
            item = {"table": "quotes", "doc": doc, "base": "", "sent": ""}
            [first] = await deposit.apply([item])
            assert first["status"] == "ok", first
            quote = await c.s.get(Quote, 10_000_001)
            assert (quote.company_id, quote.agency_id) == (c.company_id, c.here)
            line = await c.s.scalar(select(QuoteLine).where(QuoteLine.quote_id == quote.id))
            assert line.id < 1_000_000 and line.agency_id == c.here
            # Réponse perdue : le même envoi est reconnu, pas dupliqué.
            full = (await (await scope_of(c.s, c.relay)).docs("quotes"))["10000001"]
            [again] = await deposit.apply([{**item, "doc": deepcopy(full)}])
            assert again["status"] == "ok" and again["base"] == first["base"]
            # Envoi perdu puis nouvelle modification : pas un écart.
            [more] = await deposit.apply([{
                "table": "quotes", "doc": {**deepcopy(full), "notes": "suite"}, "base": "",
                "sent": first["base"],
            }])
            assert more["status"] == "ok"
            # Empreinte périmée : le serveur garde sa version et conserve la saisie.
            [late] = await deposit.apply([{
                "table": "quotes", "doc": {**deepcopy(full), "notes": "autre"},
                "base": first["base"], "sent": "",
            }])
            assert late["status"] == "conflict"
            await c.s.refresh(quote)
            assert quote.notes == "suite"
            conflict = await c.s.scalar(select(RelayConflict))
            assert conflict.payload["notes"] == "autre" and "000001" in conflict.label
    _run(scenario())


def test_depots_refuses():
    async def scenario():
        async with _ctx() as c:
            await _world(c)

            async def status(table="quotes", base="", **more):
                doc = _quote_doc(c, **more) if table == "quotes" else more
                [result] = await Deposit(c.s, c.relay).apply(
                    [{"table": table, "doc": doc, "base": base, "sent": ""}]
                )
                return result["status"], result.get("message", "")

            refused = [
                await status(id=20_000_001),  # plage d'un autre relais
                await status(id=5),  # plage du serveur
                await status(id="1 or 1=1"),
                await status(status="accepted"),
                await status(partner_id=c.foreign.id),
                await status(partner_id=c.hidden.id),
                await status(salesperson_id=c.rival.id),
                await status("partners", id=c.hidden.id, name="Pris"),
                await status("partners", id=c.foreign.id, name="Pris"),
                await status("partners", id=10_000_002),  # sans nom
            ]
            assert [kind for kind, _ in refused] == ["rejected"] * len(refused), refused
            assert all(message for _, message in refused)
            assert await c.s.scalar(select(Quote.id)) is None
            await c.s.refresh(c.hidden)
            assert c.hidden.name == "D'ailleurs"
            # Un lot continue après un refus.
            results = await Deposit(c.s, c.relay).apply([
                {"table": "quotes", "doc": _quote_doc(c, partner_id=c.hidden.id)},
                {"table": "quotes", "doc": _quote_doc(c, id=10_000_009)},
            ])
            assert [r["status"] for r in results] == ["rejected", "ok"]
    _run(scenario())


def test_base_occupee_nest_pas_un_refus(monkeypatch):
    """Une panne passagère doit être renvoyée, jamais notée « fiche illisible »."""
    async def scenario():
        async with _ctx() as c:
            await _world(c)
            body = PushRequest(
                schema_id=spec.fingerprint(), items=[{"table": "quotes", "doc": _quote_doc(c)}]
            )

            async def busy(*args):
                raise OperationalError("insert", {}, Exception("database is locked"))

            with monkeypatch.context() as patch:
                patch.setattr(Deposit, "_one", busy)
                with pytest.raises(HTTPException) as caught:
                    await sync_push(body, c.s, c.relay)
            assert caught.value.status_code == 503
            relay = await c.s.scalar(select(Relay))
            [done] = (await sync_push(body, c.s, relay))["results"]
            assert done["status"] == "ok"
    _run(scenario())


def test_un_devis_confirme_sur_le_serveur_nest_plus_modifiable():
    async def scenario():
        async with _ctx() as c:
            await _world(c)
            [first] = await Deposit(c.s, c.relay).apply([{"table": "quotes", "doc": _quote_doc(c)}])
            quote = await c.s.get(Quote, 10_000_001)
            quote.status = "confirmed"
            await c.s.commit()
            [result] = await Deposit(c.s, c.relay).apply([{
                "table": "quotes", "doc": _quote_doc(c, notes="x"), "base": first["base"],
            }])
            assert result["status"] == "conflict"
            await c.s.refresh(quote)
            assert quote.status == "confirmed" and quote.notes is None
    _run(scenario())


def test_valeurs_aller_retour():
    columns = spec.table("quotes").c
    for name, value in (
        ("amount_total", "12500.5"), ("quote_date", "2027-01-02"),
        ("created_at", datetime(2027, 1, 2, 3, 4, 5, 6).isoformat()),
        ("shipping_included", True), ("metadata_json", {"a": [1]}), ("notes", None),
    ):
        assert spec.dump(spec.load(columns[name], value)) == value
    regime = spec.table("companies").c.chart_of_accounts
    member = list(regime.type.python_type)[0]
    assert spec.load(regime, spec.dump(member)) is member
