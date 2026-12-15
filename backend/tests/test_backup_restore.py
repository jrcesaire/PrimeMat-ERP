"""Sauvegarde / restauration SQLite (instantané cohérent et vérifié)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app.core.backup.local_backup import (
    backup_sqlite_database,
    restore_sqlite_database,
    sqlite_path_from_url,
    verify_sqlite_database,
)


def test_sauvegarde_et_restauration_sqlite(tmp_path: Path) -> None:
    source = tmp_path / "source.db"
    backup = tmp_path / "backup.db"
    restored = tmp_path / "restored.db"

    connection = sqlite3.connect(source)
    connection.execute("CREATE TABLE companies (id INTEGER PRIMARY KEY, name TEXT)")
    connection.executemany(
        "INSERT INTO companies (id, name) VALUES (?, ?)",
        [(1, "Entreprise A"), (2, "Entreprise B")],
    )
    connection.commit()
    connection.close()

    backup_sqlite_database(str(source), str(backup))
    assert verify_sqlite_database(str(backup))["integrity"] == "ok"

    # La source continue de vivre après la sauvegarde : l'instantané ne doit
    # pas contenir cette ligne supplémentaire.
    connection = sqlite3.connect(source)
    connection.execute("INSERT INTO companies (id, name) VALUES (3, 'Après sauvegarde')")
    connection.commit()
    connection.close()

    result = restore_sqlite_database(str(backup), str(restored))
    assert result["integrity"] == "ok"
    assert result["table_count"] == 1

    restored_connection = sqlite3.connect(restored)
    rows = restored_connection.execute(
        "SELECT id, name FROM companies ORDER BY id"
    ).fetchall()
    restored_connection.close()
    assert rows == [(1, "Entreprise A"), (2, "Entreprise B")]


def test_chemin_sqlite_depuis_url() -> None:
    assert sqlite_path_from_url("sqlite+aiosqlite:///./erp.db") is not None
    assert sqlite_path_from_url("postgresql+asyncpg://u:p@h/db") is None
    assert sqlite_path_from_url("sqlite+aiosqlite:///:memory:") is None
