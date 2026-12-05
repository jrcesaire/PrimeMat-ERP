"""
Harnais pytest — administration des rôles (phase 4).

``test_admin_roles`` est un script autonome qui pilote l'API réelle sur une base
SQLite temporaire. Ce module le rejoue en sous-processus :

    cd backend
    python -m pytest -k admin_roles

Couverture : correctif C-1 (catalogue accessible), permissions réelles dans la
fiche, verrou des rôles système, duplication, correctif C-2 (permissions
réellement enregistrées), suppression conditionnée à l'usage, unicité du code.
"""
from __future__ import annotations

import pytest

from conftest import SUCCESS_MARKER, run_suite


@pytest.mark.slow
def test_administration_des_roles() -> None:
    """Rejoue la suite autonome et exige un succès complet."""
    result = run_suite("test_admin_roles")

    assert result.returncode == 0, (
        "La suite test_admin_roles a échoué "
        f"(code {result.returncode}).\n"
        f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
    )
    assert SUCCESS_MARKER in result.stdout, (
        "La suite s'est terminée sans afficher son marqueur de succès.\n"
        f"--- stdout ---\n{result.stdout}"
    )
