"""
Harnais pytest — isolation multi-établissement.

``test_tenant_agency`` est un script autonome qui pilote l'API réelle
(ASGITransport) sur une base SQLite temporaire et affiche
« TOUTES LES VÉRIFICATIONS SONT PASSÉES (n/n) ». Ce module le rejoue en
sous-processus pour l'intégrer au rapport pytest :

    cd backend
    python -m pytest -k tenant_agency

Couverture :

- choix d'établissement à la connexion (mono / multi) ;
- blocage des routes métier tant que le choix est en attente ;
- changement d'établissement et nouveau jeton ;
- refus des actions hors périmètre ;
- isolation des pièces et visibilité du socle hérité.
"""
from __future__ import annotations

import pytest

from conftest import SUCCESS_MARKER, run_suite


@pytest.mark.slow
def test_isolation_multi_etablissement() -> None:
    """Rejoue la suite autonome et exige un succès complet."""
    result = run_suite("test_tenant_agency")

    assert result.returncode == 0, (
        "La suite test_tenant_agency a échoué "
        f"(code {result.returncode}).\n"
        f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
    )
    assert SUCCESS_MARKER in result.stdout, (
        "La suite s'est terminée sans afficher son marqueur de succès.\n"
        f"--- stdout ---\n{result.stdout}"
    )
