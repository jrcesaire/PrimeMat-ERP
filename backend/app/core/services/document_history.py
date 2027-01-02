"""
Historique des documents commerciaux (devis, commandes, livraisons, factures,
paiements).

Chaque action est écrite dans le journal d'audit **dans la transaction du
document** : l'un n'existe jamais sans l'autre. Une modification garde la photo
du document avant et après ; les différences sont calculées à la lecture, ce
qui permet de réunir plusieurs enregistrements automatiques en un seul bloc.

Les coûts et les marges ne figurent jamais dans ces photos : toute personne
autorisée à voir le document voit son historique.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.audit_log import AuditLog
from app.core.models.company import Company
from app.core.models.document_delivery import DocumentDelivery
from app.core.models.dunning_event import DunningEvent
from app.core.models.user import User
from app.core.services.audit_service import AuditService, user_label
from app.core.tenant import get_current_actor

#: Enregistrements d'une même personne réunis à l'affichage sous ce délai.
GROUP_WINDOW = timedelta(minutes=5)
NOTE_MAX_LENGTH = 2000

#: Forfaits de pied de facture (expédition, remise) portés par des lignes.
_FOOTER_SHIPPING = 9999
_FOOTER_DISCOUNT = 9998

#: Champs suivis : clé → (libellé, type d'affichage), dans l'ordre d'affichage.
FIELDS: dict[str, tuple[str, str]] = {
    "label": ("Libellé", "text"),
    "category": ("Catégorie", "text"),
    "charge_account": ("Compte de charge", "text"),
    "expense_date": ("Date de la dépense", "date"),
    "method": ("Mode de paiement", "text"),
    "treasury_account": ("Compte payeur", "text"),
    "supplier": ("Fournisseur", "text"),
    "piece_number": ("N° de pièce", "text"),
    "partner": ("Client", "text"),
    "site": ("Chantier", "text"),
    "billing_address": ("Adresse de facturation", "text"),
    "delivery_address": ("Adresse de livraison", "text"),
    "salesperson": ("Vendeur", "text"),
    "quote_date": ("Date du devis", "date"),
    "order_date": ("Date de la commande", "date"),
    "delivery_date_planned": ("Livraison prévue", "date"),
    "invoice_date": ("Date de la facture", "date"),
    "valid_until": ("Validité", "date"),
    "due_date": ("Échéance", "date"),
    "currency_code": ("Devise", "text"),
    "payment_term": ("Conditions de paiement", "text"),
    "customer_reference": ("Référence client", "text"),
    "notes": ("Notes internes", "text"),
    "terms": ("Conditions particulières", "text"),
    "discount_amount": ("Remise globale", "money"),
    "shipping": ("Expédition", "money"),
    "tax_percent": ("Taux de TVA", "percent"),
    "amount_untaxed": ("Montant hors taxes", "money"),
    "tax_amount": ("Montant de la TVA", "money"),
    "amount_total": ("Total", "money"),
}

LINE_FIELDS: dict[str, tuple[str, str]] = {
    "name": ("Article", "text"),
    "description": ("Description", "text"),
    "section": ("Section", "text"),
    "quantity": ("Quantité", "number"),
    "unit": ("Unité", "text"),
    "cuts": ("Coupes", "text"),
    "unit_price": ("Prix unitaire", "money"),
    "discount_percent": ("Remise", "percent"),
}

_DOC = {
    "quote": "le devis",
    "order": "la commande",
    "delivery": "le bon de livraison",
    "invoice": "la facture",
    "payment": "le paiement",
    "expense": "la dépense",
}

#: Nom de l'entité dans le journal d'audit, s'il diffère du type de document.
_ENTITY = {"order": "sales_order"}

_TITLES: dict[str, str] = {
    "created": "a créé {doc}",
    "updated": "a modifié {doc}",
    "confirmed": "a confirmé {doc}",
    "posted": "a confirmé {doc}",
    "cancelled": "a annulé {doc}",
    "back_to_draft": "a remis {doc} en brouillon",
    "invoiced": "a créé une facture",
    "shared": "a créé le lien de validation en ligne",
    "share_revoked": "a désactivé le lien de validation en ligne",
    "accepted_online": "a accepté {doc} en ligne",
    "payment_recorded": "a enregistré un paiement",
    "payment_reversed": "a remis un paiement en brouillon",
    "credit_applied": "a imputé un avoir",
    "credit_issued": "a émis un avoir",
    "note": "a ajouté une note",
    # Commande
    "credit_override": "a autorisé le dépassement du plafond de crédit",
    "closed": "a clôturé la vente",
    "invoice_cancelled": "a annulé une facture",
    "invoice_deleted": "a supprimé une facture",
    "delivery_created": "a créé un bon de livraison",
    "delivery_delivered": "a validé la livraison",
    "delivery_returned": "a enregistré un retour de marchandise",
    "delivery_cancelled": "a annulé un bon de livraison",
    "delivery_back_to_draft": "a remis un bon de livraison en brouillon",
    "delivery_deleted": "a supprimé un bon de livraison",
    # Bon de livraison
    "schedule": "a changé la date de livraison prévue",
    "in_progress": "a lancé la livraison",
    "unpaid_allowed": "a autorisé la livraison avec un reste dû",
    "delivered": "a validé la livraison",
    "completed": "a terminé la livraison",
    "stock_out": "a régularisé la sortie de stock",
    "returned": "a enregistré un retour de marchandise",
    # Paiement
    "confirm": "a confirmé {doc}",
    # Dépense
    "approved": "a donné son accord pour {doc}",
    "settled": "a réglé {doc}",
    "settlement_cancelled": "a annulé le règlement de {doc}",
    "attachment_added": "a joint un justificatif",
    "attachment_removed": "a retiré le justificatif",
}

_ORIGINS = {
    "ai": "Avec l'assistant IA",
    "site": "Depuis une demande reçue du site",
    "pos": "Vente au comptoir",
    "import": "Import d'un fichier",
    "planned": "Programmé à l'encaissement",
}
_METHODS = {
    "cash": "Espèces",
    "mobile_money": "Mobile Money",
    "bank": "Virement",
    "check": "Chèque",
    "credit": "À payer plus tard",
}
_CHANNELS = {"email": "e-mail", "whatsapp": "WhatsApp"}
_DELIVERY_STATUS = {
    "queued": "En attente d'envoi",
    "sent": "Envoyé",
    "delivered": "Remis",
    "read": "Lu",
    "failed": "Échec de l'envoi",
    "manual": "À envoyer manuellement",
}


# ------------------------------------------------------------------ #
# Photo d'un document
# ------------------------------------------------------------------ #
def _number(value: Any) -> float:
    return round(float(value or 0), 4)


def _text(value: Any) -> str | None:
    return str(value).strip() or None if value is not None else None


def _iso(value: date | None) -> str | None:
    return value.isoformat() if value else None


def _format(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".").replace(".", ",")


async def _names(session: AsyncSession, model: Any, ids: set[int]) -> dict[int, Any]:
    """Nom de chaque identifiant, même s'il relève d'un autre établissement."""
    if not ids:
        return {}
    rows = await session.execute(
        select(model.id, model.name)
        .where(model.id.in_(ids))
        .execution_options(include_all_agencies=True)
    )
    return {row_id: name for row_id, name in rows.all()}


async def _cut_labels(
    session: AsyncSession, cut_model: Any, lines: list[Any]
) -> dict[int, str]:
    """Coupes de chaque ligne en un texte lisible : « 75 × 8 m, 10 × 6 m »."""
    ids = [line.id for line in lines]
    if not ids:
        return {}
    prices = {line.id: _number(line.unit_price) for line in lines}
    # Lues en base : les coupes d'une ligne tout juste créée ne sont pas
    # chargées, et les charger à la volée est interdit en asynchrone.
    rows = await session.execute(
        select(
            cut_model.line_id, cut_model.quantity, cut_model.length, cut_model.unit_price
        )
        .where(cut_model.line_id.in_(ids))
        .order_by(cut_model.id)
    )
    labels: dict[int, list[str]] = {}
    for line_id, quantity, length, price in rows.all():
        label = f"{_format(_number(quantity))} × {_format(_number(length))} m"
        if price is not None and _number(price) not in (0, prices[line_id]):
            label += f" à {_format(_number(price))}"
        labels.setdefault(line_id, []).append(label)
    return {line_id: ", ".join(parts) for line_id, parts in labels.items()}


async def _expense_snapshot(session: AsyncSession, expense: Any) -> dict[str, Any]:
    """Photo d'une dépense : elle n'a pas de ligne d'article."""
    from app.modules.crm.models.partner import Partner

    suppliers = await _names(session, Partner, {expense.supplier_id} - {None})
    return {
        "fields": {
            "label": expense.label,
            "category": _text(expense.category),
            "charge_account": expense.charge_account,
            "expense_date": _iso(expense.expense_date),
            "method": _METHODS.get(expense.payment_method, expense.payment_method),
            "treasury_account": expense.treasury_account,
            "supplier": suppliers.get(expense.supplier_id),
            "piece_number": _text(expense.piece_number),
            "notes": _text(expense.notes),
            "tax_amount": _number(expense.tax_amount),
            "amount_total": _number(expense.amount),
        },
        "lines": [],
    }


