"""Définition unique d'une créance client.

Une facture est due tant qu'elle est comptabilisée et pas entièrement réglée.
Tableau de bord, Facturation, balance âgée et plafond de crédit s'appuient tous
sur ces statuts : le même montant s'affiche donc partout, ventes comptoir à
crédit comprises.
"""
from __future__ import annotations

from app.shared.enums import InvoiceStatus

#: Statuts d'une facture qui reste (au moins en partie) à encaisser.
RECEIVABLE_STATUSES: tuple[str, ...] = (
    InvoiceStatus.POSTED.value,
    InvoiceStatus.PARTIALLY_PAID.value,
)

#: En dessous, le reste dû n'est qu'un arrondi de calcul.
AMOUNT_EPSILON = 0.005
