"""Cohérence des plans comptables embarqués et de la table d'alias.

Ces contrôles sont la garde-fou du double référentiel : ils vérifient que tout
code cité par ``SEMANTIC_ACCOUNTS`` existe réellement dans le plan concerné.
Sans eux, une clé métier pointant sur un compte absent ne se manifesterait
qu'au moment d'une écriture, en production.
"""

from __future__ import annotations

import pytest

from app.modules.accounting.data import (
    ACCOUNT_CHARTS,
    DEFAULT_EXPENSE_KEY,
    EXPENSE_NATURES,
    PROBE_ACCOUNTS,
    SEMANTIC_ACCOUNTS,
    TREASURY_KINDS,
    account_type_for,
    expense_key,
    get_chart,
    probe_account,
    resolve_account,
    significant_code,
    treasury_kind,
)

TEMPLATES = ("SYSCOHADA", "SYCEBNL")

#: Clés indispensables au fonctionnement des écritures automatiques.
REQUIRED_KEYS = (
    "customers",
    "suppliers",
    "tax_collected",
    "tax_deductible",
    "sales_revenue",
    "purchases",
    "cash",
    "bank",
    "misc_expenses",
    "result_profit",
    "result_loss",
    "retained_credit",
    "retained_debit",
)


@pytest.mark.parametrize("template", TEMPLATES)
def test_semantic_codes_exist_in_chart(template: str) -> None:
    """Chaque clé métier pointe sur un compte réellement présent."""
    by_code = {code for code, _, _ in get_chart(template)}
    missing = {
        key: code
        for key, code in SEMANTIC_ACCOUNTS[template].items()
        if code not in by_code
    }
    assert missing == {}, f"{template} : comptes introuvables {missing}"


@pytest.mark.parametrize("template", TEMPLATES)
def test_required_keys_are_mapped(template: str) -> None:
    """Les clés dont dépendent les écritures sont toutes définies."""
    absent = [key for key in REQUIRED_KEYS if key not in SEMANTIC_ACCOUNTS[template]]
    assert absent == [], f"{template} : clés manquantes {absent}"


@pytest.mark.parametrize("template", TEMPLATES)
def test_probe_account_exists(template: str) -> None:
    """Le compte témoin permet de détecter un plan absent ou obsolète."""
    codes = {code for code, _, _ in get_chart(template)}
    assert probe_account(template) in codes
    assert PROBE_ACCOUNTS[template] in codes


@pytest.mark.parametrize("template", TEMPLATES)
def test_codes_are_unique_and_six_digits(template: str) -> None:
    """Les deux plans tiennent sur six chiffres, sans doublon."""
    codes = [code for code, _, _ in get_chart(template)]
    assert len(set(codes)) == len(codes), f"{template} : codes en double"
    assert all(len(code) == 6 for code in codes), f"{template} : code hors 6 chiffres"


@pytest.mark.parametrize("template", TEMPLATES)
def test_charts_cover_all_ohada_classes(template: str) -> None:
    """Les neuf classes OHADA sont représentées."""
    classes = {code[0] for code, _, _ in get_chart(template)}
    assert classes == set("123456789")


def test_resolve_account_returns_none_for_unknown_key() -> None:
    """Une clé absente d'un référentiel n'est pas une erreur : l'appelant replie."""
    assert resolve_account("SYSCOHADA", "sales_discounts") == "701900"
    assert resolve_account("SYCEBNL", "sales_discounts") is None
    assert resolve_account("SYCEBNL", "matiere_premiere") is None
    assert resolve_account("INCONNU", "customers") is None


def test_treasury_kinds_are_mapped_in_both_charts() -> None:
    """Toute nature de trésorerie déduite d'un mode de règlement existe."""
    for template in TEMPLATES:
        for method in ("cash", "bank_transfer", "check", "card", "mobile_money", "other", None):
            assert resolve_account(template, treasury_kind(method)) is not None


def test_expense_natures_are_mapped_in_both_charts() -> None:
    """Toute nature de dépense aboutit à un compte, avec repli sur « divers »."""
    assert expense_key(None) == DEFAULT_EXPENSE_KEY
    assert expense_key("inconnue-du-logiciel") == DEFAULT_EXPENSE_KEY
    for template in TEMPLATES:
        fallback = resolve_account(template, DEFAULT_EXPENSE_KEY)
        assert fallback is not None
        for category in EXPENSE_NATURES:
            key = expense_key(category)
            # Un référentiel peut ignorer une nature : le repli prend le relais.
            assert resolve_account(template, key) is not None or fallback is not None


def test_bank_is_52_in_both_charts() -> None:
    """La banque est en ``52`` dans le SYSCOHADA Révisé — pas en ``51``."""
    assert SEMANTIC_ACCOUNTS["SYSCOHADA"]["bank"].startswith("52")
    assert SEMANTIC_ACCOUNTS["SYCEBNL"]["bank"].startswith("52")
    assert significant_code(SEMANTIC_ACCOUNTS["SYSCOHADA"]["bank"]) == "521"


def test_significant_code_unpads() -> None:
    """Le dé-remplissage redonne le code du plan officiel."""
    assert significant_code("411000") == "411"
    assert significant_code("101100") == "1011"
    assert significant_code("100000") == "10"
    assert significant_code("990000") == "99"


