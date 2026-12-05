"""
Harnais pytest — accueil et journal de la console (phase 7).

``test_admin_audit`` est un script autonome qui pilote l'API réelle sur une base
SQLite temporaire. Ce module le rejoue en sous-processus :

    cd backend
    python -m pytest -k admin_audit

Couverture : indicateur « produits retirés » avec sa base de comparaison,
« À traiter » plafonné et ordonné, journal filtrable (action, auteur, entité,
période) et paginé, actions proposées issues des données, journalisation des
écritures de disponibilité, refus aux comptes non habilités.
"""
from __future__ import annotations

import pytest

from conftest import SUCCESS_MARKER, run_suite


@pytest.mark.slow
def test_accueil_et_journal_de_la_console() -> None:
    """Rejoue la suite autonome et exige un succès complet."""
    result = run_suite("test_admin_audit")

    assert result.returncode == 0, (
        "La suite test_admin_audit a échoué "
        f"(code {result.returncode}).\n"
        f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
    )
    assert SUCCESS_MARKER in result.stdout, (
        "La suite s'est terminée sans afficher son marqueur de succès.\n"
        f"--- stdout ---\n{result.stdout}"
    )
