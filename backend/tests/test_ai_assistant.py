"""
Harnais pytest — assistant IA (demande client → brouillon de devis).

``test_ai_assistant`` pilote l'API réelle sur une base SQLite temporaire ; seul
le modèle d'IA est remplacé par des réponses programmées (aucun appel réseau).
"""
from __future__ import annotations

import pytest

from conftest import SUCCESS_MARKER, run_suite


@pytest.mark.slow
def test_assistant_ia() -> None:
    """Rejoue la suite autonome et exige un succès complet."""
    result = run_suite("test_ai_assistant")
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    assert SUCCESS_MARKER in result.stdout, result.stdout