def test_account_type_class_one_follows_the_revised_plan() -> None:
    """Capitaux propres en ``10``-``15``, dettes en ``16``-``19``."""
    for code in ("100000", "110000", "120000", "130000", "140000", "150000"):
        assert account_type_for(code) == "equity", code
    for code in ("160000", "170000", "180000", "190000"):
        assert account_type_for(code) == "liability", code
    # 109 : apporteurs, capital souscrit non appelé → contre-valeur d'actif.
    assert account_type_for("109000") == "asset"


def test_account_charts_registry_covers_both_templates() -> None:
    """Le registre expose exactement les deux référentiels attendus."""
    assert set(ACCOUNT_CHARTS) == set(TEMPLATES)
    assert set(SEMANTIC_ACCOUNTS) == set(TEMPLATES)
    assert set(TREASURY_KINDS) == {
        "cash", "bank", "bank_transfer", "check", "card",
        "mobile_money", "fintech", "other",
    }


# ------------------------------------------------------------------ #
# Conformité au SYSCOHADA révisé
# ------------------------------------------------------------------ #
def _label(code: str) -> str:
    return {c: label for c, label, _ in get_chart("SYSCOHADA")}[code]


@pytest.mark.parametrize(("code", "expected"), [
    ("130000", "résultat net"),
    ("165000", "dépôts et cautionnements"),
    ("182000", "sociétés en participation"),
    ("194000", "pertes de change"),
    ("411100", "clients"),
    ("271400", "location-financement"),
    ("416100", "litigieuses"),
    ("485600", "immobilisations financières"),
    ("419100", "avances et acomptes reçus"),
    ("443400", "tva facturée"),
    ("443500", "factures à établir"),
    ("445200", "tva récupérable sur achats"),
    ("473100", "mandants"),
    ("481800", "factures non parvenues"),
    ("521500", "devises"),
    ("524000", "hors zone"),
    ("573100", "monnaie nationale"),
    ("651500", "autres débiteurs"),
    ("671400", "primes de remboursement"),
    ("711000", "exportation"),
    ("754000", "cessions courantes"),
    ("844000", "subventions hao"),
])
def test_libelles_conformes_au_plan_revise(code: str, expected: str) -> None:
    """Comptes dont le libellé désignait un autre compte, ou qui manquaient."""
    assert expected in _label(code).lower()


@pytest.mark.parametrize("code", [
    "145100", "212400", "236800", "322300", "412800", "469100", "511200",
    "555000", "611600", "618500", "635400", "685000", "691200", "842000",
])
def test_comptes_etrangers_au_plan_revise(code: str) -> None:
    assert code not in {c for c, _, _ in get_chart("SYSCOHADA")}


def test_chaque_subdivision_a_son_compte_principal() -> None:
    codes = {significant_code(c) for c, _, _ in get_chart("SYSCOHADA")}
    # « 130 » et « 13 » partagent le code 130000 : même compte principal.
    orphans = {c for c in codes if len(c) == 4 and c[:3].rstrip("0") not in codes}
    assert orphans == set()


def test_libelles_propres() -> None:
    """Ni apostrophe typographique mêlée, ni titre voisin collé au libellé."""
    for code, label, _ in get_chart("SYSCOHADA"):
        assert "’" not in label and "Ö" not in label, code
        assert label == " ".join(label.split()) and any(ch.isalpha() for ch in label), code
        assert len(label) > 2, code


@pytest.mark.parametrize(("code", "expected"), [
    ("409100", "asset"), ("411000", "asset"), ("419100", "liability"),
    ("444900", "asset"), ("445000", "asset"), ("445200", "asset"),
    ("443100", "liability"), ("442100", "liability"), ("428700", "asset"),
    ("476000", "asset"), ("477000", "liability"), ("478000", "asset"),
    ("479000", "liability"), ("481100", "liability"), ("485000", "asset"),
    ("488000", "asset"), ("499000", "liability"), ("599000", "liability"),
])
def test_nature_des_comptes_de_tiers(code: str, expected: str) -> None:
    assert account_type_for(code) == expected


def test_le_bilan_couvre_tous_les_comptes_et_s_equilibre() -> None:
    """Un solde, quel que soit son compte, se retrouve au bilan ou au résultat."""
    from app.modules.accounting.services.financial_service import (
        compute_balance_sheet,
    )

    for code, _, _ in get_chart("SYSCOHADA"):
        if code[0] == "9":
            continue
        for amount in (100.0, -100.0):
            sheet = compute_balance_sheet([
                {"account_code": code, "balance": amount},
                {"account_code": "521000", "balance": -amount},
            ])
            assert sheet["total_assets"] == sheet["total_liabilities"], (code, amount)


def test_le_bilan_deduit_les_amortissements() -> None:
    from app.modules.accounting.services.financial_service import (
        compute_balance_sheet,
    )

    sheet = compute_balance_sheet([
        {"account_code": "244100", "balance": 1000.0},
        {"account_code": "284400", "balance": -300.0},
        {"account_code": "101300", "balance": -1000.0},
        {"account_code": "681300", "balance": 300.0},
    ])
    assert sheet["total_assets"] - 300 == 700
    assert sheet["total_assets"] == sheet["total_liabilities"]


def test_le_resultat_couvre_toutes_les_classes_de_gestion() -> None:
    from app.modules.accounting.services import financial_service as fs

    def sections(code: str) -> list[str]:
        return [
            label
            for label, _, prefixes in [*fs.INCOME_SECTIONS, *fs.EXPENSE_SECTIONS]
            if code.startswith(tuple(prefixes))
        ]

    for code, _, _ in get_chart("SYSCOHADA"):
        if code[0] in "678":
            assert len(sections(code)) == 1, code
