"""Catalogue des modèles de documents imprimés.

Un modèle est identifié par une **clé stable** enregistrée dans les paramètres
(`doc_invoice_template`). Le libellé affiché à l'utilisateur est distinct de la
clé : renommer un modèle commercialement ne casse donc pas les réglages déjà
enregistrés.

Un modèle est composé de **deux** gabarits :

* ``file``  — la facture elle-même (mise en page propre au modèle) ;
* ``socle`` — l'identité graphique commune (``_model_base*.html``), incluse par
  les devis, commandes, bons de livraison, reçus et bons de commande.

Choisir un modèle change donc **le moteur graphique de tous les documents**,
pas seulement la facture. Changer de modèle ne touche ni au contexte de données
ni au contenu des gabarits : seul le CSS de socle et la mise en page de la
facture changent.
"""
from __future__ import annotations

#: Clé du paramètre qui porte le modèle de document choisi.
INVOICE_TEMPLATE_SETTING = "doc_invoice_template"

#: Modèle appliqué quand rien n'est configuré (comportement historique).
DEFAULT_INVOICE_TEMPLATE = "modele_1"

#: Nom logique du socle inclus par les gabarits de documents.
#: Le moteur le remplace, au rendu, par le socle du modèle actif (voir
#: ``DocumentEngine``) : aucun gabarit n'a donc à connaître le modèle.
SOCLE_ALIAS = "_model_base.html"

#: Modèles disponibles : clé → libellé, gabarits, description courte.
INVOICE_TEMPLATES: dict[str, dict[str, str]] = {
    "modele_1": {
        "label": "Modèle 1",
        "file": "invoice.html",
        "socle": "_model_base.html",
        "description": (
            "Modèle historique : bandeau bleu pleine largeur, tableau zébré, "
            "méta à droite. C'est aussi l'identité des devis, bons de livraison "
            "et reçus."
        ),
    },
    "modele_2": {
        "label": "Modèle 2",
        "file": "invoice_modele_2.html",
        "socle": "_model_base_modele_2.html",
        "description": (
            "Modèle épuré : filets fins, bandeau d'en-tête discret, tableau "
            "bordé et bloc de totaux à filets. Appliqué aussi aux devis, bons "
            "de livraison et reçus."
        ),
    },
    "modele_3": {
        "label": "Modèle 3",
        "file": "invoice_modele_3.html",
        "socle": "_model_base_modele_3.html",
        "description": (
            "Reprise de vos factures actuelles : bandeau crème à découpe courbe, "
            "titre orange, libellés bleus et conditions de vente en pied de page. "
            "Appliqué aussi aux devis, bons de livraison et reçus."
        ),
    },
}

#: Modèles dont les devis s'impriment avec leur mise en page de départ de
#: l'éditeur (``design_presets.py``) et non avec ``quote.html``.
QUOTE_PRESETS = {INVOICE_TEMPLATES["modele_3"]["socle"]: "modele_3"}


def invoice_template_key(raw: object) -> str:
    """Clé de modèle valide ; retombe sur le modèle par défaut si inconnue.

    Un réglage illisible (modèle supprimé, valeur vide) ne doit jamais empêcher
    l'impression d'une facture : on imprime le modèle par défaut.
    """
    key = (raw or "").strip() if isinstance(raw, str) else ""
    return key if key in INVOICE_TEMPLATES else DEFAULT_INVOICE_TEMPLATE


def invoice_template_file(raw: object) -> str:
    """Nom du fichier gabarit à rendre pour la clé donnée."""
    return INVOICE_TEMPLATES[invoice_template_key(raw)]["file"]


def invoice_template_socle(raw: object) -> str:
    """Nom du socle CSS (identité commune) du modèle donné.

    C'est ce fichier que le moteur substitue à ``SOCLE_ALIAS`` au moment du
    rendu : devis, commandes, bons de livraison et reçus héritent ainsi du
    modèle choisi pour les factures.
    """
    return INVOICE_TEMPLATES[invoice_template_key(raw)]["socle"]


def invoice_template_options() -> list[dict[str, str]]:
    """Liste prête à afficher dans les paramètres."""
    return [
        {
            "value": key,
            "label": meta["label"],
            "description": meta["description"],
            "socle": meta["socle"],
        }
        for key, meta in INVOICE_TEMPLATES.items()
    ]
