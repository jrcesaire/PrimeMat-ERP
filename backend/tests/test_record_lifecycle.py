"""Suppression et archivage des produits et des tiers."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
from types import SimpleNamespace

from sqlalchemy import func, select
from tests.test_lots_1_2 import _ctx, _quote, _run
from tests.test_quote_online import _http

from app.core.database import Base
from app.core.dependencies.auth import get_current_active_user
from app.core.models.audit_log import AuditLog
from app.core.models.company import Agency
from app.core.services.copy_on_write import ensure_local_copy
from app.core.services.record_lifecycle import LABELS, LOOSE_LINKS, OWNED
from app.core.tenant import INCLUDE_ALL_AGENCIES, set_current_agency, set_current_company
from app.main import app
from app.modules.accounting.models.journal_entry import JournalEntry, JournalEntryLine
from app.modules.catalogue.models.product import Product
from app.modules.crm.models.partner import Partner
from app.modules.stock.models.inventory import StockLevel

ALL = {INCLUDE_ALL_AGENCIES: True}


@asynccontextmanager
async def _shop(superuser: bool = True):
    """Deux établissements ; l'appelant travaille dans le premier."""
    async with _ctx(stock=0) as c, _http(c) as http:
        c.here, c.there = [
            Agency(company_id=c.company_id, name=name, code=name) for name in ("ICI", "LABAS")
        ]
        c.s.add_all([c.here, c.there])
        await c.s.commit()
        user = SimpleNamespace(
            id=None, company_id=c.company_id, is_superuser=superuser, is_active=True,
            user_roles=[],
        )
        # Chaque requête retrouve le contexte que pose l'authentification.
        async def current():
            set_current_company(None if superuser else c.company_id)
            set_current_agency(c.here.id)
            return user

        app.dependency_overrides[get_current_active_user] = current
        try:
            yield c, http
        finally:
            app.dependency_overrides.pop(get_current_active_user)


async def _count(c, model) -> int:
    return await c.s.scalar(select(func.count(model.id)).execution_options(**ALL))


async def _copies(c, model, record_id: int) -> None:
    root = await c.s.get(model, record_id)
    for agency in (c.here, c.there):
        await ensure_local_copy(c.s, model, root, agency.id)
    await c.s.commit()


def test_le_superadmin_supprime_pour_tous_les_etablissements():
    async def scenario():
        async with _shop() as (c, http):
            await _copies(c, Product, c.product_id)
            await _copies(c, Partner, c.partner_id)
            assert (await _count(c, Product), await _count(c, Partner)) == (3, 3)
            # Depuis l'écran, c'est la version locale qui est affichée.
            [local] = (await http.get("/catalogue/products")).json()
            assert local["override_of_id"] == c.product_id
            assert (await http.delete(f"/catalogue/products/{local['id']}")).status_code == 204
            assert (await http.delete(f"/crm/partners/{c.partner_id}")).status_code == 204
            assert (await _count(c, Product), await _count(c, Partner)) == (0, 0)
            actions = (await c.s.execute(select(AuditLog.action).order_by(AuditLog.id))).scalars()
            assert list(actions)[-2:] == ["product.deleted", "partner.deleted"]
    _run(scenario())


def test_une_fiche_qui_a_servi_s_archive():
    async def scenario():
        async with _shop() as (c, http):
            await _quote(c)
            await _copies(c, Product, c.product_id)
            await _copies(c, Partner, c.partner_id)
            for path, record_id in (
                ("/catalogue/products", c.product_id), ("/crm/partners", c.partner_id)
            ):
                refused = await http.delete(f"{path}/{record_id}")
                assert refused.status_code == 409
                detail = refused.json()["detail"]
                assert (detail["code"], detail["usages"]) == ("record_in_use", ["devis"])

                assert (await http.post(f"{path}/{record_id}/archive")).status_code == 200
                active = await http.get(path, params={"archived": False})
                assert active.json() == [] and active.headers["x-total-count"] == "0"
                assert len((await http.get(path, params={"archived": True})).json()) == 1
                # Sans filtre, son nom reste lisible sur les documents.
                assert len((await http.get(path)).json()) == 1

                assert (await http.post(f"{path}/{record_id}/unarchive")).status_code == 200
                assert len((await http.get(path, params={"archived": False})).json()) == 1
    _run(scenario())


def test_archiver_vaut_pour_tous_les_etablissements():
    async def scenario():
        async with _shop() as (c, http):
            await _copies(c, Product, c.product_id)
            await http.post(f"/catalogue/products/{c.product_id}/archive")
            rows = await c.s.execute(select(Product.status).execution_options(**ALL))
            assert set(rows.scalars()) == {"archived"}
            scan = (await http.get("/catalogue/products/lookup", params={"code": "CIM"})).json()
            assert scan["found"] is False and scan["disabled"] is True
    _run(scenario())


def test_stock_et_comptabilite_bloquent():
    async def scenario():
        async with _shop() as (c, http):
            level = (await c.s.execute(select(StockLevel))).scalars().one()
            level.quantity_on_hand = 4
            partner = await c.s.get(Partner, c.partner_id)
            partner.customer_account = "4111001"
            entry = JournalEntry(
                company_id=c.company_id, reference="ECR-1", journal_code="OD",
                entry_date=date(2027, 1, 2),
            )
            c.s.add(entry)
            await c.s.flush()
            c.s.add(JournalEntryLine(
                company_id=c.company_id, entry_id=entry.id, account_code="4111001",
                debit=10, credit=0,
            ))
            await c.s.commit()
            product = await http.delete(f"/catalogue/products/{c.product_id}")
            assert product.json()["detail"]["usages"] == ["stock"]
            refused = await http.delete(f"/crm/partners/{c.partner_id}")
            assert refused.json()["detail"]["usages"] == ["écritures comptables"]
    _run(scenario())


def test_un_simple_reglage_ne_bloque_pas():
    async def scenario():
        async with _shop() as (c, http):
            product = await c.s.get(Product, c.product_id)
            product.primary_supplier_id = c.partner_id
            await c.s.commit()
            assert (await http.delete(f"/crm/partners/{c.partner_id}")).status_code == 204
            await c.s.refresh(product)
            assert product.primary_supplier_id is None
    _run(scenario())


def test_un_autre_compte_ne_touche_pas_au_groupe(monkeypatch):
    async def permissions(*_):
        return ["product:delete", "partner:delete"]

    monkeypatch.setattr(
        "app.core.dependencies.permissions.get_user_permissions", permissions
    )

    async def scenario():
        async with _shop(superuser=False) as (c, http):
            for path in (
                f"/catalogue/products/{c.product_id}", f"/crm/partners/{c.partner_id}"
            ):
                for answer in (await http.delete(path), await http.post(f"{path}/archive")):
                    assert answer.status_code == 409
                    assert answer.json()["detail"]["code"] == "socle_readonly"
    _run(scenario())


def test_chaque_lien_vers_une_fiche_est_declare():
    """Un nouveau lien bloque la suppression ; il lui faut aussi un libellé."""
    links = {
        target: {
            f"{table.name}.{column.name}"
            for table in Base.metadata.tables.values()
            for column in table.columns
            if any(key.column.table.name == target for key in column.foreign_keys)
        }
        for target in OWNED
    }
    for target, owned in OWNED.items():
        assert owned <= links[target], "lien déclaré mais absent du schéma"
        used = (links[target] - owned) | set(LOOSE_LINKS[target])
        assert {link.split(".")[0] for link in used} <= set(LABELS)
