"""Mode « sans internet » d'un poste relais.

Un poste relais fait tourner l'ERP d'une succursale pendant une coupure. Les
numéros qu'il émet alors suivent une composition à part : ils ne peuvent pas
entrer en collision avec ceux du serveur, qui continue de numéroter.

Le serveur n'active jamais ce mode ; le poste relais le posera pour la durée de
la coupure.
"""
from __future__ import annotations

from contextvars import ContextVar

_offline: ContextVar[bool] = ContextVar("offline_mode", default=False)


def set_offline(value: bool) -> None:
    """Active ou coupe le mode sans internet du contexte courant."""
    _offline.set(value)


def is_offline() -> bool:
    return _offline.get()
