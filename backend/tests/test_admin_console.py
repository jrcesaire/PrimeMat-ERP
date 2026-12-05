"""
Harnais pytest — console d'administration (phase 1).

``test_admin_console`` est un script autonome qui pilote l'API réelle
(ASGITransport) sur une base SQLite temporaire. Ce module le rejoue en
sous-processus pour l'intégrer au rapport pytest :

    cd backend
    python -m pytest -k admin_console

Couverture :

- garde d'entrée ``admin:view`` (403 pour un compte métier, 200 après
  attribution du rôle ``platform_admin``) ;
- indicateurs d'accueil et leur cohérence (comptes, établissements, rôles) ;
- horodatage de la dernière connexion ;
- journal d'administration et bornes de pagination ;
- archivage d'un établissement : sorti des actifs, compté dans les archivés.
"""
from __future__ import annotations

import pytest

from conftest import SUCCESS_MARKER, run_suite


@pytest.mark.slow
def test_console_administration() -> None:
    """Rejoue la suite autonome et exige un succès complet."""
    result = run_suite("test_admin_console")

    assert result.returncode == 0, (
        "La suite test_admin_console a échoué "
        f"(code {result.returncode}).\n"
        f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
    )
    assert SUCCESS_MARKER in result.stdout, (
        "La suite s'est terminée sans afficher son marqueur de succès.\n"
        f"--- stdout ---\n{result.stdout}"
    )
