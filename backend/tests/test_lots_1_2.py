"""Non-régression des lots 1 et 2 du diagnostic (argent, stock, cloisonnement).

La session reproduit celle de la production (``autoflush=False``) : plusieurs
de ces défauts étaient invisibles avec une session de test plus permissive.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import date

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.main  # noqa: F401
from app.core.database import Base
from app.core.models.company import Company
from app.core.models.currency import Currency
from app.core.tenant import (
    reset_tenant_context,
    set_current_company,
)
from app.modules.accounting.models.journal_entry import JournalEntry, JournalEntryLine
from app.modules.catalogue.models.product import Product
from app.modules.crm.models.partner import Partner
from app.modules.delivery.models.delivery import DeliveryNote
from app.modules.delivery.services.delivery_service import DeliveryService
from app.modules.invoicing.models.invoice import Invoice
from app.modules.invoicing.services.invoice_service import InvoiceService
from app.modules.payments.models.payment import Payment
from app.modules.payments.schemas import PaymentCreate
from app.modules.payments.services.payment_service import PaymentService
from app.modules.reporting.services.analytics import AnalyticsService
from app.modules.sales.models.order import SalesOrder
from app.modules.sales.schemas import (
    CutBase,
    OrderLineCreate,
    PosSaleCreate,
    PosSessionClose,
    QuoteCreate,
    QuoteLineCreate,
    SalesOrderCreate,
)
from app.modules.sales.services.order_service import OrderService
from app.modules.sales.services.pos_service import PosService
from app.modules.sales.services.pos_session_service import PosSessionService
from app.modules.sales.services.quote_service import QuoteService
from app.modules.stock.models.inventory import (
    StockLevel,
    StockMovement,
    StockReservation,
    Warehouse,
)
from app.modules.stock.services.stock_service import StockService
from app.shared.query import count_query


class Ctx:
    """Entreprise, client, dépôt et produit prêts à l'emploi."""


@asynccontextmanager
async def _ctx(stock: float = 100, credit_limit: float | None = None):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as s:
            c = Ctx()
            c.s = s
            s.add(Currency(code="XOF", name="Franc CFA", symbol="F", decimal_places=0))
            await s.flush()
            company = Company(name="GEA", code="GEA", currency_code="XOF")
            s.add(company)
            await s.flush()
            c.company_id = company.id
            set_current_company(company.id)
            partner = Partner(
                company_id=company.id, name="Client", role="client",
                entity_type="entreprise", credit_limit=credit_limit,
            )
            warehouse = Warehouse(company_id=company.id, name="Dépôt", code="D1")
            product = Product(
                company_id=company.id, reference="CIM", name="Ciment",
                selling_price=1000, purchase_price=700,
            )
            s.add_all([partner, warehouse, product])
            await s.flush()
            s.add(StockLevel(
                company_id=company.id, warehouse_id=warehouse.id,
                product_id=product.id, quantity_on_hand=stock, quantity_reserved=0,
            ))
            await s.commit()
            c.partner_id, c.warehouse_id, c.product_id = (
                partner.id, warehouse.id, product.id,
            )
            yield c
    finally:
        reset_tenant_context()
        await engine.dispose()


def _run(coro) -> None:
    asyncio.run(coro)


async def _level(c) -> StockLevel:
    return (await c.s.execute(
        select(StockLevel).where(StockLevel.product_id == c.product_id)
        .execution_options(populate_existing=True)
    )).scalars().one()


async def _quote(c, qty=100, price=1000, tax=18, shipping=0, discount=0):
    return await QuoteService(c.s).create_quote(QuoteCreate(
        partner_id=c.partner_id, tax_percent=tax, shipping_amount=shipping,
        discount_amount=discount,
        lines=[QuoteLineCreate(product_id=c.product_id, quantity=qty, unit_price=price)],
    ))


async def _order(c, qty=30, price=1000):
    return await OrderService(c.s).create_order(SalesOrderCreate(
        partner_id=c.partner_id,
        lines=[OrderLineCreate(
            product_id=c.product_id, quantity_ordered=qty, unit_price=price)],
    ))


