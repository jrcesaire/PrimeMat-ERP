"""Canaux d'envoi des documents (e-mail, WhatsApp).

Le socle est volontairement **facultatif** : sans configuration, l'ERP ne
bloque rien et propose le téléchargement du PDF. Voir `base.build_send_plan`.
"""
from app.core.notifications.base import (
    DeliveryResult,
    SendPlan,
    build_send_plan,
)
from app.core.notifications.window import WindowState, whatsapp_window_state, window_label

__all__ = [
    "DeliveryResult",
    "SendPlan",
    "build_send_plan",
    "WindowState",
    "whatsapp_window_state",
    "window_label",
]