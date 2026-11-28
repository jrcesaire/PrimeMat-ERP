"""
Fenêtre de service WhatsApp (24 h).

Meta autorise un **message libre** (texte + document) uniquement dans les
24 heures qui suivent le dernier message **entrant** du destinataire. Au-delà,
seul un *template* approuvé est accepté.

Cette règle conditionne tout l'envoi : sans elle, l'ERP enverrait des messages
que l'API refuserait. La fonction est volontairement pure pour être testée avec
des dates fixes.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

#: Durée de la fenêtre de service.
WINDOW = timedelta(hours=24)


@dataclass(frozen=True)
class WindowState:
    """État de la fenêtre pour un destinataire.

    ``state`` : ``open`` (message libre autorisé), ``closed`` (template requis)
    ou ``unknown`` (aucun message entrant connu : template requis).
    """

    state: str
    remaining: timedelta | None = None

    @property
    def is_open(self) -> bool:
        return self.state == "open"

    @property
    def needs_template(self) -> bool:
        return self.state != "open"

    def remaining_hours(self) -> int:
        """Heures restantes, arrondies au supérieur (0 si fermée)."""
        if not self.remaining:
            return 0
        return max(0, int(-(-self.remaining.total_seconds() // 3600)))


def whatsapp_window_state(
    last_inbound_at: datetime | None,
    now: datetime | None = None,
) -> WindowState:
    """Calcule l'état de la fenêtre à partir du dernier message entrant.

    Les dates naïves sont interprétées en UTC (les modèles stockent des
    horodatages UTC, cf. ``datetime.utcnow`` du projet).
    """
    if last_inbound_at is None:
        return WindowState("unknown")

    current = now or datetime.now(timezone.utc)
    if last_inbound_at.tzinfo is None:
        last_inbound_at = last_inbound_at.replace(tzinfo=timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)

    remaining = WINDOW - (current - last_inbound_at)
    if remaining <= timedelta(0):
        return WindowState("closed")
    return WindowState("open", remaining)


def window_label(state: WindowState) -> str:
    """Libellé destiné à l'interface (français)."""
    if state.is_open:
        return f"Fenêtre ouverte — expire dans {state.remaining_hours()} h"
    if state.state == "closed":
        return "Fenêtre fermée — un modèle approuvé sera utilisé"
    return "Aucun message entrant — un modèle approuvé sera utilisé"