async def snapshot(session: AsyncSession, document: Any) -> dict[str, Any]:
    """Photo d'un devis, d'une commande, d'une facture ou d'une dépense."""
    from app.modules.catalogue.models.product import Product
    from app.modules.crm.models.partner import Partner
    from app.modules.crm.models.site import Site
    from app.modules.finance.models.expense import Expense
    from app.modules.invoicing.models.invoice import Invoice, InvoiceLineCut
    from app.modules.sales.models.order import OrderLineCut, SalesOrder
    from app.modules.sales.models.quote import QuoteLineCut

    await session.flush()
    if isinstance(document, Expense):
        return await _expense_snapshot(session, document)
    is_invoice = isinstance(document, Invoice)
    is_order = isinstance(document, SalesOrder)
    if "lines" in inspect(document).unloaded:
        # Document créé sans ligne : la collection n'a jamais été chargée.
        await session.refresh(document, ["lines"])
    lines = list(document.lines)
    goods = [line for line in lines if (line.position or 0) < _FOOTER_DISCOUNT]
    partners = await _names(session, Partner, {document.partner_id})
    products = await _names(
        session, Product, {line.product_id for line in goods if line.product_id}
    )
    cut_model = (
        InvoiceLineCut if is_invoice else OrderLineCut if is_order else QuoteLineCut
    )
    cuts = await _cut_labels(session, cut_model, goods)
    seller = None
    if document.salesperson_id:
        seller = user_label(await session.get(User, document.salesperson_id))

    fields: dict[str, Any] = {
        "partner": partners.get(document.partner_id),
        "billing_address": _text(document.billing_address),
        "salesperson": seller,
        "currency_code": document.currency_code,
        "notes": _text(document.notes),
        "amount_untaxed": _number(document.amount_untaxed),
        "tax_amount": _number(document.tax_amount),
        "amount_total": _number(document.amount_total),
    }
    if is_invoice:

        def footer(position: int) -> float:
            return _number(
                sum(_number(li.subtotal) for li in lines if li.position == position)
            )

        fields |= {
            "delivery_address": _text(document.delivery_address),
            "invoice_date": _iso(document.invoice_date),
            "due_date": _iso(document.due_date),
            "tax_percent": _number(document.tax_percent),
            "discount_amount": abs(footer(_FOOTER_DISCOUNT)),
            "shipping": footer(_FOOTER_SHIPPING),
        }
    elif is_order:
        sites = await _names(session, Site, {document.site_id} - {None})
        fields |= {
            "site": sites.get(document.site_id),
            "order_date": _iso(document.order_date),
            "delivery_date_planned": _iso(document.delivery_date_planned),
            "discount_amount": _number(document.discount_amount),
            "shipping": _number(document.shipping_amount),
        }
    else:
        meta = document.metadata_json or {}
        sites = await _names(session, Site, {document.site_id} - {None})
        fields |= {
            "site": sites.get(document.site_id),
            "quote_date": _iso(document.quote_date),
            "valid_until": _iso(document.valid_until),
            "terms": _text(document.terms),
            "payment_term": _text(meta.get("payment_term")),
            "customer_reference": _text(meta.get("customer_reference")),
            "tax_percent": _number(meta.get("tax_percent")),
            "discount_amount": _number(document.discount_amount),
            "shipping": "Incluse"
            if document.shipping_included
            else _number(document.shipping_amount),
        }

    return {
        "fields": fields,
        "lines": [
            {
                "product_id": line.product_id,
                "variant_id": line.variant_id,
                "name": " — ".join(
                    part
                    for part in (
                        products.get(line.product_id) or _text(line.description) or "Article",
                        _text(line.variant_name),
                    )
                    if part
                ),
                "description": _text(line.description),
                "section": _text(line.section_name),
                "quantity": _number(
                    line.total_length
                    if line.sell_by_length
                    else line.quantity_ordered if is_order else line.quantity
                ),
                "unit": _text(line.unit),
                "cuts": cuts.get(line.id),
                "unit_price": _number(line.unit_price),
                "discount_percent": _number(line.discount_percent),
            }
            for line in goods
        ],
    }


