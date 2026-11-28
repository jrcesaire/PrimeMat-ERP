"""Tests du message de relance (lot L5) — texte et formatage monétaire."""
from __future__ import annotations

from app.tasks.dunning_tasks import reminder_message


class TestReminderMessage:
    def test_contient_la_reference_et_le_montant(self):
        message = reminder_message("FA-2026-0012", 1250000, 12, 7)
        assert "FA-2026-0012" in message
        assert "1 250 000 FCFA" in message

    def test_indique_le_retard_et_le_palier(self):
        message = reminder_message("FA-1", 50000, 9, 3)
        assert "9 jours" in message
        assert "n°3" in message

    def test_reste_courtois(self):
        message = reminder_message("FA-1", 1000, 4, 3)
        for terme in ("Merci", "disposition"):
            assert terme in message
