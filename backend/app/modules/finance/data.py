"""Catégories de dépenses proposées par défaut et règles de choix des comptes."""
from __future__ import annotations

#: (groupe, nom, compte de charge). Un compte absent du référentiel de
#: l'entreprise est remplacé par son compte principal (658200 → 658000).
DEFAULT_CATEGORIES: list[tuple[str, str, str]] = [
    ("Eau, énergie et carburant", "Eau", "605100"),
    ("Eau, énergie et carburant", "Électricité", "605200"),
    ("Eau, énergie et carburant", "Carburant", "605300"),
    ("Fournitures", "Fournitures de bureau", "605500"),
    ("Fournitures", "Produits d'entretien", "605400"),
    ("Fournitures", "Petit matériel et outillage", "605600"),
    ("Transports et déplacements", "Transport sur ventes", "612000"),
    ("Transports et déplacements", "Transport du personnel", "614000"),
    ("Transports et déplacements", "Voyages et déplacements", "618100"),
    ("Transports et déplacements", "Missions", "638400"),
    ("Locaux et matériel", "Loyer de bâtiment", "622200"),
    ("Locaux et matériel", "Location de matériel", "622300"),
    ("Locaux et matériel", "Entretien des bâtiments", "624100"),
    ("Locaux et matériel", "Réparation de véhicules et matériel", "624200"),
    ("Locaux et matériel", "Maintenance", "624300"),
    ("Assurances", "Assurance multirisque", "625100"),
    ("Assurances", "Assurance des véhicules", "625200"),
    ("Services", "Téléphone", "628100"),
    ("Services", "Internet", "628800"),
    ("Services", "Logiciels et abonnements", "634300"),
    ("Services", "Publicité et communication", "627800"),
    ("Services", "Honoraires", "632400"),
    ("Services", "Personnel intérimaire", "637100"),
    ("Services", "Frais bancaires", "631800"),
    ("Impôts et taxes", "Patente et licences", "641200"),
    ("Impôts et taxes", "Vignettes et taxes sur véhicules", "646300"),
    ("Impôts et taxes", "Autres impôts et taxes", "641800"),
    ("Divers", "Réceptions", "638300"),
    ("Divers", "Cotisations professionnelles", "635100"),
    ("Divers", "Dons", "658200"),
    ("Divers", "Charges diverses", "658800"),
]

#: Anciennes catégories (valeur enregistrée) → nom de la nouvelle. « Salaires »
#: et « Achats » n'ont pas d'équivalent : ces charges passent par la paie et les
#: achats. « Eau / Électricité » confondait deux comptes : elle reste à préciser.
LEGACY_CATEGORIES: dict[str, str] = {
    "general": "Charges diverses",
    "transport": "Transport sur ventes",
    "loyer": "Loyer de bâtiment",
}

#: Comptes alimentés par un autre module : une dépense y ferait double emploi.
RESERVED_ACCOUNTS: dict[str, str] = {
    "601": "Achats", "602": "Achats", "603": "Stock",
    "661": "Paie", "662": "Paie", "663": "Paie", "664": "Paie", "666": "Paie",
    "654": "Immobilisations", "659": "écritures de clôture",
    "68": "Immobilisations", "69": "écritures de clôture",
}


def reserved_module(code: str) -> str | None:
    """Module qui alimente déjà ce compte, ou ``None`` s'il est libre."""
    for prefix, module in RESERVED_ACCOUNTS.items():
        if code.startswith(prefix):
            return module
    return None


def vat_account(charge_account: str) -> str:
    """Compte de TVA récupérable correspondant à un compte de charge."""
    return {"60": "445200", "61": "445300"}.get(charge_account[:2], "445400")


#: Racine des comptes du plan admis pour chaque nature de trésorerie.
TREASURY_PREFIXES: dict[str, tuple[str, ...]] = {
    "cash": ("57",),
    "mobile_money": ("55",),
    "bank": ("51", "52", "53"),
}