# ------------------------------------------------------------------ #
# Différences entre deux photos
# ------------------------------------------------------------------ #
def _changes(
    before: dict[str, Any], after: dict[str, Any], labels: dict[str, tuple[str, str]]
) -> list[dict[str, Any]]:
    return [
        {"label": label, "type": kind, "old": before.get(key), "new": after.get(key)}
        for key, (label, kind) in labels.items()
        if before.get(key) != after.get(key)
    ]


def _pair_lines(
    before: list[dict], after: list[dict]
) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Rapproche les lignes : l'éditeur les recrée toutes à chaque sauvegarde.

    Du plus sûr au plus souple : ligne identique, même article et variante
    (ou même description sans article), puis même article.
    """
    keys = (
        lambda li: tuple(sorted((k, repr(v)) for k, v in li.items())),
        lambda li: (li["product_id"], li["variant_id"], li["section"], li["name"]),
        lambda li: (li["product_id"], li["variant_id"], li["name"]),
        lambda li: (li["product_id"],) if li["product_id"] else None,
    )
    left, right = list(range(len(before))), list(range(len(after)))
    pairs: list[tuple[int, int]] = []
    for key in keys:
        available: dict[Any, list[int]] = {}
        for index in right:
            available.setdefault(key(after[index]), []).append(index)
        for index in list(left):
            value = key(before[index])
            if value is not None and available.get(value):
                match = available[value].pop(0)
                pairs.append((index, match))
                left.remove(index)
                right.remove(match)
    return pairs, left, right


def diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list]:
    """Différences lisibles entre deux photos d'un même document."""
    changes = _changes(before["fields"], after["fields"], FIELDS)
    old_lines, new_lines = before["lines"], after["lines"]
    pairs, removed, added = _pair_lines(old_lines, new_lines)

    lines: list[tuple[int, dict[str, Any]]] = []
    for old_index, new_index in pairs:
        found = _changes(old_lines[old_index], new_lines[new_index], LINE_FIELDS)
        if found:
            lines.append((new_index, {
                "op": "changed", "name": new_lines[new_index]["name"], "changes": found,
            }))
    for op, source, indexes in (("removed", old_lines, removed), ("added", new_lines, added)):
        for index in indexes:
            line = source[index]
            lines.append((index, {
                "op": op, "name": line["name"], "changes": [],
                "quantity": line["quantity"], "unit": line["unit"],
                "unit_price": line["unit_price"],
            }))
    order = [new for _, new in sorted(pairs)]
    return {
        "changes": changes,
        "lines": [line for _, line in sorted(lines, key=lambda item: item[0])],
        "reordered": order != sorted(order),
    }