async def _balances(c) -> dict[str, float]:
    rows = (await c.s.execute(
        select(JournalEntryLine.account_code,
               func.sum(JournalEntryLine.debit - JournalEntryLine.credit))
        .group_by(JournalEntryLine.account_code)
    )).all()
    return {code: round(float(value), 2) for code, value in rows}


# ------------------------------------------------------------------ #
# 1.1 Caisse
# ------------------------------------------------------------------ #
def _sale(c, qty=2, method="cash", received=None):
    return PosSaleCreate(
        partner_id=c.partner_id, method=method,
        amount=qty * 1000 if received is None else received,
        lines=[OrderLineCreate(
            product_id=c.product_id, quantity_ordered=qty, unit_price=1000)],
    )


def test_caisse_vente_et_cloture_especes_seules() -> None:
    async def scenario():
        async with _ctx() as c:
            pos = PosService(c.s)
            cash = await pos.create_pos_sale(_sale(c, 2, received=5000), c.company_id, None)
            assert cash["change_amount"] == 3000
            await pos.create_pos_sale(_sale(c, 3, "mobile_money"), c.company_id, None)
            credit = await pos.create_pos_sale(_sale(c, 1, received=0), c.company_id, None)
            assert credit["amount_received"] == 0
            assert float((await _level(c)).quantity_on_hand) == 94

            sessions = PosSessionService(c.s)
            session_ = await sessions.get_active_session(c.company_id)
            await sessions.close_session(
                session_.id, None, PosSessionClose(closing_balance=2000))
            report = await sessions.get_close_report(session_.id)
            assert report.sales_count == 3
            assert report.sales_total == 6000
            assert report.cash_sales_total == 2000
            assert report.theoretical_balance == 2000
            assert report.variance == 0
    _run(scenario())


def test_caisse_refuse_le_stock_reserve() -> None:
    async def scenario():
        async with _ctx(stock=10) as c:
            order = await _order(c, 8)
            await OrderService(c.s).confirm_order(order.id)
            with pytest.raises(ValueError, match="réserv"):
                await PosService(c.s).create_pos_sale(_sale(c, 3), c.company_id, None)
            assert float((await _level(c)).quantity_on_hand) == 10
    _run(scenario())


def test_paiement_tardif_d_une_vente_comptoir_sans_livraison() -> None:
    async def scenario():
        async with _ctx() as c:
            sale = await PosService(c.s).create_pos_sale(
                _sale(c, 2, received=0), c.company_id, None)
            await PaymentService(c.s).create_payment(PaymentCreate(
                partner_id=c.partner_id, invoice_id=sale["invoice_id"], amount=2000))
            assert (await c.s.execute(select(DeliveryNote))).scalars().all() == []
    _run(scenario())


# ------------------------------------------------------------------ #
# 1.2 / 1.3 Acomptes, soldes et double facturation
# ------------------------------------------------------------------ #
@pytest.mark.parametrize("shipping,discount", [(0, 0), (5000, 0), (3333, 1777)])
def test_acomptes_et_solde_egalent_le_devis(shipping, discount) -> None:
    async def scenario():
        async with _ctx() as c:
            quote = await _quote(c, shipping=shipping, discount=discount)
            order = await QuoteService(c.s).confirm_quote(quote.id)
            service = InvoiceService(c.s)
            first = await service.create_from_order(
                order.id, mode="down_payment_percent", value=30, post=True)
            assert float(first.amount_total) == round(float(quote.amount_total) * 0.3, 2)
            second = await service.create_from_order(
                order.id, mode="down_payment_fixed", value=10000, post=True)
            assert float(second.amount_total) == 10000
            final = await service.create_from_order(order.id, post=True)
            invoices = [first, second, final]
            assert sum(float(i.amount_total) for i in invoices) == pytest.approx(
                float(quote.amount_total), abs=0.01)
            assert sum(float(i.tax_amount) for i in invoices) == pytest.approx(
                float(quote.tax_amount), abs=0.02)
            for invoice in invoices:
                assert sum(float(line.subtotal) for line in invoice.lines) == (
                    pytest.approx(float(invoice.amount_untaxed), abs=0.001))
    _run(scenario())


