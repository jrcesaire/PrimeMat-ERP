"""Devis partagé en ligne et demandes de devis reçues du site."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from tests.test_lots_1_2 import _ctx, _level, _quote, _run

from app.core.config import settings
from app.core.database import get_session
from app.core.tenant import reset_tenant_context, set_current_company
from app.main import app
from app.modules.crm.models.partner import Partner
from app.modules.sales.models.order import SalesOrder
from app.modules.sales.models.quote import Quote
from app.modules.sales.models.web_request import WebRequest
from app.modules.sales.schemas import QuoteCreate, QuoteLineCreate, QuoteUpdate
from app.modules.sales.services.order_service import OrderService
from app.modules.sales.services.quote_service import QuoteService
from app.modules.sales.services.quote_share_service import QuoteShareService
from app.modules.sales.services.web_request_service import WebRequestService

SECRET = "secret-de-test"


@asynccontextmanager
async def _http(c):
    """Client HTTP anonyme branché sur la base de test."""
    app.dependency_overrides[get_session] = lambda: c.s
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://erp.test/api/v1"
        ) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session)


async def _shared(c, **kwargs):
    quote = await _quote(c, **kwargs)
    link = await QuoteShareService(c.s).share(quote)
    return quote.id, link.token


async def _reload(c, quote_id: int) -> Quote:
    set_current_company(c.company_id)
    return (await c.s.execute(
        select(Quote).where(Quote.id == quote_id).execution_options(populate_existing=True)
    )).scalar_one()


async def _orders(c) -> int:
    return await c.s.scalar(select(func.count(SalesOrder.id)))


# --------------------------------------------------------------------------- #
# Devis partagé
# --------------------------------------------------------------------------- #
def test_client_accepts_online_and_quote_is_confirmed():
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            quote_id, token = await _shared(c, qty=10)
            page = await http.get(f"/public/quotes/{token}")
            assert page.status_code == 200
            data = page.json()
            assert data["state"] == "open"
            assert data["amount_total"] == 11800
            assert data["lines"][0]["name"] == "Ciment"
            assert data["lines"][0]["quantity"] == "10"
            assert page.headers["cache-control"] == "no-store"

            body = {"name": "Awa Client", "version": data["version"]}
            done = await http.post(f"/public/quotes/{token}/accept", json=body)
            assert done.status_code == 200, done.text
            assert done.json()["state"] == "confirmed"
            assert (await _reload(c, quote_id)).status == "confirmed"
            assert float((await _level(c)).quantity_reserved) == 10

            # Un double clic ne crée pas de seconde commande.
            again = await http.post(f"/public/quotes/{token}/accept", json=body)
            assert again.json()["state"] == "confirmed"
            assert await _orders(c) == 1

            set_current_company(c.company_id)
            pending = await QuoteShareService(c.s).pending_acceptances()
            assert [(link.accepted_name, q.id) for link, q in pending] == [
                ("Awa Client", quote_id)
            ]
    _run(scenario())


def test_page_never_exposes_internal_data():
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            quote = await QuoteService(c.s).create_quote(QuoteCreate(
                partner_id=c.partner_id, notes="MARGE CONFIDENTIELLE",
                lines=[QuoteLineCreate(product_id=c.product_id, quantity=1, unit_price=1000)],
            ))
            token = (await QuoteShareService(c.s).share(quote)).token
            text = (await http.get(f"/public/quotes/{token}")).text
            assert "CONFIDENTIELLE" not in text
            assert "purchase" not in text and "margin" not in text
    _run(scenario())


def test_modified_quote_must_be_read_again():
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            quote_id, token = await _shared(c, qty=10)
            version = (await http.get(f"/public/quotes/{token}")).json()["version"]
            set_current_company(c.company_id)
            await QuoteService(c.s).update_quote(quote_id, QuoteUpdate(
                lines=[QuoteLineCreate(product_id=c.product_id, quantity=20, unit_price=1000)]
            ))
            c.s.expunge_all()
            refused = await http.post(
                f"/public/quotes/{token}/accept", json={"name": "Awa", "version": version}
            )
            assert refused.status_code == 409
            assert (await _reload(c, quote_id)).status == "draft"
    _run(scenario())


def _break_reservation(monkeypatch) -> None:
    async def refuse(*_args, **_kwargs):
        raise ValueError("Stock insuffisant : motif interne")

    monkeypatch.setattr(OrderService, "analyze_fulfillment", refuse)


def test_failed_confirmation_keeps_the_agreement(monkeypatch):
    async def scenario():
        _break_reservation(monkeypatch)
        async with _ctx() as c, _http(c) as http:
            quote_id, token = await _shared(c, qty=10)
            version = (await http.get(f"/public/quotes/{token}")).json()["version"]
            done = await http.post(
                f"/public/quotes/{token}/accept", json={"name": "Awa", "version": version}
            )
            assert done.status_code == 200, done.text
            assert done.json()["state"] == "accepted"
            # Le client ne voit pas le motif interne.
            assert "motif interne" not in done.text.lower()
            assert (await _reload(c, quote_id)).status == "draft"
            assert await _orders(c) == 0
            link = await QuoteShareService(c.s).link_for(quote_id)
            assert link.blocked_reason and link.accepted_name == "Awa"
            assert len(await QuoteShareService(c.s).pending_acceptances()) == 1
    _run(scenario())


def test_expired_revoked_and_unknown_links():
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            quote_id, token = await _shared(c, qty=1)
            quote = await _reload(c, quote_id)
            quote.valid_until = date.today() - timedelta(days=1)
            await c.s.commit()
            data = (await http.get(f"/public/quotes/{token}")).json()
            assert data["state"] == "expired"
            late = await http.post(
                f"/public/quotes/{token}/accept",
                json={"name": "Awa", "version": data["version"]},
            )
            assert late.status_code == 400

            set_current_company(c.company_id)
            await QuoteShareService(c.s).revoke(quote_id)
            assert (await http.get(f"/public/quotes/{token}")).status_code == 404
            assert (await http.get("/public/quotes/inconnu")).status_code == 404
            assert (await http.get("/public/quotes/inconnu/pdf")).status_code == 404
    _run(scenario())


def test_incomplete_quote_is_not_shared():
    async def scenario():
        async with _ctx() as c:
            quote = await QuoteService(c.s).create_quote(QuoteCreate(
                partner_id=c.partner_id,
                lines=[QuoteLineCreate(description="À préciser", quantity=1, unit_price=500)],
            ))
            with pytest.raises(ValueError, match="article"):
                await QuoteShareService(c.s).share(quote)
    _run(scenario())


def test_erp_routes_require_an_account():
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            for method, path in (
                ("POST", "/sales/quotes/1/share"), ("DELETE", "/sales/quotes/1/share"),
                ("GET", "/sales/quotes/1/share"), ("GET", "/sales/online-acceptances"),
                ("GET", "/sales/web-requests"), ("PATCH", "/sales/web-requests/1"),
                ("POST", "/sales/web-requests/1/quote"),
            ):
                response = await http.request(method, path)
                assert response.status_code in (401, 403), (method, path, response.status_code)
    _run(scenario())


# --------------------------------------------------------------------------- #
# Demandes du site
# --------------------------------------------------------------------------- #
def _payload(**changes):
    return {
        "reference": "DEM-20261225-0001", "requested_at": "2026-12-25T10:00:00Z",
        "full_name": "Awa Koné", "phone": "07 07 07 07 07", "email": "awa@example.com",
        "city": "Abidjan", "customer_type": "individual", "response_channel": "whatsapp",
        "delivery_requested": True, "delivery_location": "Cocody",
        "items": [
            {"product_name": "Ciment", "product_reference": "CIM", "unit_label": "sac",
             "quantity": 40},
            {"product_name": "Sable", "product_reference": "SAB", "quantity": 2.5,
             "note": "fin"},
        ],
        **changes,
    }


def _signed(payload, secret=SECRET, at=None):
    body = json.dumps(payload).encode()
    timestamp = str(int(at if at is not None else time.time()))
    signature = hmac.new(
        secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    return {"content": body, "headers": {
        "x-gea-timestamp": timestamp, "x-gea-signature": signature,
        "content-type": "application/json",
    }}


def test_site_request_signature_and_duplicates(monkeypatch):
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            url = "/public/site/requests"
            monkeypatch.setattr(settings, "site_api_secret", None)
            assert (await http.post(url, **_signed(_payload()))).status_code == 503

            monkeypatch.setattr(settings, "site_api_secret", SECRET)
            assert (await http.post(url, json=_payload())).status_code == 401
            assert (await http.post(url, **_signed(_payload(), secret="autre"))).status_code == 401
            old = _signed(_payload(), at=time.time() - 3600)
            assert (await http.post(url, **old)).status_code == 401
            assert (await http.post(url, **_signed(_payload(items=[])))).status_code == 422

            first = await http.post(url, **_signed(_payload()))
            assert first.status_code == 201, first.text
            second = await http.post(url, **_signed(_payload()))
            assert second.status_code == 200
            assert second.json()["id"] == first.json()["id"]
            assert await c.s.scalar(select(func.count(WebRequest.id))) == 1

            # Même référence pour une autre demande : signalée, jamais tue.
            other = _payload(requested_at="2026-12-25T11:00:00Z", full_name="Yao")
            assert (await http.post(url, **_signed(other))).status_code == 409
    _run(scenario())


async def _received(c, **changes) -> WebRequest:
    data = _payload(**changes)
    data["requested_at"] = datetime(2026, 12, 25, 10)
    request, _ = await WebRequestService(c.s).receive(c.company_id, data)
    return request


class _User:
    is_superuser = True

    def __init__(self, company_id):
        self.id, self.company_id = None, company_id
        self.roles: list = []


def test_quote_created_from_request():
    async def scenario():
        async with _ctx() as c:
            service = WebRequestService(c.s)
            request = await _received(c)
            rows, total = await service.list(status="open", q="koné", skip=0, limit=10)
            assert total == 1 and rows[0].id == request.id

            quote = await service.create_quote(request.id, _User(c.company_id))
            assert quote.status == "draft"
            known, free = sorted(quote.lines, key=lambda line: line.id)
            assert known.product_id == c.product_id and float(known.unit_price) == 1000
            assert float(known.quantity) == 40
            assert free.product_id is None and "Sable" in free.description
            assert "2,5" in free.description
            assert "Cocody" in quote.notes
            partner = await c.s.get(Partner, quote.partner_id)
            assert partner.name == "Awa Koné"

            # Deuxième clic : même devis.
            again = await service.create_quote(request.id, _User(c.company_id))
            assert again.id == quote.id
            assert (await service.get(request.id)).status == "quoted"
            assert (await service.list(status="open", q=None, skip=0, limit=10))[1] == 0
            with pytest.raises(ValueError):
                await service.set_status(request.id, "closed")

            # Même téléphone écrit autrement : même client.
            other = await _received(
                c, reference="DEM-2", phone="+225 0707070707", email=None, full_name="A. Koné"
            )
            second = await service.create_quote(other.id, _User(c.company_id))
            assert second.partner_id == quote.partner_id
    _run(scenario())


def test_closed_request_leaves_the_open_list():
    async def scenario():
        async with _ctx() as c:
            service = WebRequestService(c.s)
            request = await _received(c)
            await service.set_status(request.id, "closed")
            assert (await service.list(status="open", q=None, skip=0, limit=10))[1] == 0
            with pytest.raises(LookupError):
                await service.get(999)
            reset_tenant_context()
    _run(scenario())
