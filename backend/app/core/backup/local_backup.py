"""
Sauvegarde locale — crée une archive de la base de données.

Utilise ``pg_dump`` en production ou un marqueur de test en développement.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import subprocess
import tempfile
from datetime import datetime

logger = logging.getLogger(__name__)


def sqlite_path_from_url(db_url: str) -> str | None:
    """Chemin du fichier SQLite contenu dans ``db_url`` (``None`` sinon)."""
    if not db_url.startswith("sqlite"):
        return None
    raw = db_url.split(":///", 1)[1] if ":///" in db_url else db_url.split("://", 1)[-1]
    raw = raw.split("?", 1)[0].strip()
    if not raw or raw == ":memory:":
        return None
    return os.path.abspath(raw)


def backup_sqlite_database(source_path: str, destination_path: str) -> str:
    """Copie cohérente d'une base SQLite (API ``backup``, pas une copie brute).

    L'API ``sqlite3.Connection.backup`` fige un instantané même si l'application
    écrit pendant la sauvegarde ; une simple copie de fichier peut produire une
    base corrompue.
    """
    if not os.path.exists(source_path):
        raise FileNotFoundError(f"Base SQLite introuvable : {source_path}")
    os.makedirs(os.path.dirname(os.path.abspath(destination_path)), exist_ok=True)
    source = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
    target = sqlite3.connect(destination_path)
    try:
        source.backup(target)
        integrity = target.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError(f"Sauvegarde SQLite invalide : {integrity}")
    finally:
        target.close()
        source.close()
    return destination_path


def verify_sqlite_database(path: str) -> dict[str, object]:
    """Contrôle d'intégrité et inventaire minimal d'une base SQLite."""
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return {
            "path": path,
            "integrity": integrity[0] if integrity else "unknown",
            "tables": tables,
            "table_count": len(tables),
            "size": os.path.getsize(path),
        }
    finally:
        connection.close()


def restore_sqlite_database(backup_path: str, target_path: str) -> dict[str, object]:
    """Restaure une sauvegarde SQLite vers ``target_path`` et la vérifie."""
    validate = verify_sqlite_database(backup_path)
    if validate["integrity"] != "ok":
        raise RuntimeError(
            f"Sauvegarde refusée : intégrité {validate['integrity']} ({backup_path})"
        )
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    source = sqlite3.connect(f"file:{backup_path}?mode=ro", uri=True)
    target = sqlite3.connect(target_path)
    try:
        source.backup(target)
        integrity = target.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError(f"Restauration SQLite invalide : {integrity}")
    finally:
        target.close()
        source.close()
    return verify_sqlite_database(target_path)



async def create_local_backup(full: bool = True) -> str:
    """Crée une sauvegarde locale cohérente de la base de données.

    - SQLite : instantané via l'API ``backup`` (pas une copie brute) ;
    - PostgreSQL : archive ``pg_dump`` au format custom (``.dump``).

    Retourne le chemin du fichier créé. Lève une erreur explicite si la
    sauvegarde ne peut pas être produite : un ERP ne doit jamais annoncer une
    sauvegarde « réussie » en écrivant un simple fichier marqueur.
    """
    import asyncio

    from app.core.config import settings

    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    btype = "full" if full else "incremental"
    db_url = str(settings.database_url)

    sqlite_path = sqlite_path_from_url(db_url)
    if sqlite_path is not None:
        backup_path = os.path.join(
            tempfile.gettempdir(), f"erp_{btype}_{timestamp}.db"
        )
        await asyncio.get_running_loop().run_in_executor(
            None, backup_sqlite_database, sqlite_path, backup_path
        )
        logger.info("Sauvegarde SQLite créée : %s", backup_path)
        return backup_path

    backup_path = os.path.join(
        tempfile.gettempdir(), f"erp_{btype}_{timestamp}.dump"
    )

    # Parse la database URL PostgreSQL.
    raw = db_url.split("://", 1)[1] if "://" in db_url else db_url
    creds, host_db = raw.split("@", 1) if "@" in raw else ("", raw)
    host_part, db_name = host_db.rsplit("/", 1) if "/" in host_db else ("", "erp_db")
    user_pass = creds.split(":", 1) if creds else ("postgres", "")
    user = user_pass[0]
    password = user_pass[1] if len(user_pass) > 1 else ""
    host = host_part.split(":")[0] if ":" in host_part else host_part
    port = host_part.split(":")[1] if ":" in host_part else "5432"

    cmd = [
        "pg_dump",
        "--host", host,
        "--port", port,
        "--username", user,
        "--format", "custom",
        "--file", backup_path,
        db_name,
    ]
    env = os.environ.copy()
    if password:
        env["PGPASSWORD"] = password

    try:
        proc = await asyncio.get_running_loop().run_in_executor(
            None,
            lambda: subprocess.run(cmd, env=env, capture_output=True, text=True),
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "pg_dump est introuvable : aucune sauvegarde PostgreSQL n'a été "
            "produite. Installez le client PostgreSQL ou utilisez SQLite."
        ) from exc
    if proc.returncode != 0:
        logger.error("pg_dump échoué : %s", proc.stderr)
        raise RuntimeError(f"pg_dump failed: {proc.stderr}")
    logger.info("Sauvegarde PostgreSQL créée : %s", backup_path)
    return backup_path
