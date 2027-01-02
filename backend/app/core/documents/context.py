"""
Constructeurs de contexte pour les documents.

Chaque méthode récupère les données métier nécessaires et les organise
en dictionnaire exploitable par les templates Jinja2.

Ces builders sont **indépendants** des modules métier :
ils utilisent le Session de la base de données mais ne dépendent
pas de l'import du module source (lazy imports).
"""
from __future__ import annotations

import logging
from typing import Any

from app.core.documents.naming import document_filename, document_title

logger = logging.getLogger(__name__)


def _naming(kind: str, reference: Any) -> dict[str, str]:
    """Clés de nommage d'un document : titre affiché + nom de fichier du PDF.

    Source unique de vérité partagée par les templates (``<title>``), la
    métadonnée ``/Title`` du PDF et l'en-tête ``Content-Disposition`` —
    voir :mod:`app.core.documents.naming`.
    """
    return {
        "doc_title": document_title(kind, reference),
        "doc_filename": document_filename(kind, reference),
    }


class ContextBuilder:
    """Construit les contextes de données pour les templates de documents."""

    @staticmethod
    async def _load_cgv(session: Any) -> str:
        """Charge le texte des CGV depuis les paramètres (vide si indisponible)."""
        try:
            from app.core.services.setting_service import SettingService

            svc = SettingService(session)
            return await svc.get("cgv_content", "") or ""
        except Exception:  # noqa: BLE001
            return ""

    @staticmethod
    async def _load_branch(session: Any, document: Any) -> Any:
        """Succursale émettrice du document ; ``None`` s'il vient du siège."""
        from app.core.models.company import Agency

        agency_id = getattr(document, "agency_id", None)
        agency = await session.get(Agency, agency_id) if agency_id else None
        return None if agency is None or agency.is_headquarters else agency

    @staticmethod
    async def _order_reference(session: Any, invoice: Any) -> str | None:
        """Numéro de la commande facturée, s'il y en a une."""
        if invoice is None or not invoice.order_id:
            return None
        from sqlalchemy import select

        from app.modules.sales.models.order import SalesOrder

        return await session.scalar(
            select(SalesOrder.reference).where(SalesOrder.id == invoice.order_id)
        )

    async def build_invoice_context(self, invoice_id: int) -> dict[str, Any]:
        """Contexte pour une facture."""
        from app.core.database import AsyncSessionLocal
        from app.modules.invoicing.models.invoice import Invoice, InvoiceLine
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Invoice)
                .options(
                    selectinload(Invoice.company),
                    selectinload(Invoice.partner),
                    selectinload(Invoice.salesperson),
                    selectinload(Invoice.lines).selectinload(InvoiceLine.cuts),
                )
                .where(Invoice.id == invoice_id)
            )
            invoice = result.scalar_one_or_none()
            branch = await self._load_branch(session, invoice)
            order_ref = await self._order_reference(session, invoice)

        if invoice is None:
            raise ValueError(f"Facture {invoice_id} introuvable")

        cgv = await ContextBuilder._load_cgv(session)
        # Modèle d'impression choisi dans les paramètres (repli sur le modèle 1).
        from app.core.documents.templates import invoice_template_file

        try:
            from app.core.documents.custom_templates import builtin_key
            from app.core.documents.templates import INVOICE_TEMPLATE_SETTING
            from app.core.services.setting_service import SettingService

            chosen = await builtin_key(
                session, await SettingService(session).get(INVOICE_TEMPLATE_SETTING, None)
            )
        except Exception:  # noqa: BLE001 — un réglage absent ne bloque pas l'impression
            chosen = None
        return {
            "invoice": invoice,
            "company": invoice.company, "branch": branch, "order_ref": order_ref,
            "partner": invoice.partner,
            "salesperson": invoice.salesperson,
            "lines": invoice.lines,
            "currency": getattr(invoice.company, "currency_code", "FCFA"),
            "document_type": "invoice",
            "invoice_template": invoice_template_file(chosen),
            "cgv": cgv,
            **_naming("invoice", invoice.reference),
        }

    async def build_quote_context(self, quote_id: int) -> dict[str, Any]:
        """Contexte pour un devis."""
        from app.core.database import AsyncSessionLocal
        from app.core.documents.custom_templates import quote_design
        from app.modules.sales.models.quote import Quote, QuoteLine
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Quote)
                .options(
                    selectinload(Quote.company),
                    selectinload(Quote.partner),
                    selectinload(Quote.salesperson),
                    selectinload(Quote.lines).selectinload(QuoteLine.cuts),
                )
                .where(Quote.id == quote_id)
            )
            quote = result.scalar_one_or_none()
            branch = await self._load_branch(session, quote)
            # Fallback : devis orphelin → commercial = créateur du document.
            salesperson = quote.salesperson if quote else None
            if quote is not None and salesperson is None and quote.created_by:
                from app.core.models.user import User

                salesperson = await session.get(User, quote.created_by)

        if quote is None:
            raise ValueError(f"Devis {quote_id} introuvable")

        cgv = await ContextBuilder._load_cgv(session)
        return {
            "quote": quote,
            "company": quote.company, "branch": branch,
            "partner": quote.partner,
            "salesperson": salesperson,
            "lines": quote.lines,
            "currency": getattr(quote.company, "currency_code", "FCFA"),
            "document_type": "quote",
            "cgv": cgv,
            "design": await quote_design(quote.company_id),
            **_naming("quote", quote.reference),
        }

    async def build_delivery_context(self, delivery_id: int) -> dict[str, Any]:
        """Contexte pour un bon de livraison (tout charge dans la session)."""
        from app.core.database import AsyncSessionLocal
        from app.modules.delivery.models.delivery import DeliveryNote, DeliveryLine
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(DeliveryNote)
                .options(
                    selectinload(DeliveryNote.company),
                    selectinload(DeliveryNote.partner),
                    selectinload(DeliveryNote.lines).selectinload(DeliveryLine.cuts),
                    selectinload(DeliveryNote.order),
                )
                .where(DeliveryNote.id == delivery_id)
            )
            delivery = result.scalar_one_or_none()
            if delivery is None:
                raise ValueError(f"Livraison {delivery_id} introuvable")

            company = delivery.company
            partner = delivery.partner
            lines = list(delivery.lines)
            # Prefetch les coupes + noms produits (evite les lazy-loads post-session)
            lines_data = []
            for line in lines:
                lines_data.append({
                    "obj": line,
                    "cuts": list(line.cuts) if hasattr(line, "cuts") else [],
                })
            order = delivery.order
            order_ref = order.reference if order else None

        return {
            "delivery": delivery,
            "company": company,
            "partner": partner,
            "lines": lines,
            "order_ref": order_ref,
            "currency": getattr(company, "currency_code", "FCFA") if company else "FCFA",
            "document_type": "delivery",
            **_naming("delivery", delivery.reference),
        }

    async def build_purchase_order_context(
        self,
        order_id: int,
        line_ids: list[int] | None = None,
        supplier_id: int | None = None,
    ) -> dict[str, Any]:
        """Contexte d'un bon de commande, limité au besoin à certaines lignes.

        Lève ``LookupError`` si le bon n'existe pas, ``ValueError`` si la
        sélection est invalide.
        """
        from app.core.database import AsyncSessionLocal
        from app.core.models.company import Company
        from app.modules.crm.models.partner import Partner
        from app.modules.purchases.models import PurchaseOrder
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(PurchaseOrder)
                .options(
                    selectinload(PurchaseOrder.supplier),
                    selectinload(PurchaseOrder.lines),
                )
                .where(PurchaseOrder.id == order_id)
            )
            order = result.scalar_one_or_none()
            if order is None:
                raise LookupError("Bon de commande introuvable.")
            company = await session.get(Company, order.company_id)
            supplier = order.supplier
            if supplier_id is not None:
                supplier = await session.get(Partner, supplier_id)
                if supplier is None:
                    raise ValueError("Fournisseur introuvable.")

        lines = sorted(order.lines, key=lambda line: line.id)
        if line_ids is not None:
            if set(line_ids) - {line.id for line in lines}:
                raise ValueError("Un produit choisi n'appartient pas à ce bon.")
            lines = [line for line in lines if line.id in line_ids]

        return {
            "order": order,
            "company": company,
            "supplier": supplier,
            "lines": lines,
            "currency": getattr(order, "currency_code", "FCFA"),
            "document_type": "purchase_order",
            **_naming("purchase_order", order.number),
        }

    # ------------------------------------------------------------------ #
    # Builders async (utilisables directement dans les endpoints FastAPI)
    # ------------------------------------------------------------------ #
    async def load_invoice(self, invoice_id: int) -> dict[str, Any]:
        """Charge le contexte d'une facture (async, pour endpoints)."""
        from app.core.database import AsyncSessionLocal
        from app.modules.invoicing.models.invoice import Invoice, InvoiceLine
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Invoice)
                .options(
                    selectinload(Invoice.company),
                    selectinload(Invoice.partner),
                    selectinload(Invoice.salesperson),
                    selectinload(Invoice.lines).selectinload(InvoiceLine.cuts),
                )
                .where(Invoice.id == invoice_id)
            )
            invoice = result.scalar_one_or_none()
            branch = await self._load_branch(session, invoice)
            order_ref = await self._order_reference(session, invoice)
            partner = invoice.partner if invoice else None
            company = invoice.company if invoice else None
            cgv = await ContextBuilder._load_cgv(session)

        if invoice is None:
            raise ValueError(f"Facture {invoice_id} introuvable")
        return {
            "doc": invoice, "invoice": invoice, "company": company, "branch": branch,
            "order_ref": order_ref,
            "partner": partner, "salesperson": invoice.salesperson, "lines": invoice.lines,
            "currency": getattr(company, "currency_code", "FCFA") if company else "FCFA",
            "document_type": "invoice",
            "cgv": cgv,
            **_naming("invoice", invoice.reference),
        }

    async def load_delivery(self, delivery_id: int) -> dict[str, Any]:
        """Charge le contexte d'un bon de livraison (async)."""
        from app.core.database import AsyncSessionLocal
        from app.modules.delivery.models.delivery import DeliveryLine, DeliveryNote
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(DeliveryNote)
                .options(
                    selectinload(DeliveryNote.company),
                    selectinload(DeliveryNote.partner),
                    selectinload(DeliveryNote.lines).selectinload(DeliveryLine.cuts),
                    selectinload(DeliveryNote.order),
                )
                .where(DeliveryNote.id == delivery_id)
            )
            note = result.scalar_one_or_none()
            company = note.company if note else None
            partner = note.partner if note else None

        if note is None:
            raise ValueError(f"Livraison {delivery_id} introuvable")
        return {
            "doc": note, "delivery": note, "company": company,
            "partner": partner, "lines": note.lines, "order": note.order,
            "currency": getattr(company, "currency_code", "FCFA") if company else "FCFA",
            "document_type": "delivery",
            **_naming("delivery", note.reference),
        }

    async def load_quote(self, quote_id: int) -> dict[str, Any]:
        """Charge le contexte d'un devis (async)."""
        from app.core.database import AsyncSessionLocal
        from app.core.documents.custom_templates import quote_design
        from app.modules.sales.models.quote import Quote, QuoteLine
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Quote)
                .options(
                    selectinload(Quote.company),
                    selectinload(Quote.partner),
                    selectinload(Quote.salesperson),
                    selectinload(Quote.lines).selectinload(QuoteLine.cuts),
                )
                .where(Quote.id == quote_id)
            )
            quote = result.scalar_one_or_none()
            branch = await self._load_branch(session, quote)
            partner = quote.partner if quote else None
            company = quote.company if quote else None
            cgv = await ContextBuilder._load_cgv(session)

        if quote is None:
            raise ValueError(f"Devis {quote_id} introuvable")
        return {
            "doc": quote, "quote": quote, "company": company, "branch": branch,
            "partner": partner, "salesperson": quote.salesperson, "lines": quote.lines,
            "currency": getattr(company, "currency_code", "FCFA") if company else "FCFA",
            "document_type": "quote",
            "cgv": cgv,
            "design": await quote_design(quote.company_id),
            **_naming("quote", quote.reference),
        }

    async def load_payment(self, payment_id: int) -> dict[str, Any]:
        """Charge le contexte d'un paiement (reçu)."""
        from app.core.database import AsyncSessionLocal
        from app.modules.payments.models.payment import Payment
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Payment)
                .options(
                    selectinload(Payment.invoice),
                    selectinload(Payment.partner),
                    selectinload(Payment.company),
                )
                .where(Payment.id == payment_id)
            )
            payment = result.scalar_one_or_none()
            partner = payment.partner if payment else None
            company = payment.company if payment else None

        if payment is None:
            raise ValueError(f"Paiement {payment_id} introuvable")
        invoice = payment.invoice
        if company is None and invoice is not None:
            company = invoice.company

        return {
            "doc": payment, "payment": payment, "partner": partner,
            "invoice": invoice, "company": company,
            "currency": getattr(invoice, "currency_code", "FCFA") if invoice else "FCFA",
            "document_type": "receipt",
            **_naming("receipt", payment.reference),
            "total": float(payment.amount),
            "acompte": float(invoice.paid_amount - payment.amount) if invoice else 0.0,
            "solde": float(invoice.amount_due) if invoice else 0.0,
        }

    @staticmethod
    def _pos_qr_payload(order: Any) -> str:
        """Contenu du QR du ticket POS : numéro de commande + date et heure."""
        created = getattr(order, "created_at", None)
        if created is not None:
            stamp = created.strftime("%d/%m/%Y %H:%M")
        else:
            od = getattr(order, "order_date", None)
            stamp = od.strftime("%d/%m/%Y") if od else ""
        return f"{order.reference} | {stamp}"

    async def load_pos(self, order_id: int) -> dict[str, Any]:
        """Charge le contexte d'une vente comptoir (ticket de caisse)."""
        from app.core.database import AsyncSessionLocal
        from app.modules.sales.models.order import SalesOrder
        from app.modules.sales.models.order import SalesOrderLine
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(SalesOrder)
                .options(
                    selectinload(SalesOrder.company),
                    selectinload(SalesOrder.partner),
                    selectinload(SalesOrder.lines).selectinload(SalesOrderLine.cuts),
                )
                .where(SalesOrder.id == order_id, SalesOrder.fulfillment_mode == "pos")
            )
            order = result.scalar_one_or_none()
            partner = order.partner if order else None
            company = order.company if order else None

            # Dernier reçu de la facture — montant reçu et monnaie rendue.
            amount_paid = 0.0
            amount_received = 0.0
            change_amount = 0.0
            if order is not None:
                from app.modules.invoicing.models.invoice import Invoice
                from app.modules.payments.models.payment import Payment

                inv_res = await session.execute(
                    select(Invoice)
                    .where(Invoice.order_id == order.id)
                    .order_by(Invoice.id.desc())
                    .limit(1)
                )
                invoice = inv_res.scalars().first()
                if invoice is not None:
                    pay_res = await session.execute(
                        select(Payment)
                        .where(Payment.invoice_id == invoice.id)
                        .order_by(Payment.id.desc())
                        .limit(1)
                    )
                    payment = pay_res.scalars().first()
                    if payment is not None:
                        amount_paid = float(payment.amount or 0)
                        change_amount = float(payment.change_amount or 0)
                        amount_received = amount_paid + change_amount

        if order is None:
            raise ValueError(f"Vente comptoir {order_id} introuvable")
        pos_url = ""
        try:
            from app.core.services.setting_service import SettingService

            setting_service = SettingService(session)
            pos_url = await setting_service.get("pos_ticket_url", "") or ""
        except Exception:
            pos_url = ""

        # QR code systématique : numéro de commande + date et heure
        qr_content = self._pos_qr_payload(order)
        qr_data_uri = ""
        try:
            import base64
            import io as _io

            import qrcode

            img = qrcode.make(qr_content)
            buf = _io.BytesIO()
            img.save(buf, format="PNG")
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            qr_data_uri = f"data:image/png;base64,{b64}"
        except Exception:  # noqa: BLE001
            qr_data_uri = ""

        return {
            "doc": order, "order": order, "company": company,
            "partner": partner, "lines": order.lines,
            "currency": getattr(company, "currency_code", "FCFA") if company else "FCFA",
            "document_type": "pos_ticket",
            **_naming("pos_ticket", order.reference),
            "total": float(order.amount_total or 0),
            "amount_paid": amount_paid,
            "amount_received": amount_received,
            "change_amount": change_amount,
            "pos_url": pos_url,
            "qr_data_uri": qr_data_uri,
        }

    async def load_payslip(self, payslip_id: int) -> dict[str, Any]:
        """Contexte pour un bulletin de paie."""
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        from app.core.database import AsyncSessionLocal
        from app.core.models.company import Company
        from app.modules.payroll.models.payslip import Payslip

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Payslip)
                .options(
                    selectinload(Payslip.employee),
                    selectinload(Payslip.contract),
                    selectinload(Payslip.structure),
                )
                .where(Payslip.id == payslip_id)
            )
            payslip = result.scalar_one_or_none()
            if payslip is None:
                raise ValueError(f"Bulletin {payslip_id} introuvable")
            company = (
                await session.get(Company, payslip.company_id)
                if payslip.company_id
                else None
            )
            groups: dict[str, list] = {}
            for line in payslip.lines:
                groups.setdefault(line.category_code or "AUTRE", []).append(line)

        return {
            "payslip": payslip,
            "employee": payslip.employee,
            "contract": payslip.contract,
            "structure": payslip.structure,
            "company": company,
            "lines": payslip.lines,
            "groups": groups,
            "currency": getattr(company, "currency_code", "XOF") if company else "XOF",
            "document_type": "payslip",
            **_naming("payslip", payslip.number),
        }

    async def load_cnps(self, company_id: int, period_id: int) -> dict[str, Any]:
        """Contexte pour le bordereau CNPS d'une période."""
        from app.core.database import AsyncSessionLocal
        from app.core.models.company import Company
        from app.modules.payroll.services.declaration_service import (
            PayrollDeclarationService,
        )

        async with AsyncSessionLocal() as session:
            data = await PayrollDeclarationService(session).cnps_bordereau(
                company_id, period_id
            )
            company = await session.get(Company, company_id) if company_id else None

        return {
            "declaration": data,
            "period": data["period"],
            "company": company,
            "currency": getattr(company, "currency_code", "XOF") if company else "XOF",
            "document_type": "cnps_return",
            **_naming("cnps_return", data["period"]["name"]),
        }

    async def load_its(self, company_id: int, period_id: int) -> dict[str, Any]:
        """Contexte pour l'état ITS d'une période."""
        from app.core.database import AsyncSessionLocal
        from app.core.models.company import Company
        from app.modules.payroll.services.declaration_service import (
            PayrollDeclarationService,
        )

        async with AsyncSessionLocal() as session:
            data = await PayrollDeclarationService(session).its_declaration(
                company_id, period_id
            )
            company = await session.get(Company, company_id) if company_id else None

        return {
            "declaration": data,
            "period": data["period"],
            "company": company,
            "currency": getattr(company, "currency_code", "XOF") if company else "XOF",
            "document_type": "its_return",
            **_naming("its_return", data["period"]["name"]),
        }

    async def load_cmu(self, company_id: int, period_id: int) -> dict[str, Any]:
        """Contexte pour la déclaration CMU d'une période."""
        from app.core.database import AsyncSessionLocal
        from app.core.models.company import Company
        from app.modules.payroll.services.declaration_service import (
            PayrollDeclarationService,
        )

        async with AsyncSessionLocal() as session:
            data = await PayrollDeclarationService(session).cmu_declaration(
                company_id, period_id
            )
            company = await session.get(Company, company_id) if company_id else None

        return {
            "declaration": data,
            "period": data["period"],
            "company": company,
            "currency": getattr(company, "currency_code", "XOF") if company else "XOF",
            "document_type": "cmu_return",
            **_naming("cmu_return", data["period"]["name"]),
        }

    async def load_fdfp(self, company_id: int, period_id: int) -> dict[str, Any]:
        """Contexte pour la déclaration FDFP d'une période."""
        from app.core.database import AsyncSessionLocal
        from app.core.models.company import Company
        from app.modules.payroll.services.declaration_service import (
            PayrollDeclarationService,
        )

        async with AsyncSessionLocal() as session:
            data = await PayrollDeclarationService(session).fdfp_declaration(
                company_id, period_id
            )
            company = await session.get(Company, company_id) if company_id else None

        return {
            "declaration": data,
            "period": data["period"],
            "company": company,
            "currency": getattr(company, "currency_code", "XOF") if company else "XOF",
            "document_type": "fdfp_return",
            **_naming("fdfp_return", data["period"]["name"]),
        }

    async def load_dgi(self, company_id: int, period_id: int) -> dict[str, Any]:
        """Contexte pour la déclaration DGI mensuelle d'une période."""
        from app.core.database import AsyncSessionLocal
        from app.core.models.company import Company
        from app.modules.payroll.services.declaration_service import (
            PayrollDeclarationService,
        )

        async with AsyncSessionLocal() as session:
            data = await PayrollDeclarationService(session).dgi_declaration(
                company_id, period_id
            )
            company = await session.get(Company, company_id) if company_id else None

        return {
            "declaration": data,
            "period": data["period"],
            "company": company,
            "currency": getattr(company, "currency_code", "XOF") if company else "XOF",
            "document_type": "dgi_return",
            **_naming("dgi_return", data["period"]["name"]),
        }


    async def _annual_context(
        self, company_id: int, year: int, method: str, kind: str
    ) -> dict[str, Any]:
        from app.core.database import AsyncSessionLocal
        from app.core.models.company import Company
        from app.modules.payroll.services.annual_declaration_service import (
            AnnualPayrollDeclarationService,
        )

        async with AsyncSessionLocal() as session:
            service = AnnualPayrollDeclarationService(session)
            data = await getattr(service, method)(company_id, year)
            company = await session.get(Company, company_id) if company_id else None

        return {
            "declaration": data,
            "year": year,
            "company": company,
            "currency": getattr(company, "currency_code", "XOF") if company else "XOF",
            "document_type": kind,
            **_naming(kind, str(year)),
        }

    async def load_disa(self, company_id: int, year: int) -> dict[str, Any]:
        """Contexte pour la DISA d'un exercice."""
        return await self._annual_context(company_id, year, "disa", "disa_return")

    async def load_dasc(self, company_id: int, year: int) -> dict[str, Any]:
        """Contexte pour la DASC d'un exercice."""
        return await self._annual_context(company_id, year, "dasc", "dasc_return")

    async def load_state301(self, company_id: int, year: int) -> dict[str, Any]:
        """Contexte pour l'État 301 d'un exercice."""
        return await self._annual_context(
            company_id, year, "state_301", "state301_return"
        )

    async def load_its_regularization(
        self, company_id: int, year: int
    ) -> dict[str, Any]:
        """Contexte pour la régularisation annuelle ITS."""
        return await self._annual_context(
            company_id, year, "its_regularization", "its_regularization_return"
        )