def test_devis_118000_facture_118000() -> None:
    async def scenario():
        async with _ctx() as c:
            quote = await _quote(c)
            order = await QuoteService(c.s).confirm_quote(quote.id)
            service = InvoiceService(c.s)
            deposit = await service.create_from_order(
                order.id, mode="down_payment_percent", value=30, post=True)
            assert float(deposit.amount_total) == 35400
            assert float(deposit.tax_amount) == pytest.approx(5400, abs=0.01)
            paid = await PaymentService(c.s).create_payment(PaymentCreate(
                partner_id=c.partner_id, invoice_id=deposit.id, amount=35400))
            assert paid.status == "paid"
            assert (await c.s.get(Invoice, deposit.id)).status == "paid"
            balance = await service.create_from_order(order.id, post=True)
            assert float(balance.amount_total) == 82600
    _run(scenario())


def test_deuxieme_facture_complete_refusee_a_la_validation() -> None:
    async def scenario():
        async with _ctx() as c:
            quote = await _quote(c)
            order = await QuoteService(c.s).confirm_quote(quote.id)
            service = InvoiceService(c.s)
            one = await service.create_from_order(order.id)
            two = await service.create_from_order(order.id)
            one_id, two_id = one.id, two.id
            await service.post_invoice(one_id)
            with pytest.raises(ValueError, match="reste à facturer"):
                await service.post_invoice(two_id)
            assert (await c.s.get(
                Invoice, two_id, populate_existing=True)).status == "draft"
    _run(scenario())


# ------------------------------------------------------------------ #
# 1.4 Bon de livraison
# ------------------------------------------------------------------ #
def test_acompte_paye_cree_un_bl_avec_les_produits() -> None:
    async def scenario():
        async with _ctx() as c:
            quote = await _quote(c, qty=30)
            order = await QuoteService(c.s).confirm_quote(quote.id)
            invoice = await InvoiceService(c.s).create_from_order(
                order.id, mode="down_payment_percent", value=30, post=True)
            await PaymentService(c.s).create_payment(PaymentCreate(
                partner_id=c.partner_id, invoice_id=invoice.id,
                amount=float(invoice.amount_total)))
            delivery = (await DeliveryService(c.s).list_deliveries())[0]
            assert [(line.product_id, float(line.quantity), line.order_line_id)
                    for line in delivery.lines] == [
                (c.product_id, 30, order.lines[0].id)]
            service = DeliveryService(c.s)
            await service.update_status(delivery.id, "delivered")
            level = await _level(c)
            assert (float(level.quantity_on_hand), float(level.quantity_reserved)) == (70, 0)
    _run(scenario())


# ------------------------------------------------------------------ #
# 1.5 Doubles validations
# ------------------------------------------------------------------ #
def test_double_confirmation_refusee() -> None:
    async def scenario():
        async with _ctx() as c:
            order = await _order(c, 30)
            await OrderService(c.s).confirm_order(order.id)
            with pytest.raises(ValueError, match="brouillon"):
                await OrderService(c.s).confirm_order(order.id)
            assert float((await _level(c)).quantity_reserved) == 30
    _run(scenario())


async def _receptions(c, *quantities):
    from app.modules.purchases.models import PurchaseOrder, PurchaseOrderLine
    from app.modules.purchases.schemas import (
        PurchaseReceptionCreate,
        PurchaseReceptionLineCreate,
    )
    from app.modules.purchases.services.reception_service import ReceptionService

    order = PurchaseOrder(
        number="BC-1", supplier_id=c.partner_id, status="confirmed",
        company_id=c.company_id, order_date=date.today(),
    )
    order.lines.append(PurchaseOrderLine(
        product_id=c.product_id, description="Ciment", quantity=10,
        unit_price=700, company_id=c.company_id))
    c.s.add(order)
    await c.s.commit()
    line_id = order.lines[0].id
    service = ReceptionService(c.s)
    receptions = []
    for quantity in quantities:
        receptions.append(await service.create_reception(PurchaseReceptionCreate(
            order_id=order.id, warehouse_id=c.warehouse_id,
            reception_date=date.today(),
            lines=[PurchaseReceptionLineCreate(
                order_line_id=line_id, product_id=c.product_id, quantity=quantity)],
        ), c.company_id, None))
    return service, receptions