# ------------------------------------------------------------------ #
# Écriture
# ------------------------------------------------------------------ #
async def record(
    session: AsyncSession, kind: str, document: Any, event: str, **data: Any
) -> None:
    """Ajoute un événement à l'historique, sans valider la transaction."""
    actor_id, actor_name = get_current_actor()
    if actor_id is None and actor_name:
        # À distinguer d'un compte supprimé, qui perd lui aussi son identifiant.
        data["by_client"] = True
    await AuditService(session).log(
        f"{kind}.{event}", _ENTITY.get(kind, kind), document.id,
        company_id=document.company_id, new_values=data or None,
    )


async def record_on_order(
    session: AsyncSession, order_id: int | None, event: str, **data: Any
) -> None:
    """Reporte sur la commande ce qui arrive à sa facture ou à sa livraison."""
    from app.modules.sales.models.order import SalesOrder

    order = await session.get(SalesOrder, order_id) if order_id else None
    if order is not None:
        await record(session, "order", order, event, **data)


async def record_created(
    session: AsyncSession, kind: str, document: Any, **data: Any
) -> None:
    await record(
        session, kind, document, "created",
        after=await snapshot(session, document), **data,
    )


async def record_update(
    session: AsyncSession, kind: str, document: Any, before: dict[str, Any], **data: Any
) -> None:
    """Trace une modification ; ne note rien si le contenu est identique."""
    after = await snapshot(session, document)
    if after == before:
        return
    await AuditService(session).log(
        f"{kind}.updated", _ENTITY.get(kind, kind), document.id,
        company_id=document.company_id,
        old_values=before, new_values={"after": after, **data},
    )


