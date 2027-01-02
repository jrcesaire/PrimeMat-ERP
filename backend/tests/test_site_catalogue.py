"""Catalogue remis au site et signal envoyé à chaque changement."""
from __future__ import annotations

import asyncio
import time

import httpx
import pytest
from sqlalchemy import update
from tests.test_lots_1_2 import _ctx, _run
from tests.test_quote_online import SECRET, _http, _received, _User

from app.core import site_link
from app.core.config import settings
from app.core.models.company import Agency
from app.core.services.copy_on_write import ensure_local_copy
from app.core.services.record_lifecycle import RecordLifecycle
from app.core.storage import storage
from app.core.tenant import set_current_agency, set_current_company
from app.modules.catalogue.models.product import Product, ProductCategory
from app.modules.catalogue.models.product_agency import ProductAgency
from app.modules.catalogue.models.variant import (
    ProductProperty,
    ProductPropertyLink,
    ProductPropertyValue,
)
from app.modules.catalogue.schemas import ProductUpdate
from app.modules.catalogue.services.product_service import CatalogueService
from app.modules.catalogue.services.site_catalogue_service import SiteCatalogueService
from app.modules.sales.services.web_request_service import WebRequestService


@pytest.fixture(autouse=True)
def _secret(monkeypatch):
    monkeypatch.setattr(settings, "site_api_secret", SECRET)
    monkeypatch.setattr(settings, "site_url", None)


def _headers() -> dict[str, str]:
    timestamp = str(int(time.time()))
    return {"x-gea-timestamp": timestamp, "x-gea-signature": site_link.sign(b"", timestamp)}


async def _catalogue(http) -> dict:
    response = await http.get("/public/site/catalogue", headers=_headers())
    assert response.status_code == 200, response.text
    return response.json()


async def _agency(c, name="Siège", headquarters=True) -> int:
    agency = Agency(
        company_id=c.company_id, name=name, code=name[:5], is_headquarters=headquarters
    )
    c.s.add(agency)
    await c.s.commit()
    return agency.id


def test_catalogue_is_signed_and_public_only():
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            assert (await http.get("/public/site/catalogue")).status_code == 401

            category = ProductCategory(
                company_id=c.company_id, name="Tôles", sale_mode="length", is_active=True
            )
            color = ProductProperty(company_id=c.company_id, name="Couleur")
            c.s.add_all([category, color])
            await c.s.flush()
            c.s.add_all([
                ProductPropertyValue(company_id=c.company_id, property_id=color.id, value=v)
                for v in ("Rouge", "Bleu")
            ])
            product = await c.s.get(Product, c.product_id)
            product.category_id, product.sale_mode = category.id, "length"
            product.internal_notes = "CONFIDENTIEL"
            c.s.add(ProductPropertyLink(
                company_id=c.company_id, product_id=product.id, property_id=color.id
            ))
            c.s.add(Product(
                company_id=c.company_id, reference="INT", name="Interne", enable_sales=False
            ))
            await c.s.commit()
            c.s.expunge_all()

            data = await _catalogue(http)
            assert [x["name"] for x in data["categories"]] == ["Tôles"]
            [line] = data["products"]
            assert line["id"] == c.product_id and line["reference"] == "CIM"
            assert line["unit_code"] == "ML" and line["category_id"] == category.id
            assert line["attributes"] == [{"name": "Couleur", "values": ["Rouge", "Bleu"]}]
            text = str(data)
            assert "CONFIDENTIEL" not in text and "price" not in text
            assert "1000" not in text and "700" not in text
    _run(scenario())


def test_site_shows_the_headquarters_version():
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            headquarters = await _agency(c)
            branch = await _agency(c, "Dépôt", headquarters=False)
            root = await c.s.get(Product, c.product_id)
            for agency_id, name in ((branch, "Ciment dépôt"), (headquarters, "Ciment 42,5")):
                copy = await ensure_local_copy(c.s, Product, root, agency_id)
                copy.name = name
            await c.s.commit()
            [line] = (await _catalogue(http))["products"]
            assert (line["id"], line["name"]) == (c.product_id, "Ciment 42,5")

            # Retiré d'un seul établissement : encore vendu. De tous : retiré du site.
            c.s.add(ProductAgency(company_id=c.company_id, agency_id=branch,
                                  product_id=c.product_id, is_active=False))
            await c.s.commit()
            assert len((await _catalogue(http))["products"]) == 1
            c.s.add(ProductAgency(company_id=c.company_id, agency_id=headquarters,
                                  product_id=c.product_id, is_active=False))
            await c.s.commit()
            assert (await _catalogue(http))["products"] == []
    _run(scenario())


