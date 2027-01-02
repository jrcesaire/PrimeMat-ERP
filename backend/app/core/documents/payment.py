"""Informations de paiement imprimées sur les devis et les factures.

Les gabarits et l'éditeur passent tous par ``payment_info`` : le jour où un
opérateur de mobile money fournira un QR par document, il suffira de renseigner
``payment_details`` dans le contexte du document.
"""
from __future__ import annotations

from typing import Any

#: Clé d'un champ de modèle → (libellé, champs de ``Company.payment_info``).
PAYMENT_FIELDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "banque": ("Banque", ("bank_name",)),
    "titulaire": ("Titulaire", ("account_holder",)),
    "rib": ("RIB", ("rib",)),
    "iban": ("IBAN", ("iban",)),
    "swift": ("SWIFT", ("swift",)),
    "mobile_money": ("Mobile money", ("mobile_operator", "mobile_number")),
}

#: Aperçu d'un modèle tant que l'entreprise n'a rien renseigné.
_SAMPLE = {
    "bank_name": "Nom de la banque",
    "rib": "00000 00000 000000000000 00",
    "mobile_operator": "Opérateur",
    "mobile_number": "00 00 00 00 00",
    "qr": (
        "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E"
        "%3Crect x='2' y='2' width='96' height='96' fill='white' stroke='%23808080' "
        "stroke-width='2' stroke-dasharray='6 4'/%3E%3Ctext x='50' y='58' font-size='24' "
        "font-family='sans-serif' text-anchor='middle' fill='%23808080'%3EQR%3C/text%3E%3C/svg%3E"
    ),
}


def _details(data: dict[str, Any]) -> dict[str, Any]:
    fields = {
        key: " ".join(filter(None, (str(data.get(name) or "").strip() for name in names)))
        for key, (_, names) in PAYMENT_FIELDS.items()
    }
    return {
        "fields": fields,
        "lines": [(PAYMENT_FIELDS[key][0], value) for key, value in fields.items() if value],
        "qr": data.get("qr") or "",
    }


def payment_info(company: Any) -> dict[str, Any]:
    """Textes et QR de l'entreprise ; tout est vide si rien n'est renseigné."""
    return _details(getattr(company, "payment_info", None) or {})


def sample_payment_info(company: Any) -> dict[str, Any]:
    """Comme ``payment_info``, avec un exemple si l'entreprise n'a rien renseigné."""
    details = payment_info(company)
    return details if details["lines"] or details["qr"] else _details(_SAMPLE)