async def record_settlement(
    session: AsyncSession, invoice: Any, event: str, *, reference: str, amount: float
) -> None:
    """Paiement ou avoir touchant le solde d'une facture client."""
    await record(
        session, "invoice", invoice, event, reference=reference, amount=_number(amount),
        remaining=_number(invoice.amount_due),
    )


async def add_note(session: AsyncSession, kind: str, document: Any, text: str) -> None:
    await record(session, kind, document, "note", text=text)
    await session.commit()


# ------------------------------------------------------------------ #
# Lecture
# ------------------------------------------------------------------ #
def _utc(value: datetime) -> str:
    return value.isoformat(timespec="milliseconds") + "Z"


def _author(name: str | None, kind: str) -> dict[str, Any]:
    return {"name": name, "kind": kind}


def _entry(
    entry_id: str, at: datetime, author: dict[str, Any], event: str, title: str, **extra: Any
) -> dict[str, Any]:
    return {
        "id": entry_id, "at": _utc(at), "author": author, "event": event, "title": title,
        "details": [], "changes": [], "lines": [], "reordered": False,
        "note": None, "steps": [], **extra,
    }


def _amount(label: str, value: Any) -> dict[str, Any]:
    return {"label": label, "type": "money", "value": value}


def _info(label: str, value: Any) -> dict[str, Any]:
    return {"label": label, "type": "text", "value": value}