def test_product_image(monkeypatch):
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            url = f"/public/site/products/{c.product_id}/image"
            assert (await http.get(url, headers=_headers())).status_code == 404
            product = await c.s.get(Product, c.product_id)
            product.image_key, product.image_content_type = "products/1/abc.webp", "image/webp"
            await c.s.commit()

            async def download(key):
                assert key == "products/1/abc.webp"
                return b"photo"
            monkeypatch.setattr(storage, "download", download)
            assert (await http.get(url)).status_code == 401
            found = await http.get(url, headers=_headers())
            assert found.content == b"photo" and found.headers["content-type"] == "image/webp"
            assert (await _catalogue(http))["products"][0]["image"] == "abc.webp"
    _run(scenario())


def test_every_change_is_signalled_once_committed(monkeypatch):
    monkeypatch.setattr(settings, "site_url", "https://site.test")
    signals: list[int] = []
    monkeypatch.setattr(site_link, "notify_catalogue_changed", lambda: signals.append(1))

    async def scenario():
        async with _ctx() as c:
            signals.clear()
            service = CatalogueService(c.s)
            await service.update_product(c.product_id, ProductUpdate(name="Ciment gris"))
            assert signals
            signals.clear()
            await service.set_product_image(c.product_id, "products/1/x.webp", "image/webp")
            assert signals
            signals.clear()

            await c.s.execute(
                update(Product).where(Product.id == c.product_id).values(name="En lot")
            )
            assert not signals  # rien tant que ce n'est pas validé
            await c.s.commit()
            assert signals
            signals.clear()

            product = await c.s.get(Product, c.product_id)
            product.name = "Abandonné"
            await c.s.flush()
            await c.s.rollback()
            await c.s.commit()
            assert not signals

            # Une vente ou un devis ne concerne pas le catalogue.
            await _received(c)
            assert not signals
            await RecordLifecycle(c.s, _User(c.company_id)).set_archived(
                await c.s.get(Product, c.product_id), True
            )
            assert signals and not await SiteCatalogueService(c.s, c.company_id)._products()
            signals.clear()
            await c.s.delete(await c.s.get(Product, c.product_id))
            await c.s.commit()
            assert signals
    _run(scenario())


def test_signal_is_signed_grouped_and_retried(monkeypatch):
    monkeypatch.setattr(settings, "site_url", "https://site.test/")
    monkeypatch.setattr(site_link, "_DELAY", 0.01)
    monkeypatch.setattr(site_link, "_RETRIES", (0.01, 0.01))
    calls: list[httpx.Request] = []
    answers = [503, 202, 202]

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(answers.pop(0))

    real = httpx.AsyncClient
    monkeypatch.setattr(
        site_link.httpx, "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler), **kw),
    )

    async def scenario():
        for _ in range(5):
            site_link.notify_catalogue_changed()
        await asyncio.gather(*site_link._tasks)
        assert len(calls) == 2  # un refus, puis la reprise
        request = calls[-1]
        assert str(request.url) == "https://site.test/api/erp/catalogue"
        timestamp = request.headers["x-gea-timestamp"]
        assert request.headers["x-gea-signature"] == site_link.sign(request.content, timestamp)
        site_link.notify_catalogue_changed()
        await asyncio.gather(*site_link._tasks)
        assert len(calls) == 3
    _run(scenario())


def test_requested_product_is_recognised_by_its_id():
    async def scenario():
        async with _ctx() as c:
            headquarters = await _agency(c)
            root = await c.s.get(Product, c.product_id)
            copy = await ensure_local_copy(c.s, Product, root, headquarters)
            copy.selling_price = 1200
            await c.s.commit()
            copy_id = copy.id
            item = {"product_id": c.product_id, "product_name": "Ancien nom",
                    "product_reference": "ANCIENNE-REF", "quantity": 3}
            service = WebRequestService(c.s)
            request = await _received(c, items=[item])
            set_current_company(c.company_id)
            set_current_agency(headquarters)
            quote = await service.create_quote(request.id, _User(c.company_id))
            [line] = quote.lines
            assert line.product_id == copy_id and float(line.unit_price) == 1200

            # Identifiant inconnu : la référence prend le relais.
            item = {"product_id": 999, "product_name": "X", "product_reference": "CIM",
                    "quantity": 1}
            other = await _received(c, reference="DEM-9", items=[item])
            quote = await service.create_quote(other.id, _User(c.company_id))
            assert quote.lines[0].product_id is not None
    _run(scenario())
