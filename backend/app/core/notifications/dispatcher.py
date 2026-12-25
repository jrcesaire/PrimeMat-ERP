"""
Dispatch documentaire : décide, envoie, journalise.

Point d'entrée unique utilisé par les routes (`POST /invoices/{id}/send`).
Principe : **jamais de blocage**. Si un canal n'est pas configuré (ou si le
client n'a ni e-mail ni numéro valide), le dispatch renvoie un plan « manuel »
et l'interface propose le téléchargement du PDF.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.core.models.document_delivery import DocumentDelivery
from app.core.notifications.base import SendPlan, build_send_plan
from app.core.notifications.channels import EmailChannel, WhatsAppCloudChannel
from app.core.notifications.window import whatsapp_window_state
from app.shared.phone import normalize_phone

logger = logging.getLogger(__name__)


@dataclass
class DispatchOutcome:
    """Résultat renvoyé à l'API."""

    plan: SendPlan
    recipient: str | None
    subject: str
    body: str
    delivery: DocumentDelivery | None = None


class DocumentDispatcher:
    """Orchestre l'envoi d'un document commercial."""

    def __init__(self, session):
        self.session = session
        #: Configuration des canaux (résolue en base + environnement).
        self._config = None

    async def _sync_config(self):
        """Charge la configuration des communications et l'applique au processus."""
        from app.core.notifications.config import load_communication_config

        self._config = await load_communication_config(self.session)
        return self._config

    # ------------------------------------------------------------------ #
    # Message par défaut
    # ------------------------------------------------------------------ #
    @staticmethod
    def _subject(doc_label: str, reference: str, company_name: str | None) -> str:
        prefix = f"{company_name} — " if company_name else ""
        return f"{prefix}{doc_label} {reference}"

    @staticmethod
    def _body(
        partner_name: str, doc_label: str, reference: str, amount: str,
        extra: str | None = None,
    ) -> str:
        addition = f"{extra}\n\n" if extra else ""
        return (
            f"Bonjour {partner_name},\n\n"
            f"Veuillez trouver ci-joint votre {doc_label} {reference} "
            f"d'un montant de {amount}.\n\n"
            f"{addition}"
            "Nous restons à votre disposition pour toute question.\n\n"
            "Cordialement,"
        )

    @staticmethod
    def _format_amount(value: float, currency: str | None) -> str:
        rounded = f"{float(value or 0):,.0f}".replace(",", " ")
        return f"{rounded} {currency or 'FCFA'}"

    # ------------------------------------------------------------------ #
    # Envoi d'une facture
    # ------------------------------------------------------------------ #
    async def send_invoice(
        self,
        invoice,
        *,
        channel: str,
        message: str | None = None,
        user_id: int | None = None,
        send: bool = True,
        template_name: str | None = None,
    ) -> DispatchOutcome:
        """Prépare (et envoie) une facture.

        ``send=False`` crée seulement la ligne `queued` : l'envoi est alors
        délégué à la tâche Celery (`send_document_delivery`).

        ``template_name`` permet de viser un autre modèle que celui de l'envoi
        de facture — utilisé par les relances (lot L5), qui ont leur propre
        modèle hors fenêtre de 24 h.
        """
        from app.modules.crm.models.partner import Partner

        partner = await self.session.get(Partner, invoice.partner_id)
        if partner is None:
            raise ValueError("Client introuvable pour cette facture")

        await self._sync_config()

        phone = normalize_phone(partner.phone, settings.wa_default_country)
        window = whatsapp_window_state(partner.last_inbound_at)
        consent = bool(partner.whatsapp_opt_in_at or partner.last_inbound_at)

        plan = build_send_plan(
            channel,  # type: ignore[arg-type]
            email_configured=settings.email_configured,
            whatsapp_configured=settings.whatsapp_configured,
            recipient_email=partner.email,
            recipient_phone=phone.value,
            inbound_window_open=window.is_open,
            template_name=template_name or settings.wa_template_invoice,
            whatsapp_consent=consent,
        )

        subject = self._subject("Facture", invoice.reference, None)
        body = message or self._body(
            partner.name,
            "facture",
            invoice.reference,
            self._format_amount(invoice.amount_total, invoice.currency_code),
        )
        recipient = partner.email if channel == "email" else phone.value
        outcome = DispatchOutcome(plan=plan, recipient=recipient, subject=subject, body=body)

        if not plan.can_send:
            logger.info(
                "Envoi manuel requis (facture %s, canal %s) : %s",
                invoice.reference,
                channel,
                plan.reason,
            )
            return outcome

        pdf = await self._render_invoice_pdf(invoice.id)

        delivery = DocumentDelivery(
            doc_type="invoice",
            doc_id=invoice.id,
            channel=channel,
            mode=plan.whatsapp_mode or channel,
            recipient=recipient,
            subject=subject,
            message=body,
            status="queued",
            provider="smtp" if channel == "email" else "whatsapp_cloud",
            window_state=window.state,
            template_name=plan.template,
            company_id=invoice.company_id,
            created_by=user_id,
        )
        self.session.add(delivery)
        await self.session.flush()

        if not send:
            # Mode asynchrone : la ligne `queued` est commitée par l'appelant,
            # puis la tâche Celery reprend l'envoi (voir document_tasks).
            outcome.delivery = delivery
            return outcome

        result = await self._send(
            plan=plan,
            recipient=recipient,
            subject=subject,
            body=body,
            pdf=pdf,
            reference=invoice.reference,
        )

        delivery.status = result.status
        delivery.provider_ref = result.provider_ref
        delivery.error = result.error
        outcome.delivery = delivery
        return outcome

    # ------------------------------------------------------------------ #
    async def _send(self, *, plan, recipient, subject, body, pdf, reference: str):
        """Appelle le canal retenu et renvoie un `DeliveryResult`."""
        config = self._config or await self._sync_config()
        if plan.channel == "email":
            return await EmailChannel(config).send(
                recipient=recipient, subject=subject, body=body, pdf=pdf
            )
        return await WhatsAppCloudChannel(config).send(
            recipient=recipient,
            subject=subject,
            body=body,
            pdf=pdf,
            mode=plan.whatsapp_mode or "free",
            template=plan.template,
            filename=f"{reference}.pdf",
        )

    @staticmethod
    async def _render_invoice_pdf(invoice_id: int) -> bytes:
        """Génère (ou relit) le PDF de la facture via le moteur documentaire."""
        from app.core.documents.engine import DocumentEngine

        path = await DocumentEngine().arender_invoice(invoice_id)
        return Path(path).read_bytes()


    # ------------------------------------------------------------------ #
    # Envoi d'un devis
    #
    # Même mécanique que la facture ; la duplication est assumée pour rester
    # lisible (les deux documents diffèrent par leur libellé, leur rendu PDF et
    # leur `doc_type`). Une factorisation commune viendra avec les bons de
    # commande et de livraison.
    # ------------------------------------------------------------------ #
    async def send_quote(
        self,
        quote,
        *,
        channel: str,
        message: str | None = None,
        online_url: str | None = None,
        user_id: int | None = None,
        send: bool = True,
    ) -> DispatchOutcome:
        """Prépare (et envoie) un devis. ``send=False`` : création seule.

        ``online_url`` : page publique où le client consulte et valide le devis.
        """
        from app.modules.crm.models.partner import Partner

        partner = await self.session.get(Partner, quote.partner_id)
        if partner is None:
            raise ValueError("Client introuvable pour ce devis")

        await self._sync_config()

        phone = normalize_phone(partner.phone, settings.wa_default_country)
        window = whatsapp_window_state(partner.last_inbound_at)
        consent = bool(partner.whatsapp_opt_in_at or partner.last_inbound_at)

        plan = build_send_plan(
            channel,  # type: ignore[arg-type]
            email_configured=settings.email_configured,
            whatsapp_configured=settings.whatsapp_configured,
            recipient_email=partner.email,
            recipient_phone=phone.value,
            inbound_window_open=window.is_open,
            template_name=settings.wa_template_invoice,
            whatsapp_consent=consent,
        )

        subject = self._subject("Devis", quote.reference, None)
        online = (
            f"Vous pouvez le consulter et le valider en ligne :\n{online_url}"
            if online_url else None
        )
        body = f"{message}\n\n{online}" if message and online else message or self._body(
            partner.name,
            "devis",
            quote.reference,
            self._format_amount(quote.amount_total, quote.currency_code),
            online,
        )
        recipient = partner.email if channel == "email" else phone.value
        outcome = DispatchOutcome(plan=plan, recipient=recipient, subject=subject, body=body)

        if not plan.can_send:
            logger.info(
                "Envoi manuel requis (devis %s, canal %s) : %s",
                quote.reference,
                channel,
                plan.reason,
            )
            return outcome

        pdf = await self._render_quote_pdf(quote.id)

        delivery = DocumentDelivery(
            doc_type="quote",
            doc_id=quote.id,
            channel=channel,
            mode=plan.whatsapp_mode or channel,
            recipient=recipient,
            subject=subject,
            message=body,
            status="queued",
            provider="smtp" if channel == "email" else "whatsapp_cloud",
            window_state=window.state,
            template_name=plan.template,
            company_id=quote.company_id,
            created_by=user_id,
        )
        self.session.add(delivery)
        await self.session.flush()

        if not send:
            outcome.delivery = delivery
            return outcome

        result = await self._send(
            plan=plan,
            recipient=recipient,
            subject=subject,
            body=body,
            pdf=pdf,
            reference=quote.reference,
        )

        delivery.status = result.status
        delivery.provider_ref = result.provider_ref
        delivery.error = result.error
        outcome.delivery = delivery
        return outcome

    @staticmethod
    async def _render_quote_pdf(quote_id: int) -> bytes:
        """Génère (ou relit) le PDF du devis via le moteur documentaire."""
        from app.core.documents.engine import DocumentEngine

        path = await DocumentEngine().arender_quote(quote_id)
        return Path(path).read_bytes()


    # ------------------------------------------------------------------ #
    # Reprise asynchrone (file Celery)
    # ------------------------------------------------------------------ #
    async def send_delivery_by_id(self, delivery_id: int) -> str:
        """Reprend un envoi `queued` — appelé par la tâche Celery.

        L'envoi repart des données **stockées** dans le journal (canal,
        destinataire, message, modèle) : la tâche n'a donc pas besoin de
        reconstruire le document, seulement de régénérer son PDF.
        """
        delivery = await self.session.get(DocumentDelivery, delivery_id)
        if delivery is None:
            logger.warning("Envoi %s introuvable", delivery_id)
            return "missing"
        if delivery.status not in {"queued", "failed"}:
            # Déjà traité (retry concurrent) : on ne renvoie pas deux fois.
            return delivery.status

        await self._sync_config()
        pdf = await self._render_pdf_for(delivery.doc_type, delivery.doc_id)

        plan = SendPlan(
            channel=delivery.channel,  # type: ignore[arg-type]
            mode="send",
            whatsapp_mode="template" if delivery.template_name else "free",
            template=delivery.template_name,
        )
        result = await self._send(
            plan=plan,
            recipient=delivery.recipient or "",
            subject=delivery.subject or "",
            body=delivery.message or "",
            pdf=pdf,
            reference=f"document-{delivery.doc_id}",
        )

        delivery.status = result.status
        delivery.provider_ref = result.provider_ref
        delivery.error = result.error
        return delivery.status

    @staticmethod
    async def _render_pdf_for(doc_type: str, doc_id: int) -> bytes:
        """PDF du document, quel que soit son type."""
        from app.core.documents.engine import DocumentEngine

        engine = DocumentEngine()
        if doc_type == "invoice":
            path = await engine.arender_invoice(doc_id)
        elif doc_type == "quote":
            path = await engine.arender_quote(doc_id)
        else:
            raise ValueError(f"Type de document non pris en charge : {doc_type}")
        return Path(path).read_bytes()