def test_double_reception_refusee() -> None:
    async def scenario():
        async with _ctx(stock=0) as c:
            service, (one, two) = await _receptions(c, 10, 10)
            one_id, two_id = one.id, two.id
            await service.validate(one_id)
            with pytest.raises(ValueError, match="reste"):
                await service.validate(two_id)
            with pytest.raises(ValueError, match="brouillon"):
                await service.validate(one_id)
            assert float((await _level(c)).quantity_on_hand) == 10
    _run(scenario())


def test_reception_interrompue_ne_laisse_aucune_trace(monkeypatch) -> None:
    async def scenario():
        async with _ctx(stock=0) as c:
            service, (one,) = await _receptions(c, 10)
            from app.modules.purchases.services import order_service

            async def boom(*_args, **_kwargs):
                raise RuntimeError("panne")

            monkeypatch.setattr(
                order_service.OrderService, "refresh_receipt_status", boom)
            with pytest.raises(RuntimeError):
                await service.validate(one.id)
            await c.s.rollback()
            assert float((await _level(c)).quantity_on_hand) == 0
            assert (await c.s.execute(select(StockMovement))).scalars().all() == []
    _run(scenario())


# ------------------------------------------------------------------ #
# 2.1 Devis → commande confirmée, crédit
# ------------------------------------------------------------------ #
def test_validation_du_devis_reserve_le_stock_et_retour_brouillon_libere() -> None:
    async def scenario():
        async with _ctx(stock=20) as c:
            quote = await _quote(c, qty=30)
            service = QuoteService(c.s)
            order = await service.confirm_quote(quote.id)
            assert order.status == "confirmed"
            assert float(order.lines[0].quantity_reserved) == 20
            assert float(order.lines[0].quantity_to_purchase) == 10
            again = await service.confirm_quote(quote.id)
            assert again.id == order.id
            assert float((await _level(c)).quantity_reserved) == 20
            await service.back_to_draft(quote.id)
            assert float((await _level(c)).quantity_reserved) == 0
            assert (await c.s.execute(select(SalesOrder))).scalars().all() == []
    _run(scenario())


def test_plafond_de_credit_sur_devis_et_derogation() -> None:
    async def scenario():
        async with _ctx(credit_limit=1000) as c:
            quote_id = (await _quote(c)).id
            service = QuoteService(c.s)
            with pytest.raises(ValueError, match="Plafond"):
                await service.confirm_quote(quote_id)
            assert (await c.s.execute(select(SalesOrder))).scalars().all() == []
            assert (await service.get_quote(quote_id)).status == "draft"
            assert float((await _level(c)).quantity_reserved) == 0
            order = await service.confirm_quote(quote_id, credit_override=True)
            assert order.status == "confirmed"
    _run(scenario())


def test_encours_client_deduit_les_paiements() -> None:
    async def scenario():
        from app.modules.crm.services.credit_service import CreditService

        async with _ctx(credit_limit=200000) as c:
            quote = await _quote(c)
            order = await QuoteService(c.s).confirm_quote(quote.id)
            credit = CreditService(c.s)
            assert await credit.outstanding(c.partner_id) == 118000
            invoice = await InvoiceService(c.s).create_from_order(order.id, post=True)
            await PaymentService(c.s).create_payment(PaymentCreate(
                partner_id=c.partner_id, invoice_id=invoice.id, amount=118000))
            assert await credit.outstanding(c.partner_id) == 0
    _run(scenario())


# ------------------------------------------------------------------ #
# 2.2 Stock réservé
# ------------------------------------------------------------------ #
def test_liberation_limitee_au_produit_demande() -> None:
    async def scenario():
        async with _ctx() as c:
            other = Product(company_id=c.company_id, reference="FER", name="Fer")
            c.s.add(other)
            await c.s.flush()
            c.s.add(StockLevel(company_id=c.company_id, warehouse_id=c.warehouse_id,
                               product_id=other.id, quantity_on_hand=50))
            await c.s.commit()
            stock = StockService(c.s)
            await stock.reserve_across_warehouses(c.product_id, 10, order_id=7)
            await stock.reserve_across_warehouses(other.id, 5, order_id=7)
            assert await stock.release(other.id, 5, order_id=7) == 5
            assert float((await _level(c)).quantity_reserved) == 10
            active = (await c.s.execute(select(StockReservation).where(
                StockReservation.status == "active"))).scalars().all()
            assert [float(r.quantity) for r in active] == [10]
    _run(scenario())


