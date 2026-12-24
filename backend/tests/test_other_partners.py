"""Tiers ni clients ni fournisseurs : type libre et compte choisi au plan."""
from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import lazyload

from app.core.models.company import Agency
from app.modules.accounting.data import other_partner_roots
from app.modules.crm.models.partner import Partner
from app.modules.crm.schemas import PartnerCreate, PartnerUpdate
from app.modules.crm.services.auxiliary_account_service import AuxiliaryAccountService
from app.modules.crm.services.crm_service import CrmService
from app.modules.crm.services.export_service import CrmExportService
from app.modules.crm.services.import_service import CrmImportService
from tests.test_lots_1_2 import _ctx, _run


async def _other(c, name="Koffi", **values):
    values = {"role": "other", "other_type": "Associé", **values}
    return await CrmService(c.s).create_partner(
        PartnerCreate(name=name, **values), company_id=c.company_id)


@pytest.mark.parametrize("template", ["SYSCOHADA", "SYCEBNL"])
def test_comptes_proposes(template: str) -> None:
    codes = other_partner_roots(template)
    assert {code[0] for code in codes} <= set("12345")
    assert "4711" in codes
    # Un compte subdivisé, ou réservé aux clients et fournisseurs, est exclu.
    assert not {"42", "471", "411", "4111", "401", "4011"} & set(codes)
    assert not any(a != b and b.startswith(a) for a in codes for b in codes)


def test_creation_avec_type_et_compte() -> None:
    async def scenario():
        async with _ctx() as c:
            service = AuxiliaryAccountService(c.s)
            empty = await service.suggest(c.company_id, "other")
            assert (empty["root"], empty["account"]) == ("", None) and empty["roots"]
            assert (await service.suggest(c.company_id, "other", "4621"))["account"] == "4621001"
            partner = await _other(c, other_account="46211", other_type=" Associé ")
            assert (partner.other_type, partner.other_account) == ("Associé", "4621001")
            assert (await service.suggest(c.company_id, "other", "4621"))["number"] == 2
            with pytest.raises(ValueError, match="Koffi"):
                await _other(c, "Awa", other_account="4621001")
    _run(scenario())


@pytest.mark.parametrize("values", [
    {"other_type": "  "}, {"other_account": "4111001"}, {"other_account": "6011001"},
    {"other_account": "4621"}, {"customer_account": "4111001"},
])
def test_saisies_refusees(values: dict) -> None:
    async def scenario():
        async with _ctx() as c:
            with pytest.raises(ValueError):
                await _other(c, **values)
            await c.s.rollback()
            assert "Koffi" not in (await c.s.execute(select(Partner.name))).scalars().all()
    _run(scenario())


def test_ni_client_ni_fournisseur_mais_trouvable() -> None:
    async def scenario():
        async with _ctx() as c:
            partner_id = (await _other(c, other_account="4621001")).id
            service = CrmService(c.s)
            for role in ("client", "supplier"):
                assert partner_id not in {p.id for p in await service.list_partners(role=role)}
            assert await service.count_partners(role="other") == 1
            for term in ("4621001", "associé"):
                assert partner_id in {p.id for p in await service.list_partners(search=term)}
                assert await service.count_partners(search=term) == 1
    _run(scenario())


def test_changement_de_role_retire_le_type_et_le_compte() -> None:
    async def scenario():
        async with _ctx() as c:
            partner_id = (await _other(c, other_account="4621001")).id
            updated = await CrmService(c.s).update_partner(
                partner_id, PartnerUpdate(role="client", customer_account="4111001"))
            assert (updated.other_type, updated.other_account, updated.customer_account) == (
                None, None, "4111001")
            with pytest.raises(ValueError, match="type"):
                await CrmService(c.s).update_partner(partner_id, PartnerUpdate(role="other"))
    _run(scenario())


def test_la_ville_se_modifie() -> None:
    async def scenario():
        async with _ctx() as c:
            partner_id = (await _other(c)).id
            service = CrmService(c.s)
            for city in ("Bouaké", "Korhogo"):
                updated = await service.update_partner(
                    partner_id, PartnerUpdate(addresses=[{"city": city}]))
                assert [a.city for a in updated.addresses] == [city]
    _run(scenario())


def test_import_et_export() -> None:
    async def scenario():
        async with _ctx() as c:
            result = await CrmImportService(c.s, c.company_id).import_partners([
                {"nom": "Bailleur X", "role": "autre", "type_tiers": "Bailleur",
                 "compte_autre": 4711001.0},
                {"nom": "Sans type", "role": "autre"},
            ])
            assert (result["created"], len(result["errors"])) == (1, 1)
            headers, rows = await CrmExportService(c.s).partners(role="other")
            row = dict(zip(headers, rows[0], strict=True))
            assert (row["role"], row["type_tiers"], row["compte_autre"]) == (
                "autre", "Bailleur", "4711001")
    _run(scenario())


def test_modifier_un_tiers_charge_sans_ses_adresses() -> None:
    """La fiche déjà en session sans ses adresses ne doit pas bloquer la saisie."""
    async def scenario():
        async with _ctx() as c:
            partner_id = (await _other(c)).id
            for city in ("Bouaké", "Korhogo"):
                c.s.expunge_all()
                await c.s.execute(select(Partner).options(lazyload(Partner.addresses)))
                partner = await CrmService(c.s).update_partner(
                    partner_id, PartnerUpdate(phone="0102", addresses=[{"city": city}]))
                assert partner.phone == "0102"
                assert [a.city for a in partner.addresses] == [city]
    _run(scenario())


def test_la_version_locale_garde_adresse_et_contacts() -> None:
    async def scenario():
        async with _ctx() as c:
            service = CrmService(c.s)
            shared = await _other(
                c, addresses=[{"line_1": "Rue 12", "city": "Abidjan", "is_primary": True}],
                contacts=[{"first_name": "Awa", "last_name": "K."}])
            agency_id = (await c.s.execute(select(Agency.id))).scalars().first()
            copy = await service.local_copy(shared, agency_id)
            assert (await service.local_copy(shared, agency_id)).id == copy.id != shared.id
            await service.update_partner(copy.id, PartnerUpdate(addresses=[{"city": "Korhogo"}]))
            await c.s.refresh(shared, ["addresses"])
            await c.s.refresh(copy, ["contacts"])
            assert [(a.line_1, a.city) for a in copy.addresses] == [("Rue 12", "Korhogo")]
            assert [(a.line_1, a.city) for a in shared.addresses] == [("Rue 12", "Abidjan")]
            assert [x.first_name for x in copy.contacts] == ["Awa"]
    _run(scenario())
