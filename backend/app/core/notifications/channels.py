"""Canaux de diffusion documentaire — e-mail (SMTP) et WhatsApp Cloud API."""
from __future__ import annotations

import logging
import smtplib
from datetime import datetime
from email.message import EmailMessage

from app.core.config import settings
from app.core.notifications.base import DeliveryResult

logger = logging.getLogger(__name__)


class EmailChannel:
    """Envoi par SMTP.

    En mode ``mail_dry_run`` (par défaut en développement), le message est
    écrit dans ``backend/logs/`` au lieu d'être expédié : la fonctionnalité est
    donc testable sans serveur SMTP, sans rien simuler à la main.
    """

    name = "email"

    def __init__(self, config) -> None:
        """`config` : `CommunicationConfig` résolu (base + environnement)."""
        self.config = config

    def _build_message(
        self, *, recipient: str, subject: str, body: str, pdf: bytes
    ) -> EmailMessage:
        message = EmailMessage()
        sender = self.config.smtp_from or "no-reply@localhost"
        if self.config.smtp_from_name:
            message["From"] = f"{self.config.smtp_from_name} <{sender}>"
        else:
            message["From"] = sender
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)
        if pdf:
            message.add_attachment(
                pdf,
                maintype="application",
                subtype="pdf",
                filename="document.pdf",
            )
        return message

    async def send(
        self, *, recipient: str, subject: str, body: str, pdf: bytes
    ) -> DeliveryResult:
        import anyio

        message = self._build_message(
            recipient=recipient, subject=subject, body=body, pdf=pdf
        )

        if settings.mail_dry_run:
            return await anyio.to_thread.run_sync(self._write_dry_run, message, recipient)

        return await anyio.to_thread.run_sync(self._smtp_send, message, recipient)

    # ------------------------------------------------------------------ #
    def _write_dry_run(self, message: EmailMessage, recipient: str) -> DeliveryResult:
        from pathlib import Path

        logs_dir = Path(__file__).resolve().parents[3] / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = logs_dir / f"mail-{stamp}-{abs(hash(recipient)) % 100000}.eml"
        target.write_bytes(bytes(message))
        logger.info("E-mail simulé (mail_dry_run) : %s", target)
        return DeliveryResult(status="sent", provider_ref=f"dry-run:{target.name}")

    def _smtp_send(self, message: EmailMessage, recipient: str) -> DeliveryResult:
        try:
            with smtplib.SMTP(
                self.config.smtp_host,
                self.config.smtp_port,
                timeout=settings.email_timeout_seconds,
            ) as client:
                if self.config.smtp_tls:
                    client.starttls()
                if self.config.smtp_user and self.config.smtp_password:
                    client.login(self.config.smtp_user, self.config.smtp_password)
                client.send_message(message)
            return DeliveryResult(status="sent")
        except Exception as exc:  # noqa: BLE001 — journalisée puis remontée
            logger.warning("Échec d'envoi e-mail vers %s : %s", recipient, exc)
            return DeliveryResult(status="failed", error=str(exc))


class WhatsAppCloudChannel:
    """Envoi par WhatsApp Cloud API (Meta).

    Deux chemins, selon la fenêtre de service de 24 h :

    - **fenêtre ouverte** : message libre ``type=document`` (PDF téléversé) ;
    - **fenêtre fermée** : ``type=template`` approuvé portant le document.

    Aucun appel n'est effectué si ``settings.whatsapp_configured`` est faux :
    le dispatch a déjà basculé sur le repli manuel.
    """

    name = "whatsapp"

    def __init__(self, config) -> None:
        """`config` : `CommunicationConfig` résolu (base + environnement)."""
        self.config = config

    def _base_url(self) -> str:
        return (
            f"https://graph.facebook.com/{settings.wa_api_version}/"
            f"{self.config.wa_phone_number_id}"
        )

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.wa_access_token}",
            "Content-Type": "application/json",
        }

    async def _upload_media(self, pdf: bytes, filename: str) -> str | None:
        """Téléverse le PDF et renvoie son ``media_id`` (None si échec)."""
        import httpx

        data = {"messaging_product": "whatsapp", "type": "application/pdf"}
        files = {"file": (filename, pdf, "application/pdf")}
        async with httpx.AsyncClient(timeout=settings.wa_timeout_seconds) as client:
            response = await client.post(
                f"{self._base_url()}/media",
                headers={"Authorization": f"Bearer {self.config.wa_access_token}"},
                data=data,
                files=files,
            )
            response.raise_for_status()
            return response.json().get("id")

    async def _post_message(self, payload: dict) -> str | None:
        import httpx

        async with httpx.AsyncClient(timeout=settings.wa_timeout_seconds) as client:
            response = await client.post(
                f"{self._base_url()}/messages", headers=self._headers(), json=payload
            )
            response.raise_for_status()
            data = response.json()
        return (data.get("messages") or [{}])[0].get("id")

    async def send(
        self,
        *,
        recipient: str,
        subject: str,
        body: str,
        pdf: bytes,
        mode: str = "free",
        template: str | None = None,
        filename: str = "document.pdf",
    ) -> DeliveryResult:
        to = recipient.lstrip("+")
        try:
            if mode == "template" and template:
                payload = {
                    "messaging_product": "whatsapp",
                    "to": to,
                    "type": "template",
                    "template": {
                        "name": template,
                        "language": {"code": self.config.wa_template_lang},
                        "components": [
                            {
                                "type": "body",
                                "parameters": [{"type": "text", "text": subject}],
                            }
                        ],
                    },
                }
                return DeliveryResult(status="sent", provider_ref=await self._post_message(payload))

            media_id = await self._upload_media(pdf, filename) if pdf else None
            if media_id:
                payload = {
                    "messaging_product": "whatsapp",
                    "to": to,
                    "type": "document",
                    "document": {"id": media_id, "filename": filename, "caption": body[:1024]},
                }
            else:
                payload = {
                    "messaging_product": "whatsapp",
                    "to": to,
                    "type": "text",
                    "text": {"body": body[:4096]},
                }
            return DeliveryResult(status="sent", provider_ref=await self._post_message(payload))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Échec d'envoi WhatsApp vers %s : %s", recipient, exc)
            return DeliveryResult(status="failed", error=str(exc))