def test_sortie_et_transfert_protegent_le_reserve() -> None:
    async def scenario():
        async with _ctx(stock=10) as c:
            target = Warehouse(company_id=c.company_id, name="B", code="B")
            c.s.add(target)
            await c.s.commit()
            stock = StockService(c.s)
            await stock.reserve_across_warehouses(c.product_id, 8, order_id=1)
            for kind, extra in (("outbound", {}),
                                ("transfer", {"target_warehouse_id": target.id})):
                with pytest.raises(ValueError, match="réserv"):
                    await stock.record_movement(
                        kind, c.warehouse_id, c.product_id, 3, **extra)
                await c.s.rollback()
            movement = await stock.record_movement(
                "outbound", c.warehouse_id, c.product_id, 2)
            assert movement.id
    _run(scenario())


def test_livraison_ne_prend_pas_la_reserve_d_un_autre_client() -> None:
    async def scenario():
        async with _ctx(stock=10) as c:
            orders = OrderService(c.s)
            first, second = await _order(c, 8), await _order(c, 5)
            await orders.confirm_order(first.id)
            await orders.confirm_order(second.id)
            deliveries = DeliveryService(c.s)
            late = await deliveries.create_from_order(second.id)
            with pytest.raises(ValueError, match="Stock insuffisant"):
                await deliveries.update_status(late.id, "delivered")
            level = await _level(c)
            assert (float(level.quantity_on_hand), float(level.quantity_reserved)) == (10, 10)
    _run(scenario())


def test_produit_au_metre_reserve_la_longueur() -> None:
    async def scenario():
        async with _ctx() as c:
            product = await c.s.get(Product, c.product_id)
            product.sell_by_length, product.sale_mode = True, "length"
            await c.s.commit()
            order = await OrderService(c.s).create_order(SalesOrderCreate(
                partner_id=c.partner_id,
                lines=[OrderLineCreate(
                    product_id=c.product_id, quantity_ordered=2, unit_price=1000,
                    sell_by_length=True, cuts=[CutBase(quantity=2, length=5)])],
            ))
            await OrderService(c.s).confirm_order(order.id)
            assert float((await _level(c)).quantity_reserved) == 10
            delivery = await DeliveryService(c.s).create_from_order(order.id)
            await DeliveryService(c.s).update_status(delivery.id, "delivered")
            level = await _level(c)
            assert (float(level.quantity_on_hand), float(level.quantity_reserved)) == (90, 0)
            await DeliveryService(c.s).return_delivery(delivery.id)
            assert float((await _level(c)).quantity_on_hand) == 100
    _run(scenario())


# ------------------------------------------------------------------ #
# 2.3 Saisies invalides
# ------------------------------------------------------------------ #
@pytest.mark.parametrize("payload", [
    {"quantity": -1}, {"quantity": 0}, {"discount_percent": 150},
    {"discount_percent": -5}, {"unit_price": -10},
])
def test_lignes_de_devis_invalides_refusees(payload) -> None:
    with pytest.raises(ValidationError):
        QuoteLineCreate(**payload)
    mapped = {("quantity_ordered" if k == "quantity" else k): v for k, v in payload.items()}
    with pytest.raises(ValidationError):
        OrderLineCreate(**mapped)


# ------------------------------------------------------------------ #
# 2.5 Compteurs cloisonnés
# ------------------------------------------------------------------ #
def test_compteurs_bornes_a_l_entreprise() -> None:
    async def scenario():
        async with _ctx() as c:
            other = Company(name="AUTRE", code="AUT", currency_code="XOF")
            c.s.add(other)
            await c.s.flush()
            c.s.add(Partner(company_id=other.id, name="Etranger", role="client"))
            await c.s.commit()
            star = await c.s.scalar(select(func.count()).select_from(Partner))
            paged = await c.s.scalar(count_query(select(Partner.id)))
            assert (star, paged) == (1, 1)
            everything = await c.s.scalar(
                select(func.count()).select_from(Partner)
                .execution_options(include_all_tenants=True))
            assert everything == 2
    _run(scenario())


