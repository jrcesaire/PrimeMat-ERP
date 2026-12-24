"""Garde-fous de déploiement : ce que le code attend est installé et migré."""
from __future__ import annotations

import ast
import os
import re
import sqlite3
import subprocess
import sys
from importlib.metadata import packages_distributions
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

#: Moteur PDF de secours, absent volontairement de l'image de production.
OPTIONAL = {"xhtml2pdf"}


def _normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _imports() -> dict[str, str]:
    found: dict[str, str] = {}
    for path in (BACKEND / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                found.setdefault(name.split(".")[0], str(path.relative_to(BACKEND)))
    return {
        name: path for name, path in found.items()
        if name != "app" and name not in sys.stdlib_module_names
    }


def test_modules_importes_declares_en_production() -> None:
    lines = (BACKEND / "requirements.txt").read_text(encoding="utf-8").splitlines()
    declared = {
        _normal(re.split(r"[\[=<>~ ]", line)[0])
        for line in lines if line.strip() and not line.startswith("#")
    }
    # Dépendances directes de paquets déclarés, importées sous leur propre nom.
    declared |= {
        "anyio", "botocore", "google-api-core", "google-auth", "googleapiclient",
        "markupsafe", "starlette",
    }
    installed = packages_distributions()
    missing = {
        name: path for name, path in _imports().items()
        if name not in OPTIONAL
        and not {_normal(d) for d in installed.get(name, [name])} & declared
    }
    assert not missing, f"À ajouter à requirements.txt : {missing}"


def test_les_migrations_creent_toutes_les_colonnes(tmp_path) -> None:
    base = tmp_path / "vide.db"
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite+aiosqlite:///{base.as_posix()}",
        "DATABASE_URL_SYNC": f"sqlite:///{base.as_posix()}",
    }
    done = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND, env=env, capture_output=True, text=True, encoding="utf-8",
        errors="replace",
    )
    assert done.returncode == 0, done.stderr[-1500:]

    from app.core import models  # noqa: F401
    from app.core.database import Base
    import app.main  # noqa: F401 — charge les modèles de tous les modules

    connection = sqlite3.connect(base)
    try:
        missing = [
            f"{table.name}.{column.name}"
            for table in Base.metadata.sorted_tables
            for column in table.columns
            if column.name not in {
                row[1] for row in connection.execute(f'PRAGMA table_info("{table.name}")')
            }
        ]
    finally:
        connection.close()
    assert not missing, f"Colonnes sans migration : {missing}"
