"""
Types et règles de décision du canal de diffusion documentaire.

Ce module ne touche ni à la base ni au réseau : il décide **ce qui est
possible** (envoi réel ou repli manuel) à partir de la configuration et des
coordonnées du destinataire. C'est ce qui garantit qu'une installation non
configurée reste utilisable : on retombe alors sur « télécharger le PDF et
envoyer soi-même ».
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

Channel = Literal["email", "whatsapp"]
SendMode = Literal["send", "manual"]


@dataclass(frozen=True)
class SendPlan:
    """Décision d'envoi pour un document et un canal.

    - ``mode = "send"``   : un canal est configuré, l'ERP peut envoyer ;
    - ``mode = "manual"`` : il faut télécharger le PDF et envoyer soi-même.
    """

    channel: Channel
    mode: SendMode
    #: Motif technique du repli (``email_not_configured``, ``invalid_phone``…).
    reason: str | None = None
    #: Message lisible par l'utilisateur, affiché dans le dialogue.
    message: str | None = None
    #: Mode d'envoi WhatsApp : ``free`` (fenêtre ouverte) ou ``template``.
    whatsapp_mode: str | None = None
    #: Nom du template à utiliser le cas échéant.
    template: str | None = None

    @property
    def can_send(self) -> bool:
        return self.mode == "send"


@dataclass(frozen=True)
class DeliveryResult:
    """Résultat d'une tentative d'envoi."""

    status: str
    provider_ref: str | None = None
    error: str | None = None
    detail: str | None = None


class DocumentChannel(Protocol):
    """Contrat minimal d'un canal d'envoi."""

    name: str

    async def send(self, *, recipient: str, subject: str, body: str, pdf: bytes) -> DeliveryResult:
        ...


FALLBACK_MESSAGES: dict[str, str] = {
    "email_not_configured": (
        "L'envoi d'e-mails n'est pas encore configuré. Téléchargez le PDF et "
        "envoyez-le depuis votre messagerie."
    ),
    "missing_email": (
        "Ce client n'a pas d'adresse e-mail enregistrée. Complétez sa fiche ou "
        "téléchargez le PDF pour l'envoyer vous-même."
    ),
    "whatsapp_not_configured": (
        "WhatsApp n'est pas encore connecté. Téléchargez le PDF et envoyez-le "
        "depuis WhatsApp."
    ),
    "missing_phone": (
        "Ce client n'a pas de numéro de téléphone. Complétez sa fiche ou "
        "téléchargez le PDF."
    ),
    "invalid_phone": (
        "Le numéro de ce client n'est pas un numéro international valide. "
        "Corrigez-le dans sa fiche ou envoyez le PDF manuellement."
    ),
    "missing_opt_in": (
        "Ce client n'a pas encore donné son accord pour WhatsApp. Enregistrez "
        "son consentement dans sa fiche, ou envoyez le PDF manuellement."
    ),
    "template_missing": (
        "La fenêtre de 24 h est fermée et aucun modèle WhatsApp n'est approuvé. "
        "Téléchargez le PDF et envoyez-le manuellement."
    ),
}


def build_send_plan(
    channel: Channel,
    *,
    email_configured: bool,
    whatsapp_configured: bool,
    recipient_email: str | None,
    recipient_phone: str | None,
    inbound_window_open: bool,
    template_name: str | None,
    whatsapp_consent: bool = True,
) -> SendPlan:
    """Décide entre envoi réel et repli manuel.

    Les arguments sont volontairement explicites (aucun accès aux réglages) :
    le dispatch réel se charge de les collecter.
    """
    if channel == "email":
        if not email_configured:
            return _manual("email", "email_not_configured")
        if not (recipient_email or "").strip():
            return _manual("email", "missing_email")
        return SendPlan(channel="email", mode="send")

    # --- WhatsApp ------------------------------------------------------- #
    if not whatsapp_configured:
        return _manual("whatsapp", "whatsapp_not_configured")
    if not whatsapp_consent:
        return _manual("whatsapp", "missing_opt_in")
    if not (recipient_phone or "").strip():
        return _manual("whatsapp", "missing_phone")
    if not recipient_phone.startswith("+"):
        return _manual("whatsapp", "invalid_phone")
    if inbound_window_open:
        return SendPlan(channel="whatsapp", mode="send", whatsapp_mode="free")
    if template_name:
        return SendPlan(
            channel="whatsapp",
            mode="send",
            whatsapp_mode="template",
            template=template_name,
        )
    return _manual("whatsapp", "template_missing")


def _manual(channel: Channel, reason: str) -> SendPlan:
    return SendPlan(
        channel=channel,
        mode="manual",
        reason=reason,
        message=FALLBACK_MESSAGES.get(reason, "Envoi impossible : utilisez le PDF."),
    )
