"""Étape 1 du mode sans internet : codes, numéros, entrepôts par succursale."""
from __future__ import annotations

from datetime import date
from itertools import islice

import pytest
from sqlalchemy import select
from tests.test_lots_1_2 import _ctx, _order, _run, _sale
from tests.test_superadmin_correction import _admin

from app.core.models.company import Agency
from app.core.models.user import User
from app.core.models.user_code import UserCode
from app.core.offline import set_offline
from app.core.services.sequence_service import SequenceService
from app.core.services.setting_service import SettingService, clear_cache
from app.core.services.user_code_service import assign_user_code, candidate_codes
from app.core.tenant import set_current_actor, set_current_agency
from app.modules.delivery.services.delivery_service import DeliveryService
from app.modules.sales.services.order_service import OrderService
from app.modules.sales.services.pos_service import PosService
from app.modules.stock.models.inventory import StockLevel, StockMovement, Warehouse

MMAA = date.today().strftime("%m%y")


@pytest.fixture(autouse=True)
def _clean():
    clear_cache()
    yield
    set_offline(False)
    clear_cache()


async def _user(c, first, last):
    user = User(
        email=f"{first}.{last}@example.com".lower(), first_name=first, last_name=last,
        password_hash="x", company_id=c.company_id,
    )
    c.s.add(user)
    await c.s.flush()
    return user


async def _site(c, name="Azaguié", code="AZG"):
    agency = Agency(company_id=c.company_id, name=name, code=code, short_code=code)
    c.s.add(agency)
    await c.s.commit()
    set_current_agency(agency.id)
    return agency.id


# ------------------------------------------------------------------ #
# Code utilisateur
# ------------------------------------------------------------------ #
def test_codes_proposes():
    assert list(islice(candidate_codes("Jean", "Kouassi"), 4)) == ["JK", "J2", "J3", "J4"]
    assert next(candidate_codes("Éric", "Ñgoran")) == "EN"
    assert next(candidate_codes("", "")) == "U2"
    everything = list(candidate_codes("Jean", "Kouassi"))
    assert len(set(everything)) == 26 * 36
    assert all(code[0].isalpha() for code in everything)


def test_code_unique_et_jamais_reutilise():
    async def scenario():
        async with _ctx() as c:
            jean, julie = await _user(c, "Jean", "Kouassi"), await _user(c, "Julie", "Konan")
            assert await assign_user_code(c.s, jean) == "JK"
            assert await assign_user_code(c.s, julie) == "J2"
            assert await assign_user_code(c.s, jean) == "JK"
            # Changer de code ne libère pas l'ancien, sauf pour son propriétaire.
            assert await assign_user_code(c.s, jean, "k7") == "K7"
            with pytest.raises(ValueError, match="jamais"):
                await assign_user_code(c.s, julie, "JK")
            assert await assign_user_code(c.s, jean, "JK") == "JK"
            for wrong in ("7K", "J", "J-", "JKL"):
                with pytest.raises(ValueError, match="deux caractères"):
                    await assign_user_code(c.s, julie, wrong)
            codes = (await c.s.execute(select(UserCode.code))).scalars().all()
            assert sorted(codes) == ["J2", "JK", "K7"]
    _run(scenario())


def test_code_donne_a_la_creation_et_change_dans_la_console():
    from types import SimpleNamespace

    from app.core.schemas.user import UserCreate
    from app.core.services.admin_user_service import AdminUserInvalid, AdminUserService

    async def scenario():
        async with _ctx() as c:
            actor = SimpleNamespace(
                id=None, company_id=c.company_id, is_superuser=True, user_roles=[])
            console = AdminUserService(c.s, actor)
            made = [
                await console.create(UserCreate(
                    email=f"{first}@example.com", first_name=first, last_name="Kouassi",
                    company_id=c.company_id,
                ))
                for first in ("Jean", "Julie")
            ]
            assert [user.short_code for user in made] == ["JK", "J2"]
            changed = await console.update_identity(made[1].id, short_code="kj")
            assert changed.short_code == "KJ"
            # Une identité enregistrée sans toucher au code le garde.
            assert (await console.update_identity(
                made[1].id, last_name="Konan", short_code="KJ")).short_code == "KJ"
            with pytest.raises(AdminUserInvalid, match="jamais"):
                await console.update_identity(made[1].id, short_code="JK")
    _run(scenario())


# ------------------------------------------------------------------ #
# Numéros
# ------------------------------------------------------------------ #
def test_numeros_en_ligne_inchanges_et_hors_ligne_a_part():
    async def scenario():
        async with _ctx() as c:
            await _site(c)
            jean = await _user(c, "Jean", "Kouassi")
            set_current_actor(jean.id, "Jean")
            numbers = SequenceService(c.s)
            assert await numbers.next_value("quote") == "DEV-AZG-000001"
            assert await numbers.next_value("invoice") == "FAC-AZG-000001"
            set_offline(True)
            # L'aperçu ne consomme rien.
            assert await numbers.preview("quote") == f"DEV-AZG-000001-{MMAA}JK"
            assert await numbers.next_value("quote") == f"DEV-AZG-000001-{MMAA}JK"
            assert await numbers.next_value("quote") == f"DEV-AZG-000002-{MMAA}JK"
            assert await numbers.next_value("invoice") == f"INV-AZG-000001-{MMAA}"
            assert await numbers.next_value("delivery") == "BL-AZGH-000001"
            set_offline(False)
            # La série du serveur reprend là où elle en était.
            assert await numbers.next_value("quote") == "DEV-AZG-000002"
            assert await numbers.next_value("invoice") == "FAC-AZG-000002"
    _run(scenario())


