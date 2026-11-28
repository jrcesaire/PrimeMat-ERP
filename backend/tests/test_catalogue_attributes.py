"""Résolution des attributs produit — fonctions pures, sans base."""
from __future__ import annotations

import pytest

from app.modules.catalogue.services.attribute_resolution import (
    AttributeDraft,
    ExistingProperty,
    clean_values,
    normalize_label,
    resolve_attributes,
)

COULEUR = ExistingProperty(id=7, name="Couleur")
EPAISSEUR = ExistingProperty(id=9, name="Épaisseur")


class TestNormalizeLabel:
    def test_ignore_accents_casse_et_espaces(self):
        assert normalize_label("  ÉPAISSEUR ") == "epaisseur"
        assert normalize_label("Epaisseur") == "epaisseur"

    def test_libelle_vide(self):
        assert normalize_label(None) == ""
        assert normalize_label("   ") == ""


class TestCleanValues:
    def test_retire_vides_et_doublons(self):
        assert clean_values(["Rouge", " ", "rouge", "Vert"]) == ["Rouge", "Vert"]

    def test_conserve_l_ordre(self):
        assert clean_values(["B", "A", "C"]) == ["B", "A", "C"]


class TestResolveAttributes:
    def test_reutilise_une_propriete_existante_sans_accent(self):
        resolved = resolve_attributes(
            [AttributeDraft(name="epaisseur")], [COULEUR, EPAISSEUR]
        )
        assert len(resolved) == 1
        assert resolved[0].property_id == EPAISSEUR.id
        assert resolved[0].name == "Épaisseur"

    def test_cree_une_propriete_inconnue(self):
        resolved = resolve_attributes([AttributeDraft(name="Finition")], [COULEUR])
        assert resolved[0].property_id is None
        assert resolved[0].name == "Finition"

    def test_cible_par_identifiant(self):
        resolved = resolve_attributes(
            [AttributeDraft(property_id=COULEUR.id, values=("Bleu",))], [COULEUR]
        )
        assert resolved[0].property_id == COULEUR.id
        assert resolved[0].name == "Couleur"
        assert resolved[0].values_to_add == ["Bleu"]

    def test_fusionne_deux_lignes_de_la_meme_propriete(self):
        resolved = resolve_attributes(
            [
                AttributeDraft(name="Couleur", values=("Rouge",)),
                AttributeDraft(property_id=COULEUR.id, values=("rouge", "Vert")),
            ],
            [COULEUR],
        )
        assert len(resolved) == 1
        assert resolved[0].values_to_add == ["Rouge", "Vert"]

    def test_conserve_l_ordre_de_declaration(self):
        resolved = resolve_attributes(
            [AttributeDraft(name="Finition"), AttributeDraft(name="Couleur")],
            [COULEUR],
        )
        assert [item.name for item in resolved] == ["Finition", "Couleur"]
        assert [item.position for item in resolved] == [0, 1]

    def test_identifiant_inconnu_refuse(self):
        with pytest.raises(ValueError, match="introuvable"):
            resolve_attributes([AttributeDraft(property_id=999)], [COULEUR])

    def test_ligne_sans_nom_refusee(self):
        with pytest.raises(ValueError, match="nom"):
            resolve_attributes([AttributeDraft()], [COULEUR])

    def test_aucun_attribut(self):
        assert resolve_attributes([], [COULEUR]) == []