# ------------------------------------------------------------------ #
# 2.6 / 2.7 Créances, encaissé, contre-passation
# ------------------------------------------------------------------ #
def test_creances_identiques_partout() -> None:
    async def scenario():
        from app.modules.accounting.services.financial_service import FinancialService

        async with _ctx(stock=200) as c:
            quote = await _quote(c)
            order = await QuoteService(c.s).confirm_quote(quote.id)
            invoices = InvoiceService(c.s)
            invoice = await invoices.create_from_order(order.id, post=True)
            payments = PaymentService(c.s)
            await payments.create_payment(PaymentCreate(
                partner_id=c.partner_id, invoice_id=invoice.id, amount=18000))
            draft = await payments.create_payment(PaymentCreate(
                partner_id=c.partner_id, invoice_id=invoice.id, amount=50000))
            await payments.back_to_draft(draft.id)
            # Acompte libre sans facture : encaissé, mais ne réduit aucune facture.
            await payments.create_payment(PaymentCreate(
                partner_id=c.partner_id, amount=7000))
            await PosService(c.s).create_pos_sale(
                _sale(c, 4, received=0), c.company_id, None)

            kpis = await AnalyticsService(c.s).kpis()
            aged = await FinancialService(c.s).aged_balance(c.company_id)
            assert kpis["outstanding"] == 104000
            assert (await invoices.summary())["total_due"] == 104000
            assert aged["total_due"] == 104000
            assert kpis["total_collected"] == 25000
    _run(scenario())


def test_annulation_de_facture_par_contre_passation() -> None:
    async def scenario():
        async with _ctx() as c:
            quote = await _quote(c)
            order = await QuoteService(c.s).confirm_quote(quote.id)
            service = InvoiceService(c.s)
            invoice = await service.create_from_order(order.id, post=True)

            await service.reset_to_draft(invoice.id)
            entries = (await c.s.execute(select(JournalEntry))).scalars().all()
            assert len(entries) == 2
            assert all(value == 0 for value in (await _balances(c)).values())
            with pytest.raises(ValueError, match="Annulez"):
                await service.delete_invoice(invoice.id)

            await service.post_invoice(invoice.id)
            assert len((await c.s.execute(select(JournalEntry))).scalars().all()) == 3
            assert max((await _balances(c)).values()) == 118000

            await service.cancel(invoice.id)
            assert len((await c.s.execute(select(JournalEntry))).scalars().all()) == 4
            assert all(value == 0 for value in (await _balances(c)).values())
    _run(scenario())


def test_paiement_remis_en_brouillon_contre_passe_puis_reconfirme() -> None:
    async def scenario():
        async with _ctx() as c:
            service = PaymentService(c.s)
            payment = await service.create_payment(PaymentCreate(
                partner_id=c.partner_id, amount=5000))
            await service.back_to_draft(payment.id)
            assert all(value == 0 for value in (await _balances(c)).values())
            await service.confirm(payment.id)
            assert len((await c.s.execute(select(JournalEntry))).scalars().all()) == 3
            await service.back_to_draft(payment.id)
            await service.delete_payment(payment.id)
            assert (await c.s.execute(select(Payment))).scalars().all() == []
            assert len((await c.s.execute(select(JournalEntry))).scalars().all()) == 4
            assert all(value == 0 for value in (await _balances(c)).values())
    _run(scenario())


def test_plafond_pose_sur_la_fiche_locale_du_client() -> None:
    """Modifier un client partagé crée une fiche locale : un seul et même client.

    Le plafond saisi depuis l'établissement s'applique aussi aux devis portés
    par la fiche commune, et l'encours réunit les deux fiches.
    """
    async def scenario() -> None:
        from app.core.models.company import Agency
        from app.core.services.copy_on_write import ensure_local_copy
        from app.core.tenant import get_current_agency, set_current_agency

        async with _ctx() as c:
            before = get_current_agency()
            agency = Agency(company_id=c.company_id, name="Site", code="SITE")
            c.s.add(agency)
            await c.s.commit()
            agency_id = agency.id
            shared = await c.s.get(Partner, c.partner_id)
            quote_id = (await _quote(c, 1)).id
            set_current_agency(agency_id)
            try:
                local = await ensure_local_copy(c.s, Partner, shared, agency_id)
                local.credit_limit = 1
                await c.s.commit()
                service = QuoteService(c.s)
                with pytest.raises(ValueError, match="(?i)plafond"):
                    await service.confirm_quote(quote_id)
                order = await service.confirm_quote(quote_id, credit_override=True)
                from app.modules.crm.services.credit_service import CreditService

                assert await CreditService(c.s).outstanding(local.id) == float(
                    order.amount_total
                )
            finally:
                set_current_agency(before)

    _run(scenario())