def test_numero_hors_ligne_toujours_reconnaissable():
    async def scenario():
        async with _ctx() as c:
            await _site(c)
            set_offline(True)
            numbers = SequenceService(c.s)
            # Auteur inconnu (tâche du système) : le marqueur prend le relais.
            assert await numbers.next_value("quote") == f"DEV-AZGH-000001-{MMAA}"
            await SettingService(c.s).set("doc_numbering_offline", {
                "marker": "", "invoice": {"prefix": "fac"},
            }, type="json", company_id=c.company_id)
            # Même préfixe qu'en ligne et marqueur vidé : « H » reste.
            assert await numbers.next_value("invoice") == "FAC-AZGH-000001"
    _run(scenario())


def test_suffixe_avant_la_serie():
    async def scenario():
        async with _ctx() as c:
            await _site(c)
            jean = await _user(c, "Jean", "Kouassi")
            set_current_actor(jean.id, "Jean")
            await SettingService(c.s).set("doc_nomenclature", {"quote": {
                "prefix": "DEV-GEA", "padding": 6, "reset": "month",
                "suffix_type": "mmaa", "suffix_position": "before",
            }}, type="json", company_id=c.company_id)
            numbers = SequenceService(c.s)
            assert await numbers.next_value("quote") == f"DEV-GEA-AZG-{MMAA}-000001"
            set_offline(True)
            assert await numbers.next_value("quote") == f"DEV-GEA-AZG-{MMAA}JK-000001"
    _run(scenario())


# ------------------------------------------------------------------ #
# Entrepôts
# ------------------------------------------------------------------ #
async def _shop(c, agency_id, quantity):
    """Petit magasin de succursale qui suit aussi l'article."""
    shop = Warehouse(company_id=c.company_id, name="Magasin", agency_id=agency_id)
    c.s.add(shop)
    await c.s.flush()
    c.s.add(StockLevel(
        company_id=c.company_id, warehouse_id=shop.id, product_id=c.product_id,
        quantity_on_hand=quantity, quantity_reserved=0,
    ))
    await c.s.commit()
    return shop.id


async def _out(c):
    rows = await c.s.execute(
        select(StockMovement.warehouse_id, StockMovement.quantity)
        .where(StockMovement.movement_type == "outbound").order_by(StockMovement.id))
    return [(warehouse, float(quantity)) for warehouse, quantity in rows]


def test_la_livraison_prend_d_abord_dans_la_succursale():
    async def scenario():
        async with _ctx(stock=100) as c:
            depot = await c.s.scalar(select(Warehouse.id))
            site = await _site(c)
            shop = await _shop(c, site, 5)
            order = await _order(c, 8)
            await OrderService(c.s).confirm_order(order.id)
            note = await DeliveryService(c.s).create_from_order(order.id)
            await DeliveryService(c.s).update_status(note.id, "delivered", credit_override=True)
            assert await _out(c) == [(shop, 5), (depot, 3)]
    _run(scenario())


def test_la_caisse_prend_au_plus_proche_qui_a_tout():
    async def scenario():
        async with _ctx(stock=100) as c:
            depot = await c.s.scalar(select(Warehouse.id))
            site = await _site(c)
            shop = await _shop(c, site, 5)
            pos = PosService(c.s)
            await pos.create_pos_sale(_sale(c, 2), c.company_id, None)
            # Le petit magasin n'en a plus assez : le dépôt commun sert la vente.
            await pos.create_pos_sale(_sale(c, 4), c.company_id, None)
            assert await _out(c) == [(shop, 2), (depot, 4)]
    _run(scenario())


def test_succursale_sans_entrepot_vend_depuis_le_siege():
    async def scenario():
        async with _ctx(stock=100) as c:
            siege = await _site(c, "Siège", "SIE")
            depot = (await c.s.execute(select(Warehouse))).scalar_one()
            depot.agency_id = siege
            depot_id = depot.id
            await c.s.commit()
            await _site(c)
            await PosService(c.s).create_pos_sale(_sale(c, 2), c.company_id, None)
            assert await _out(c) == [(depot_id, 2)]
    _run(scenario())


def test_api_rattachement():
    async def scenario():
        async with _admin() as c:
            # Une création ne rattache jamais d'office à la succursale active.
            made = (await c.http.post("/stock/warehouses", json={"name": "Commun"})).json()
            assert made["agency_id"] is None
            url = f"/stock/warehouses/{made['id']}"
            there = c.there.id
            moved = (await c.http.patch(url, json={"agency_id": there})).json()
            assert (moved["agency_id"], moved["name"]) == (there, "Commun")
            assert moved["agency_name"] == "LABAS"
            renamed = (await c.http.patch(url, json={"name": "Dépôt 2"})).json()
            assert (renamed["agency_id"], renamed["name"]) == (there, "Dépôt 2")
            # Rattaché ailleurs, il reste visible d'ici.
            names = [w["name"] for w in (await c.http.get("/stock/warehouses")).json()]
            assert "Dépôt 2" in names
            assert (await c.http.patch(url, json={"agency_id": None})).json()["agency_id"] is None
            assert (await c.http.patch(url, json={"agency_id": 999})).status_code == 400
    _run(scenario())
