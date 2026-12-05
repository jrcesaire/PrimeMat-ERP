"""
Harnais pytest — disponibilité produit × établissement (phase 6).

``test_product_agency`` est un script autonome qui pilote l'API réelle sur une
base SQLite temporaire. Ce module le rejoue en sous-processus :

    cd backend
    python -m pytest -k product_agency

Couverture : défaut « tout actif », registre d'exceptions (3 lignes pour 3
désactivations), disparition des listes vendables du site concerné sans effet sur
les autres, scan explicite, garde de vente, idempotence, application en masse par
catégorie, compteurs.
"""
from __future__ import annotations

import pytest

from conftest import SUCCESS_MARKER, run_suite


@pytest.mark.slow
def test_disponibilite_produit_par_etablissement() -> None:
    """Rejoue la suite autonome et exige un succès complet."""
    result = run_suite("test_product_agency")

    assert result.returncode == 0, (
        "La suite test_product_agency a échoué "
        f"(code {result.returncode}).\n"
        f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
    )
    assert SUCCESS_MARKER in result.stdout, (
        "La suite s'est terminée sans afficher son marqueur de succès.\n"
        f"--- stdout ---\n{result.stdout}"
    )
