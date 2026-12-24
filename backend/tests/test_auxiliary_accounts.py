"""Comptes auxiliaires des clients et des fournisseurs."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import select

from app.core.models.company import Agency
from app.core.services.copy_on_write import ensure_local_copy
from app.core.tenant import set_current_agency, set_current_company
from app.modules.accounting.services.financial_service import FinancialService
from app.modules.crm.models.partner import Partner
from app.modules.crm.schemas import PartnerCreate, PartnerUpdate
from app.modules.crm.services.auxiliary_account_service import AuxiliaryAccountService
from app.modules.crm.services.crm_service import CrmService
from app.modules.crm.services.import_service import CrmImportService
from app.modules.payments.schemas import PaymentCreate
from app.modules.payments.services.payment_service import PaymentService
from app.modules.purchases.schemas import SupplierCreate, SupplierUpdate
from app.modules.purchases.services.supplier_service import SupplierService
from tests.test_lots_1_2 import _ctx, _posted_invoice, _run


async def _client(c, name="Client A", **values):
    return await CrmService(c.s).create_partner(
        PartnerCreate(name=name, **values), company_id=c.company_id
    )


def test_numero_1_donne_4111001() -> None:
    async def scenario():
        async with _ctx() as c:
            service = AuxiliaryAccountService(c.s)
            proposal = await service.suggest(c.company_id, "customer")
            assert (proposal["root"], proposal["number"], proposal["account"]) == (
                "4111", 1, "4111001")
            first = await _client(c, customer_account="4111001")
            assert first.customer_account == "4111001"
            await _client(c, "Client B", customer_account="4111012")
            # Le numéro suit le plus grand, pas le nombre de clients.
            assert (await service.suggest(c.company_id, "customer"))["account"] == "4111013"
            assert (await service.suggest(c.company_id, "customer", "4112"))["account"] == "4112001"
            assert (await service.suggest(c.company_id, "supplier"))["account"] == "4011001"
    _run(scenario())


def test_longueur_fixe_quelle_que_soit_la_saisie() -> None:
    """Sans longueur fixe, 41111 (n° 1) et 411110 (n° 10) se confondraient."""
    async def scenario():
        async with _ctx() as c:
            short = await _client(c, customer_account="41111")
            tenth = await _client(c, "Client B", customer_account="411110")
            assert (short.customer_account, tenth.customer_account) == ("4111001", "4111010")
            with pytest.raises(ValueError, match="Client A"):
                await _client(c, "Client C", customer_account="4111001")
    _run(scenario())


def test_fin_de_serie_reprend_un_numero_libre() -> None:
    async def scenario():
        async with _ctx() as c:
            await _client(c, customer_account="4111001")
            await _client(c, "Client B", customer_account="4111999")
            proposal = await AuxiliaryAccountService(c.s).suggest(c.company_id, "customer")
            assert proposal["account"] == "4111002"
    _run(scenario())


def test_facultatif_et_effacable() -> None:
    async def scenario():
        async with _ctx() as c:
            partner_id = (await _client(c, customer_account="")).id
            service = CrmService(c.s)
            assert (await service.get_partner(partner_id)).customer_account is None
            updated = await service.update_partner(
                partner_id, PartnerUpdate(customer_account=" 4111 007 "))
            assert updated.customer_account == "4111007"
            # Une modification qui ne parle pas du compte n'y touche pas.
            updated = await service.update_partner(partner_id, PartnerUpdate(phone="07"))
            assert updated.customer_account == "4111007"
            updated = await service.update_partner(
                partner_id, PartnerUpdate(customer_account=None))
            assert updated.customer_account is None
    _run(scenario())


@pytest.mark.parametrize("account", ["4111", "411100", "4111000", "4011001", "5711", "4111A", "41111000"])
def test_compte_client_invalide(account: str) -> None:
    async def scenario():
        async with _ctx() as c:
            with pytest.raises(ValueError, match="(?i)compte"):
                await _client(c, customer_account=account)
            await c.s.rollback()
            names = (await c.s.execute(select(Partner.name))).scalars().all()
            assert "Client A" not in names
    _run(scenario())


def test_un_compte_n_appartient_qu_a_un_client() -> None:
    async def scenario():
        async with _ctx() as c:
            await _client(c, customer_account="4111001")
            with pytest.raises(ValueError, match="Client A"):
                await _client(c, "Client B", customer_account="4111001")
            # Une autre entreprise dispose de sa propre numérotation.
            from app.core.models.company import Company

            other = Company(name="Autre", code="AUTRE", currency_code="XOF")
            c.s.add(other)
            await c.s.commit()
            set_current_company(other.id)
            partner = await CrmService(c.s).create_partner(
                PartnerCreate(name="Voisin", customer_account="4111001"),
                company_id=other.id)
            assert partner.customer_account == "4111001"
    _run(scenario())


def test_le_role_commande_les_comptes_disponibles() -> None:
    async def scenario():
        async with _ctx() as c:
            with pytest.raises(ValueError, match="(?i)fournisseur"):
                await _client(c, role="client", supplier_account="4011001")
            both = await _client(
                c, "Mixte", role="both", customer_account="4111001",
                supplier_account="4011001")
            service = CrmService(c.s)
            for role in ("client", "supplier"):
                assert both.id in {p.id for p in await service.list_partners(role=role)}
                assert await service.count_partners(role=role) >= 1
            found = await service.list_partners(search="4011001")
            assert [p.id for p in found] == [both.id]
    _run(scenario())


def test_fiche_locale_et_fiche_commune_partagent_le_compte() -> None:
    async def scenario():
        async with _ctx() as c:
            shared = await _client(c)
            sites = [Agency(company_id=c.company_id, name=n, code=n) for n in ("S1", "S2")]
            c.s.add_all(sites)
            await c.s.commit()
            shared_id, site_ids = shared.id, [s.id for s in sites]
            copies = []
            for site_id in site_ids:
                copies.append((await ensure_local_copy(c.s, Partner, shared, site_id)).id)
            await c.s.commit()
            set_current_agency(site_ids[0])
            await CrmService(c.s).update_partner(
                copies[0], PartnerUpdate(customer_account="4111001"))
            set_current_agency(None)
            rows = (await c.s.execute(
                select(Partner.id, Partner.customer_account)
                .where(Partner.id.in_([shared_id, *copies])))).all()
            assert {account for _, account in rows} == {"4111001"} and len(rows) == 3
    _run(scenario())


def test_fournisseur_cree_et_modifie_depuis_les_achats() -> None:
    async def scenario():
        async with _ctx() as c:
            service = SupplierService(c.s)
            supplier = await service.create_supplier(
                SupplierCreate(name="CIMAF", supplier_account="4011001",
                               addresses=[{"city": "Abidjan"}]), c.company_id)
            assert supplier.supplier_account == "4011001"
            supplier = await service.update_supplier(supplier.id, SupplierUpdate(phone="01"))
            assert supplier.supplier_account == "4011001"
            supplier = await service.update_supplier(
                supplier.id,
                SupplierUpdate(supplier_account="4011009", addresses=[{"city": "Bouaké"}]))
            assert [a.city for a in supplier.addresses] == ["Bouaké"]
            assert supplier.supplier_account == "4011009"
    _run(scenario())


def test_import_avec_comptes_auxiliaires() -> None:
    async def scenario():
        async with _ctx() as c:
            result = await CrmImportService(c.s, c.company_id).import_partners([
                {"__line__": 2, "nom": "Un", "compte_client": "4111001"},
                {"__line__": 3, "nom": "Deux", "compte_client": "4111001"},
                {"__line__": 4, "nom": "Trois", "role": "fournisseur",
                 "compte_fournisseur": 4011001.0},
                {"__line__": 5, "nom": "Un", "telephone": "0707"},
            ])
            assert len(result["errors"]) == 1
            rows = dict((await c.s.execute(select(Partner.name, Partner.customer_account))).all())
            assert rows["Un"] == "4111001" and "Deux" not in rows
            trois = (await c.s.execute(
                select(Partner.supplier_account).where(Partner.name == "Trois"))).scalar_one()
            assert trois == "4011001"
    _run(scenario())


def test_grand_livre_auxiliaire_du_client() -> None:
    """Le grand livre porte le numéro du client et réunit toutes ses fiches."""
    async def scenario():
        async with _ctx() as c:
            await CrmService(c.s).update_partner(
                c.partner_id, PartnerUpdate(role="both", customer_account="4111001",
                                            supplier_account="4011001"))
            _, invoice_id = await _posted_invoice(c, date.today())
            site = Agency(company_id=c.company_id, name="S1", code="S1")
            c.s.add(site)
            await c.s.flush()
            partner = await c.s.get(Partner, c.partner_id)
            local = await ensure_local_copy(c.s, Partner, partner, site.id)
            await c.s.commit()
            await PaymentService(c.s).create_payment(PaymentCreate(
                partner_id=local.id, amount=18000))
            service = FinancialService(c.s)
            for partner_id in (c.partner_id, local.id):
                ledger = await service.partner_ledger(
                    c.company_id, partner_id, kind="customer")
                assert ledger["auxiliary_account"] == "4111001"
                assert ledger["closing_balance"] == 100000
            supplier = await service.partner_ledger(
                c.company_id, c.partner_id, kind="supplier")
            assert supplier["auxiliary_account"] == "4011001"
            assert supplier["lines"] == []
    _run(scenario())
