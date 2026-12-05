"""
Harnais pytest — administration des comptes (phase 3).

``test_admin_users`` est un script autonome qui pilote l'API réelle sur une base
SQLite temporaire. Ce module le rejoue en sous-processus :

    cd backend
    python -m pytest -k admin_users

Couverture : création avec mot de passe généré, filtres serveur, affectation des
rôles (avec refus d'élévation), affectation des établissements, révocation
immédiate, réinitialisation du mot de passe, suppression conditionnée et audit.
"""
from __future__ import annotations

import pytest

from conftest import SUCCESS_MARKER, run_suite


@pytest.mark.slow
def test_administration_des_comptes() -> None:
    """Rejoue la suite autonome et exige un succès complet."""
    result = run_suite("test_admin_users")

    assert result.returncode == 0, (
        "La suite test_admin_users a échoué "
        f"(code {result.returncode}).\n"
        f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
    )
    assert SUCCESS_MARKER in result.stdout, (
        "La suite s'est terminée sans afficher son marqueur de succès.\n"
        f"--- stdout ---\n{result.stdout}"
    )