def _details(event: str, data: dict[str, Any]) -> list[dict[str, Any]]:
    """Précisions affichées sous le titre d'un événement."""
    details: list[dict[str, Any]] = []
    if data.get("origin") in _ORIGINS:
        details.append(_info("Origine", _ORIGINS[data["origin"]]))
    if event == "created" and data.get("after"):
        if category := data["after"]["fields"].get("category"):
            details.append(_info("Catégorie", category))
        else:
            details.append(_info("Articles", str(len(data["after"]["lines"]))))
        details.append(_amount("Total", data["after"]["fields"]["amount_total"]))
    # Certaines traces portent la référence du document lui-même : inutile ici.
    hidden = {"reference"} if event in ("credit_override", "returned") else set()
    for key, label in (
        ("quote", "Devis"), ("order", "Commande"), ("invoice", "Facture"),
        ("delivery", "Bon de livraison"), ("reference", "Référence"),
        ("credit_note", "Avoir"),
    ):
        if data.get(key) and key not in hidden and event != "accepted_online":
            details.append(_info(label, data[key]))
    if data.get("file"):
        details.append(_info("Fichier", data["file"]))
    if data.get("method"):
        details.append(_info("Mode", _METHODS.get(data["method"], data["method"])))
    if event == "created" and data.get("expected_date"):
        details.append(
            {"label": "Livraison prévue", "type": "date", "value": data["expected_date"]}
        )
    for item in data.get("items") or []:
        quantity = f"{_format(item['quantity'])} {item['unit'] or ''}".strip()
        details.append(_info(item["name"], quantity))
    if data.get("stock_out"):
        details.append(_info("Stock", "Sorti de l'entrepôt"))
    if event == "returned" and data.get("amount_total"):
        details.append(_amount("Montant repris", data["amount_total"]))
    if data.get("reason"):
        details.append(_info("Motif", data["reason"]))
    if event == "accepted_online":
        details.append(_amount("Total accepté", data.get("amount_total")))
        if data.get("blocked_reason"):
            details.append(_info("À finaliser", data["blocked_reason"]))
    if data.get("amount") is not None:
        details.append(_amount("Montant", data["amount"]))
    if data.get("change"):
        details.append(_amount("Monnaie rendue", data["change"]))
    if data.get("remaining") is not None:
        details.append(_amount("Reste dû", data["remaining"]))
    return details


def _log_author(log: AuditLog, event: str) -> dict[str, Any]:
    data = log.new_values or {}
    if event == "accepted_online":
        return _author(data.get("name"), "client")
    name = log.user_name or user_label(log.user)
    if not name:
        return _author(None, "system")
    return _author(name, "client" if data.get("by_client") else "user")


def _group(logs: list[AuditLog]) -> list[list[AuditLog]]:
    """Réunit les modifications rapprochées d'une même personne."""
    groups: list[list[AuditLog]] = []
    for log in logs:
        last = groups[-1][-1] if groups else None
        if (
            last is not None
            and log.action.endswith(".updated")
            and last.action == log.action
            and (last.user_id, last.user_name) == (log.user_id, log.user_name)
            and (last.new_values or {}).get("origin") == (log.new_values or {}).get("origin")
            and log.created_at - last.created_at <= GROUP_WINDOW
        ):
            groups[-1].append(log)
        else:
            groups.append([log])
    return groups


def _from_logs(kind: str, logs: list[AuditLog]) -> dict[str, Any]:
    first, last = logs[0], logs[-1]
    event = last.action.split(".", 1)[1]
    data = last.new_values or {}
    entry = _entry(
        f"a{first.id}", last.created_at, _log_author(last, event), event,
        _TITLES[event].format(doc=_DOC[kind]), details=_details(event, data),
    )
    if event == "note":
        entry["note"] = data.get("text")
    if event == "schedule":
        entry["changes"] = [{
            "label": "Livraison prévue", "type": "date",
            "old": (first.old_values or {}).get("expected_date") or "à préciser",
            "new": data.get("expected_date") or "à préciser",
        }]
    if event == "updated":
        entry |= diff(first.old_values, data["after"])
        if len(logs) > 1:
            entry["steps"] = [
                {"at": _utc(log.created_at), **diff(log.old_values, log.new_values["after"])}
                for log in reversed(logs)
            ]
    return entry


