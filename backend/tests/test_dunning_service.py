"""Enregistrement des relances : une par palier et par jour."""
from __future__ import annotations

from datetime import date, timedelta

from app.modules.invoicing.models.invoice import Invoice
from app.modules.invoicing.services.dunning_service import DunningService
from tests.test_lots_1_2 import _ctx, _run


def test_relance_enregistree_puis_refusee_en_double() -> None:
    async def scenario():
        async with _ctx() as c:
            invoice = Invoice(
                company_id=c.company_id, partner_id=c.partner_id, reference="FAC-1",
                status="sent", amount_untaxed=1000, amount_total=1000,
                invoice_date=date.today() - timedelta(days=40),
                due_date=date.today() - timedelta(days=10),
            )
            c.s.add(invoice)
            await c.s.commit()
            service = DunningService(c.s)

            event = await service.record(invoice.id, 7, note="Appel")
            assert event is not None and event.company_id == c.company_id
            assert await service.record(invoice.id, 7) is None
            assert [e.note for e in await service.history(invoice.id)] == ["Appel"]
    _run(scenario())
