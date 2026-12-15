"""Vérification réelle de sauvegarde / restauration SQLite.

Réalise un instantané cohérent de la base, le restaure dans un fichier
temporaire, puis compare l'intégrité, la liste des tables et le nombre de
lignes de chaque table. Sort en erreur si la restauration diverge.

Usage (depuis ``backend``) :

    python scripts/backup_restore_check.py
    python scripts/backup_restore_check.py --source ./erp_dev.db --keep

PostgreSQL : utiliser ``pg_dump`` puis ``pg_restore`` vers une base cible ;
ce script refuse explicitement une URL non SQLite pour ne pas simuler un test.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.core.backup.local_backup import (  # noqa: E402
    backup_sqlite_database,
    restore_sqlite_database,
    sqlite_path_from_url,
    verify_sqlite_database,
)


def table_counts(path: str) -> dict[str, int]:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return {
            table: int(
                connection.execute(
                    f'SELECT COUNT(*) FROM "{table}"'
                ).fetchone()[0]
            )
            for table in tables
        }
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", help="Fichier SQLite source (sinon DATABASE_URL)")
    parser.add_argument(
        "--keep", action="store_true", help="Conserver la sauvegarde et la restauration"
    )
    args = parser.parse_args()

    source = args.source
    if not source:
        from app.core.config import settings

        source = sqlite_path_from_url(str(settings.database_url))
    if not source:
        print(
            "ERREUR : ce test réel est prévu pour SQLite. Pour PostgreSQL, "
            "utilisez pg_dump puis pg_restore vers une base cible dédiée.",
            file=sys.stderr,
        )
        return 2

    source = os.path.abspath(source)
    print(f"Source       : {source}")
    before = verify_sqlite_database(source)
    print(f"Intégrité    : {before['integrity']} — {before['table_count']} tables")

    stamp = os.path.basename(source).replace(".db", "")
    backup = os.path.join(
        tempfile.gettempdir(), f"{stamp}_backup_check_{os.getpid()}.db"
    )
    restored = os.path.join(
        tempfile.gettempdir(), f"{stamp}_restore_check_{os.getpid()}.db"
    )
    for path in (backup, restored):
        if os.path.exists(path):
            os.remove(path)

    try:
        backup_sqlite_database(source, backup)
        print(f"Sauvegarde   : {backup} ({os.path.getsize(backup)} octets)")
        after = restore_sqlite_database(backup, restored)
        print(f"Restauration : {restored} ({after['size']} octets)")
        print(f"Intégrité    : {after['integrity']} — {after['table_count']} tables")

        source_counts = table_counts(source)
        restored_counts = table_counts(restored)
        if source_counts != restored_counts:
            print("ECHEC : les comptes de lignes diffèrent.", file=sys.stderr)
            for table in sorted(set(source_counts) | set(restored_counts)):
                if source_counts.get(table) != restored_counts.get(table):
                    print(
                        f"  {table}: source={source_counts.get(table)} "
                        f"restauré={restored_counts.get(table)}",
                        file=sys.stderr,
                    )
            return 1
        total = sum(source_counts.values())
        print(f"Lignes       : {total} lignes identiques sur {len(source_counts)} tables")
        print("OK — sauvegarde et restauration vérifiées.")
        return 0
    finally:
        if not args.keep:
            for path in (backup, restored):
                try:
                    os.remove(path)
                except FileNotFoundError:
                    pass
        else:
            print(f"Fichiers conservés : {backup} ; {restored}")


if __name__ == "__main__":
    raise SystemExit(main())