# ------------------------------------------------------------------ #
# AUDCIF, articles 16, 20 et 22 — correction des écritures
# ------------------------------------------------------------------ #
async def _posted_invoice(c, invoice_date):
    quote = await _quote(c)
    order = await QuoteService(c.s).confirm_quote(quote.id)
    service = InvoiceService(c.s)
    invoice = await service.create_from_order(order.id)
    invoice.invoice_date = invoice_date
    await c.s.commit()
    await service.post_invoice(invoice.id)
    return service, invoice.id


async def _entries(c) -> list[JournalEntry]:
    return list((await c.s.execute(
        select(JournalEntry).order_by(JournalEntry.id))).scalars())


def test_correction_par_inscription_en_negatif() -> None:
    """Art. 20 : mêmes comptes, mêmes colonnes, montants négatifs."""
    async def scenario():
        from datetime import date, timedelta

        async with _ctx() as c:
            past = date.today() - timedelta(days=40)
            service, invoice_id = await _posted_invoice(c, past)
            await service.reset_to_draft(invoice_id)
            origin, negative = await _entries(c)
            assert [(l.account_code, -l.debit, -l.credit) for l in origin.lines] == [
                (l.account_code, l.debit, l.credit) for l in negative.lines]
            assert negative.total_debit == -origin.total_debit
            # Art. 16 et 22-3° : date de la correction, pas d'insertion dans le passé ;
            # la date d'origine reste mentionnée.
            assert negative.entry_date == date.today()
            assert origin.reference in negative.description
            assert past.strftime("%d/%m/%Y") in negative.description

            # L'enregistrement exact suit la correction : le mois d'origine
            # ne compte pas la vente deux fois.
            await service.post_invoice(invoice_id)
            exact = (await _entries(c))[-1]
            assert exact.entry_date == date.today()
            assert past.strftime("%d/%m/%Y") in exact.description
            assert max((await _balances(c)).values()) == 118000
    _run(scenario())


def test_correction_datee_dans_une_periode_ouverte() -> None:
    """Art. 22-4° : période close → premier jour de la période non close."""
    async def scenario():
        from datetime import date, timedelta

        from app.modules.accounting.models.fiscal_year import FiscalYear

        async with _ctx() as c:
            service, invoice_id = await _posted_invoice(c, date.today())
            end = date.today() + timedelta(days=5)
            c.s.add(FiscalYear(
                company_id=c.company_id, name="Clos", status="closed",
                start_date=date.today() - timedelta(days=300), end_date=end))
            await c.s.commit()
            await service.cancel(invoice_id)
            assert (await _entries(c))[-1].entry_date == end + timedelta(days=1)
    _run(scenario())


def test_reouverture_d_exercice_sans_suppression() -> None:
    """Art. 22-2° : les écritures de clôture sont annulées, jamais supprimées."""
    async def scenario():
        from datetime import date

        from app.modules.accounting.models.fiscal_year import FiscalYear
        from app.modules.accounting.services.ohada import OHADAService

        async with _ctx() as c:
            today = date.today()
            await _posted_invoice(c, today)
            year = FiscalYear(
                company_id=c.company_id, name="N", status="open",
                start_date=date(today.year, 1, 1), end_date=date(today.year, 12, 31))
            c.s.add(year)
            await c.s.commit()
            year_id = year.id
            before = await _balances(c)
            ohada = OHADAService(c.s)
            await ohada.close_fiscal_year(c.company_id, year_id)
            closed = {e.id for e in await _entries(c)}
            assert len(closed) > 1
            await ohada.reopen_fiscal_year(c.company_id, year_id)
            assert closed <= {e.id for e in await _entries(c)}
            after = {k: v for k, v in (await _balances(c)).items() if v}
            assert after == {k: v for k, v in before.items() if v}
            # Une nouvelle clôture reste possible.
            await ohada.close_fiscal_year(c.company_id, year_id)
            assert len(await _entries(c)) > len(closed)
    _run(scenario())
