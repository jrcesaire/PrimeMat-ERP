"""
Harnais pytest — administration des établissements (phase 5).

``test_admin_agencies`` est un script autonome qui pilote l'API réelle sur une
base SQLite temporaire. Ce module le rejoue en sous-processus :

    cd backend
    python -m pytest -k admin_agencies

Couverture : compteurs de comptes, archivage logique (siège, dernier site actif,
pièces rattachées), exclusion de la sélection, restauration, code court unique,
membres, délégation groupe réservée au superutilisateur.
"""
from __future__ import annotations

import pytest

from conftest import SUCCESS_MARKER, run_suite


@pytest.mark.slow
def test_administration_des_etablissements() -> None:
    """Rejoue la suite autonome et exige un succès complet."""
    result = run_suite("test_admin_agencies")

    assert result.returncode == 0, (
        "La suite test_admin_agencies a échoué "
        f"(code {result.returncode}).\n"
        f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
    )
    assert SUCCESS_MARKER in result.stdout, (
        "La suite s'est terminée sans afficher son marqueur de succès.\n"
        f"--- stdout ---\n{result.stdout}"
    )
