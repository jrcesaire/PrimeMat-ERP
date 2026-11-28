"""Tests des règles de relance (lot L5) — logique pure, sans base ni réseau."""
from __future__ import annotations

from datetime import date

from app.modules.invoicing.services.dunning_rules import (
    AGING_LAST,
    DEFAULT_LEVELS,
    aging_bucket,
    days_overdue,
    level_for,
    normalize_levels,
    should_remind,
)

TODAY = date(2026, 11, 10)


class TestNormalizeLevels:
    def test_accepte_une_liste(self):
        assert normalize_levels([3, 7, 15]) == (3, 7, 15)

    def test_accepte_une_chaine_json(self):
        assert normalize_levels("[5, 10]") == (5, 10)

    def test_accepte_une_liste_separee_par_virgules(self):
        assert normalize_levels("3, 7 ,15") == (3, 7, 15)

    def test_trie_et_dedoublonne(self):
        assert normalize_levels([15, 3, 7, 3]) == (3, 7, 15)

    def test_ecarte_les_valeurs_invalides(self):
        assert normalize_levels([0, -2, "abc", 7]) == (7,)

    def test_retombe_sur_le_defaut(self):
        assert normalize_levels(None) == DEFAULT_LEVELS
        assert normalize_levels("") == DEFAULT_LEVELS
        assert normalize_levels([]) == DEFAULT_LEVELS
        assert normalize_levels("[") == DEFAULT_LEVELS
        assert normalize_levels([0, -1]) == DEFAULT_LEVELS


class TestDaysOverdue:
    def test_retard_positif(self):
        assert days_overdue(date(2026, 11, 1), TODAY) == 9

    def test_echeance_du_jour(self):
        assert days_overdue(TODAY, TODAY) == 0

    def test_echeance_future_est_negative(self):
        assert days_overdue(date(2026, 11, 20), TODAY) == -10

    def test_sans_echeance(self):
        assert days_overdue(None, TODAY) == 0


class TestLevelFor:
    def test_aucun_palier_avant_echeance(self):
        assert level_for(-5) is None
        assert level_for(0) is None

    def test_palier_exact(self):
        assert level_for(3) == 3
        assert level_for(7) == 7

    def test_retient_le_palier_le_plus_eleve_atteint(self):
        # 10 jours de retard, paliers 3/7/15 → on est au palier 7
        assert level_for(10) == 7
        assert level_for(9) == 7
        assert level_for(2) is None

    def test_au_dela_du_dernier_palier(self):
        assert level_for(400) == 15

    def test_paliers_personnalises(self):
        assert level_for(12, (10, 30)) == 10
        assert level_for(30, (10, 30)) == 30


class TestAgingBucket:
    def test_non_echu(self):
        assert aging_bucket(-1) == "non échu"
        assert aging_bucket(0) == "non échu"

    def test_tranches(self):
        assert aging_bucket(1) == "0-30"
        assert aging_bucket(30) == "0-30"
        assert aging_bucket(31) == "31-60"
        assert aging_bucket(60) == "31-60"
        assert aging_bucket(61) == "61-90"
        assert aging_bucket(90) == "61-90"
        assert aging_bucket(91) == AGING_LAST
        assert aging_bucket(3650) == AGING_LAST


class TestShouldRemind:
    def test_relance_au_premier_palier(self):
        assert should_remind(3) is True

    def test_pas_de_relance_avant_le_premier_palier(self):
        assert should_remind(2) is False

    def test_pas_de_relance_si_le_palier_est_deja_envoye(self):
        assert should_remind(5, sent_levels=(3,)) is False

    def test_relance_au_palier_suivant(self):
        assert should_remind(8, sent_levels=(3,)) is True

    def test_pas_de_relance_si_un_palier_superieur_est_deja_envoye(self):
        # Facture relancée au palier 7 : le palier 3 ne doit pas repartir
        assert should_remind(8, sent_levels=(7,)) is False

    def test_rattrapage_ne_produit_qu_une_relance(self):
        # Tâche sautée pendant 20 jours : un seul envoi, au palier le plus haut
        assert should_remind(20, sent_levels=()) is True

    def test_pas_de_relance_apres_le_dernier_palier(self):
        assert should_remind(400, sent_levels=(3, 7, 15)) is False