async def _user_names(session: AsyncSession, ids: set[int]) -> dict[int, str | None]:
    if not ids:
        return {}
    users = await session.execute(select(User).where(User.id.in_(ids)))
    return {user.id: user_label(user) for user in users.scalars()}


async def read_history(
    session: AsyncSession, kind: str, document: Any, limit: int = 200
) -> dict[str, Any]:
    """Historique du document, du plus récent au plus ancien."""
    actions = [f"{kind}.{event}" for event in _TITLES]
    logs = list((await session.execute(
        select(AuditLog)
        .where(
            AuditLog.entity_type == _ENTITY.get(kind, kind),
            AuditLog.entity_id == document.id,
            AuditLog.company_id == document.company_id,
            AuditLog.action.in_(actions),
        )
        .order_by(AuditLog.id.desc())
        .limit(limit + 1)
    )).scalars())
    has_more = len(logs) > limit
    logs = logs[:limit][::-1]
    entries = [_from_logs(kind, group) for group in _group(logs)]

    deliveries = list((await session.execute(
        select(DocumentDelivery).where(
            DocumentDelivery.doc_type == kind, DocumentDelivery.doc_id == document.id
        ).order_by(DocumentDelivery.id.desc()).limit(limit)
    )).scalars())
    reminders: list[DunningEvent] = []
    if kind == "invoice":
        reminders = list((await session.execute(
            select(DunningEvent).where(DunningEvent.invoice_id == document.id)
        )).scalars())
    creator_id = getattr(document, "created_by", None)
    names = await _user_names(
        session,
        {row.created_by for row in deliveries if row.created_by}
        | {row.created_by_id for row in reminders if row.created_by_id}
        | ({creator_id} if creator_id else set()),
    )

    def user(user_id: int | None) -> dict[str, Any]:
        name = names.get(user_id) if user_id else None
        return _author(name, "user") if name else _author(None, "system")

    for row in deliveries:
        channel = _CHANNELS.get(row.channel, row.channel)
        details = [_info("Statut", _DELIVERY_STATUS.get(row.status, row.status))]
        if row.recipient:
            details.insert(0, _info("Destinataire", row.recipient))
        if row.error:
            details.append(_info("Motif", row.error))
        title = "a préparé l'envoi de" if row.status in ("manual", "failed") else "a envoyé"
        entries.append(_entry(
            f"d{row.id}", row.created_at, user(row.created_by), "sent",
            f"{title} {_DOC[kind]} par {channel}", details=details,
        ))
    for row in reminders:
        details = [_info("Palier", f"{row.level} jours après l'échéance")]
        if row.note:
            details.append(_info("Remarque", row.note))
        entries.append(_entry(
            f"r{row.id}", row.created_at, user(row.created_by_id), "reminder",
            "a relancé le client", details=details,
        ))

    if has_more:
        oldest = _utc(logs[0].created_at)
        entries = [entry for entry in entries if entry["at"] >= oldest]
    elif not any(log.action == f"{kind}.created" for log in logs) and document.created_at:
        # Document antérieur à l'historique : sa date est sûre, pas son auteur.
        name = names.get(creator_id) if creator_id else None
        entries.insert(0, _entry(
            "c0", document.created_at, _author(name, "user" if name else "unknown"),
            "created", _TITLES["created"].format(doc=_DOC[kind]),
        ))
    # Tri stable puis inversion : à la même milliseconde, l'ordre réel demeure.
    entries.sort(key=lambda entry: entry["at"])
    entries.reverse()
    currency = getattr(document, "currency_code", None)
    if currency is None:
        # Livraisons et paiements : dans la monnaie de l'entreprise.
        company = await session.get(Company, document.company_id)
        currency = company.currency_code if company else None
    return {
        "currency": currency or "XOF",
        "has_more": has_more,
        "entries": entries,
    }
