"""Recherche et tri contrôlés (lot L7) — fonctions pures, sans base."""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy import select

from app.shared.query import (
    MIN_SEARCH_LENGTH,
    apply_search,
    apply_sort,
    count_query,
    normalize_search,
)

COLUMN = sa.column("reference")


def test_normalize_search_ignore_les_terms_trop_courts() -> None:
    assert normalize_search(None) is None
    assert normalize_search("   ") is None
    assert normalize_search("a") is None
    assert normalize_search(" a ") is None


def test_normalize_search_conserve_un_terme_utile() -> None:
    assert normalize_search("  FAC-0012 ") == "FAC-0012"


def test_min_search_length_vaut_deux() -> None:
    assert MIN_SEARCH_LENGTH == 2


def test_apply_search_ajoute_un_filtre_like() -> None:
    """Selon le dialecte, `ILIKE` compile en `LIKE` (générique) ou `ILIKE`."""
    stmt = apply_search(select(COLUMN), [COLUMN], "FAC-00")
    sql = str(stmt).upper()
    assert "LIKE" in sql
    assert "REFERENCE" in sql


def test_apply_search_ignore_un_terme_trop_court() -> None:
    stmt = apply_search(select(COLUMN), [COLUMN], "a")
    assert "ILIKE" not in str(stmt).upper()


def test_apply_sort_utilise_la_colonne_demandee() -> None:
    stmt = apply_sort(select(COLUMN), {"reference": COLUMN}, "reference", "asc")
    sql = str(stmt).upper().replace("  ", " ")
    assert "ORDER BY REFERENCE" in sql
    assert "DESC" not in sql


def test_apply_sort_retombe_sur_le_defaut_si_colonne_inconnue() -> None:
    default = sa.column("id")
    stmt = apply_sort(
        select(COLUMN), {"reference": COLUMN}, "inconnue", "desc", default_column=default
    )
    assert "ORDER BY id DESC" in str(stmt)


def test_apply_sort_sans_defaut_ne_modifie_rien() -> None:
    stmt = apply_sort(select(COLUMN), {"reference": COLUMN}, "inconnue")
    assert "ORDER BY" not in str(stmt).upper()


def test_count_query_compte_les_lignes() -> None:
    stmt = count_query(select(COLUMN))
    assert "count" in str(stmt).lower()
    # Le piège : un ``count(*)`` sans ``FROM`` renvoie 1. Le SQL doit donc
    # toujours désigner une source de lignes.
    assert "FROM" in str(stmt).upper()


def test_count_query_compte_reellement_sur_sqlite() -> None:
    """Régression L7 : ``count(*)`` sans FROM répondait 1 à toutes les listes."""
    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    table = sa.Table("t", metadata, sa.Column("id", sa.Integer, primary_key=True))
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(table.insert(), [{"id": value} for value in range(1, 4)])
        assert conn.execute(count_query(select(table.c.id))).scalar_one() == 3
        # Les filtres de la requête d'origine doivent être conservés.
        filtered = select(table.c.id).where(table.c.id > 1)
        assert conn.execute(count_query(filtered)).scalar_one() == 2

