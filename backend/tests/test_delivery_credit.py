"""Solde exigé à la livraison, avec une exception plafonnée par client."""
from __future__ import annotations

import pytest
from tests.test_lots_1_2 import _ctx, _order, _run, _sale
from tests.test_superadmin_correction import _admin

from app.core.models.company import Agency
from app.core.services.copy_on_write import ensure_local_copy
from app.core.services.setting_service import SettingService, clear_cache
from app.core.tenant import set_current_agency
from app.modules.crm.models.partner import Partner
from app.modules.crm.services.credit_service import CreditLimitError, CreditService
from app.modules.delivery.models.delivery import DeliveryNote
from app.modules.delivery.services.delivery_service import DeliveryService
from app.modules.invoicing.services.invoice_service import InvoiceService
from app.modules.payments.schemas import PaymentCreate
from app.modules.payments.services.payment_service import PaymentService
from app.modules.sales.services.order_service import OrderService
from app.modules.sales.services.pos_service import PosService


@pytest.fixture(autouse=True)
def _fresh_settings():
    clear_cache()
    yield
    clear_cache()


async def _ready(c, qty, paid=0, **invoice_args):
    """Commande confirmée, facturée, payée en partie, prête à livrer."""
    order = await _order(c, qty)
    await OrderService(c.s).confirm_order(order.id)
    if paid:
        invoice = await InvoiceService(c.s).create_from_order(
            order.id, post=True, **invoice_args)
        await PaymentService(c.s).create_payment(PaymentCreate(
            partner_id=c.partner_id, invoice_id=invoice.id, amount=paid,
        ), plan_delivery=False)
    return await DeliveryService(c.s).create_from_order(order.id)


def test_vente_soldee_livree_sans_accord():
    async def scenario():
        async with _ctx(stock=1000) as c:
            # Au-delà de tout plafond, mais payée.
            note = await _ready(c, 500, paid=500000)
            done = await DeliveryService(c.s).update_status(note.id, "delivered")
            assert done.status == "delivered"
    _run(scenario())


def test_reste_du_sous_le_plafond_accord_requis():
    async def scenario():
        async with _ctx(stock=1000) as c:
            # Un acompte de 30 % : le reste, même non facturé, est dû.
            note = await _ready(
                c, 100, paid=30000, mode="down_payment_percent", value=30)
            note_id = note.id
            service = DeliveryService(c.s)
            # Expédier reste libre : le client peut payer au camion.
            await service.update_status(note_id, "in_progress")
            with pytest.raises(CreditLimitError, match="70 000") as refusal:
                await service.update_status(note_id, "delivered")
            assert refusal.value.can_override
            await c.s.rollback()
            done = await service.update_status(note_id, "delivered", credit_override=True)
            assert done.status == "delivered" and done.stock_consumed_at
            # La marchandise est déjà partie : terminer ne redemande rien.
            assert (await service.update_status(note_id, "completed")).status == "completed"
    _run(scenario())


def test_au_dela_du_plafond_personne_ne_livre():
    async def scenario():
        async with _ctx(stock=1000) as c:
            note = await _ready(c, 201)
            with pytest.raises(CreditLimitError, match="200 000") as refusal:
                await DeliveryService(c.s).update_status(
                    note.id, "delivered", credit_override=True)
            assert not refusal.value.can_override
    _run(scenario())


def test_le_plafond_est_un_parametre():
    async def scenario():
        async with _ctx(stock=1000) as c:
            note_id = (await _ready(c, 10)).id
            await SettingService(c.s).set(
                "delivery_credit_ceiling", 0, type="integer", company_id=c.company_id)
            with pytest.raises(CreditLimitError, match="doit être soldée"):
                await DeliveryService(c.s).update_status(
                    note_id, "delivered", credit_override=True)
    _run(scenario())


def test_dettes_du_client_reunies_dans_toutes_les_succursales():
    async def scenario():
        async with _ctx(stock=1000) as c:
            here = Agency(company_id=c.company_id, name="Ici", code="ICI", short_code="ICI")
            there = Agency(company_id=c.company_id, name="Là-bas", code="LBS", short_code="LBS")
            c.s.add_all([here, there])
            await c.s.commit()
            here_id, there_id = here.id, there.id
            service = DeliveryService(c.s)

            set_current_agency(here_id)
            first = await _ready(c, 150)
            await service.update_status(first.id, "delivered", credit_override=True)
            # Confirmée mais pas livrée : rien n'est parti, ce n'est pas un crédit.
            await _ready(c, 90)
            # Vente au comptoir laissée impayée.
            await PosService(c.s).create_pos_sale(_sale(c, 20, received=0), c.company_id, None)

            # L'autre succursale a sa propre fiche du même client.
            set_current_agency(there_id)
            shared = await c.s.get(Partner, c.partner_id)
            local = await ensure_local_copy(c.s, Partner, shared, there_id)
            await c.s.commit()
            assert await CreditService(c.s).delivered_unpaid(local.id) == 170000

            small, big = await _ready(c, 30), await _ready(c, 31)
            small_id, big_id = small.id, big.id
            credit = await CreditService(c.s).delivery_credit(small)
            assert (credit.due, credit.other_due) == (30000, 170000)
            with pytest.raises(CreditLimitError, match="170 000"):
                await service.update_status(big_id, "delivered", credit_override=True)
            await c.s.rollback()
            await service.update_status(small_id, "delivered", credit_override=True)
    _run(scenario())


def test_fiche_client_abaisse_le_plafond():
    async def scenario():
        async with _ctx(stock=1000, credit_limit=5000) as c:
            note = await _ready(c, 6)
            credit = await CreditService(c.s).delivery_credit(note)
            assert credit.ceiling == 5000 and not credit.can_override
    _run(scenario())


def test_marchandise_retournee_ne_compte_plus():
    async def scenario():
        async with _ctx(stock=1000) as c:
            note = await _ready(c, 50)
            service = DeliveryService(c.s)
            await service.update_status(note.id, "delivered", credit_override=True)
            assert await CreditService(c.s).delivered_unpaid(c.partner_id) == 50000
            await service.return_delivery(note.id)
            assert await CreditService(c.s).delivered_unpaid(c.partner_id) == 0
    _run(scenario())


@pytest.mark.parametrize("granted", [True, False])
def test_api_refus_code_puis_accord_du_responsable(granted, monkeypatch):
    from app.modules.delivery.api import deliveries

    async def permissions(*_args):
        rights = {"delivery:edit", "delivery:view"}
        return rights | {"order:credit_override"} if granted else rights

    monkeypatch.setattr(deliveries, "get_user_permissions", permissions)
    monkeypatch.setattr(
        "app.core.dependencies.permissions.get_user_permissions", permissions)

    async def scenario():
        async with _admin(superuser=False, stock=1000) as c:
            note_id = (await _ready(c, 10)).id
            url = f"/delivery/notes/{note_id}"
            credit = (await c.http.get(f"{url}/credit")).json()
            assert credit == {
                "due": 10000, "other_due": 0, "ceiling": 200000, "can_override": True}
            refused = await c.http.post(f"{url}/status", json={"status": "delivered"})
            assert refused.status_code == 409, refused.text
            assert "credit_limit" in refused.text and "10 000" in refused.text
            await c.s.rollback()
            done = await c.http.post(
                f"{url}/status", json={"status": "delivered", "credit_override": True})
            assert done.status_code == (200 if granted else 403), done.text
            note = await c.s.get(DeliveryNote, note_id, populate_existing=True)
            assert note.status == ("delivered" if granted else "pending")
    _run(scenario())
