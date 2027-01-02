"""État du poste relais, tenu en mémoire et chargé depuis ``relay_links``.

Sur un serveur, ``active()`` est toujours faux : seul le réglage
d'installation ``RELAY_MODE`` fait d'un ERP un poste relais.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.core.config import settings

#: Plage d'identifiants des fiches créées par un poste : rang × 10 millions.
SLOT_SIZE = 10_000_000
#: Dernier rang dont la plage reste sous ``LOCAL_BASE``.
MAX_SLOT = 190
#: Lignes de détail créées sur le poste : identifiants provisoires, jamais
#: envoyés (le serveur attribue les siens).
LOCAL_BASE = 2_000_000_000


@dataclass
class Link:
    server_url: str
    token: str
    relay_id: int
    relay_name: str
    slot: int
    company_id: int
    agency_id: int
    agency_name: str
    last_contact_at: datetime | None = None
    last_sync_at: datetime | None = None
    last_error: str | None = None


link: Link | None = None
#: Dernier échange réussi ou non ; inconnu (``False``) au démarrage.
online: bool = False


def is_relay() -> bool:
    """Cet ERP est-il installé comme poste relais ?"""
    return settings.relay_mode


def active() -> bool:
    """Poste relais rattaché à un serveur."""
    return settings.relay_mode and link is not None
