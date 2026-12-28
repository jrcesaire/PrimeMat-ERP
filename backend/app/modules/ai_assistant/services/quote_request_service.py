"""Demande client → brouillon de devis, puis ajustements.

Partage des rôles :
- l'IA lit la demande, propose des produits du catalogue et comprend les
  consignes du vendeur ;
- ce service vérifie chaque proposition (produit vendable, attributs, coupes) ;
- ``QuoteService`` reste seul responsable des prix, totaux et références.

Une ligne n'entre dans le devis que si elle est identifiée sans doute ou
validée par un humain. Les autres restent affichées avec ce qu'il manque.
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, time
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.models.company import Company
from app.core.models.user import User
from app.core.tenant import get_current_company, set_current_company
from app.modules.ai_assistant.models import AiProductAlias, AiQuoteRequest
from app.modules.ai_assistant.schemas import (
    LineRead,
    LineUpdate,
    QuoteSummary,
    RequestListItem,
    RequestRead,
    Suggestion,
)
from app.modules.ai_assistant.services import prompts
from app.modules.ai_assistant.services.catalogue_search import (
    CatalogueIndex,
    CatalogueItem,
    normalize,
)
from app.modules.ai_assistant.services.ai_config import load_ai_config
from app.modules.ai_assistant.services.llm import AIError, create_client
from app.modules.catalogue.models.variant import ProductVariant
from app.modules.crm.models.partner import Partner
from app.modules.sales.models.quote import Quote, QuoteLine
from app.modules.sales.schemas import CutBase, QuoteCreate, QuoteLineCreate, QuoteUpdate
from app.modules.sales.services.quote_service import QuoteService

MAX_LINES = 150
MAX_UNDO = 10
MAX_MESSAGES = 100
MAX_TOOL_ROUNDS = 8
MATCH_BATCH = 40

Line = dict[str, Any]


# ------------------------------------------------------------------ #
# Lignes : fonctions pures
# ------------------------------------------------------------------ #
def _new_line(line_id: int, raw_text: str, designation: str = "") -> Line:
    return {
        "id": line_id, "raw_text": raw_text.strip()[:500],
        "label": normalize(designation)[:200],
        "product_id": None, "product_name": None, "reference": None, "unit": None,
        "sale_mode": "unit", "value_ids": [], "variant_label": None,
        "quantity": None, "cuts": [], "discount_percent": 0, "unit_price": None,
        "description": None, "section_name": None,
        "product_sure": False, "confirmed": False, "note": None, "suggestions": [],
    }


def _next_id(lines: list[Line]) -> int:
    return max((line["id"] for line in lines), default=0) + 1


def _find(lines: list[Line], line_id: int) -> Line:
    for line in lines:
        if line["id"] == line_id:
            return line
    raise ValueError(f"Ligne {line_id} introuvable.")


def _clean_quantity(value: Any) -> float | None:
    if value is None:
        return None
    quantity = round(float(value), 4)
    return quantity if 0 < quantity <= 10_000_000 else None


def _clean_cuts(cuts: Any) -> list[dict[str, float]]:
    cleaned = []
    for cut in cuts or []:
        quantity, length = round(float(cut["quantity"]), 4), round(float(cut["length"]), 4)
        if quantity < 1 or not 0 < length <= 1000:
            raise ValueError("Coupe invalide : au moins 1 pièce et une longueur en mètres.")
        cleaned.append({"quantity": quantity, "length": length})
    return cleaned


def _set_product(line: Line, item: CatalogueItem) -> None:
    """Affecte un produit ; attributs et prix de l'ancien ne suivent pas."""
    if line["product_id"] != item.id:
        line.update(value_ids=[], variant_label=None, unit_price=None, description=None)
    line.update(
        product_id=item.id, product_name=item.name, reference=item.reference,
        unit="m" if item.sale_mode == "length" else item.unit,
        sale_mode=item.sale_mode,
    )
    if not item.by_length:
        line["cuts"] = []


def _set_values(line: Line, item: CatalogueItem, value_ids: list[int]) -> None:
    """Affecte les attributs, un par axe déclaré sur le produit."""
    labels, kept = [], []
    remaining = set(value_ids)
    for values in item.attributes.values():
        chosen = [(vid, label) for vid, label in values if vid in remaining]
        if len(chosen) > 1:
            raise ValueError("Une seule valeur par attribut.")
        for vid, label in chosen:
            kept.append(vid)
            labels.append(label)
            remaining.discard(vid)
    if remaining:
        raise ValueError(f"Attribut inconnu pour « {item.name} ».")
    if kept != line["value_ids"]:
        line["unit_price"] = None
    line["value_ids"], line["variant_label"] = kept, " / ".join(labels) or None


def _validate(line: Line) -> None:
    """Le vendeur valide le produit et la ligne telle qu'elle est."""
    line.update(product_sure=True, confirmed=True, note=None)


def _amount_checked(line: Line) -> None:
    """Quantité corrigée : règle un doute d'unité, jamais un doute de produit."""
    if line["product_sure"]:
        line.update(confirmed=True, note=None)


def line_issue(line: Line) -> str | None:
    """Ce qui empêche la ligne d'entrer dans le devis (``None`` = complète)."""
    if line["product_id"] is None and not line["description"]:
        if line["suggestions"]:
            return line["note"] or "Produit à choisir."
        return "Aucun produit du catalogue ne correspond."
    # Un métrage global sans coupes n'existe que saisi (et tarifé) dans l'éditeur.
    if line["sale_mode"] == "length" and not line["cuts"] and not line["unit_price"]:
        return "Longueurs de coupe à préciser."
    if not line["cuts"] and not line["quantity"]:
        return "Quantité à préciser."
    if not line["confirmed"]:
        return line["note"] or "Correspondance à valider."
    return None


def _to_quote_line(line: Line) -> QuoteLineCreate:
    by_length = line["sale_mode"] == "length" or bool(line["cuts"])
    return QuoteLineCreate(
        product_id=line["product_id"],
        variant_value_ids=line["value_ids"],
        description=line["description"],
        section_name=line.get("section_name"),
        quantity=line["quantity"] or 1,
        unit=line["unit"],
        sell_by_length=by_length,
        # 0 = prix du catalogue, calculé par QuoteService.
        unit_price=line["unit_price"] or 0,
        discount_percent=line["discount_percent"] or 0,
        cuts=[CutBase(**cut) for cut in line["cuts"]] if by_length else [],
    )


def _tax_of(quote: Quote) -> float:
    return float((quote.metadata_json or {}).get("tax_percent") or 0)


def _ordered(quote: Quote) -> list[QuoteLine]:
    """Lignes dans leur ordre de saisie (la relation n'en garantit aucun)."""
    return sorted(quote.lines, key=lambda line: line.id)


def fingerprint(quote: Quote) -> str:
    """Empreinte de ce que l'assistant gère dans le devis."""
    content = [
        [
            line.product_id, line.variant_id, line.description or "", line.section_name or "",
            round(float(line.quantity or 0), 4), round(float(line.unit_price or 0), 4),
            round(float(line.discount_percent or 0), 2),
            [[round(float(c.quantity), 4), round(float(c.length), 4)] for c in line.cuts],
        ]
        for line in _ordered(quote)
    ]
    payload = json.dumps([content, round(_tax_of(quote), 2)])
    return hashlib.sha256(payload.encode()).hexdigest()


# ------------------------------------------------------------------ #
# Service
# ------------------------------------------------------------------ #
class QuoteRequestService:
    def __init__(self, session: AsyncSession, user: User, llm: Any | None = None):
        self.session = session
        self.user = user
        self._llm = llm

    async def _model(self) -> Any:
        """Client du fournisseur réglé ; à demander avant de libérer la base."""
        if self._llm is None:
            self._llm = create_client(await load_ai_config(self.session))
        return self._llm

    # ---------------------------- Lecture ---------------------------- #
    async def _company_id(self) -> int:
        if self.user.company_id is not None:
            return self.user.company_id
        company_id = (await self.session.execute(
            select(Company.id).order_by(Company.id).limit(1)
        )).scalar_one_or_none()
        if company_id is None:
            raise ValueError("Aucune entreprise configurée.")
        return company_id

    async def _get(self, request_id: int) -> AiQuoteRequest:
        """Charge la demande, réalignée sur le devis s'il a été édité ailleurs."""
        request = (await self.session.execute(
            select(AiQuoteRequest).where(AiQuoteRequest.id == request_id)
        )).scalar_one_or_none()
        if request is None:
            raise LookupError("Demande introuvable")
        quote = await self._quote(request)
        if quote is not None and fingerprint(quote) != request.quote_fingerprint:
            await self._absorb(request, quote)
            await self.session.commit()
        return request

    async def _quote(self, request: AiQuoteRequest) -> Quote | None:
        if request.quote_id is None:
            return None
        return (await self.session.execute(
            select(Quote)
            .options(selectinload(Quote.lines).selectinload(QuoteLine.cuts))
            .where(Quote.id == request.quote_id)
        )).scalar_one_or_none()

    async def _editable(self, request_id: int) -> AiQuoteRequest:
        request = await self._get(request_id)
        quote = await self._quote(request)
        if quote is not None and quote.status != "draft":
            raise AIError(
                f"Le devis {quote.reference} n'est plus un brouillon : il ne peut plus "
                "être modifié ici.", 409,
            )
        return request

    async def _absorb(self, request: AiQuoteRequest, quote: Quote) -> None:
        """Reprend les lignes du devis, modifiées dans l'éditeur."""
        index = await CatalogueIndex.load(self.session, request.company_id)
        previous = [line for line in request.lines if line_issue(line) is None]
        next_id = _next_id(request.lines)
        lines: list[Line] = []
        for ql in _ordered(quote):
            origin = next((o for o in previous if o["product_id"] == ql.product_id), None)
            if origin:
                previous.remove(origin)
                line = copy.deepcopy(origin)
            else:
                line = _new_line(next_id, ql.description or "Ajouté dans l'éditeur")
                next_id += 1
            line["value_ids"], line["variant_label"] = [], ql.variant_name
            if ql.variant_id:
                variant = (await self.session.execute(
                    select(ProductVariant).where(ProductVariant.id == ql.variant_id)
                )).scalar_one_or_none()
                if variant:
                    line["value_ids"] = [p.value_id for p in variant.properties]
            item = index.by_id.get(ql.product_id) if ql.product_id else None
            if item:
                line.update(
                    product_name=item.name, reference=item.reference, sale_mode=item.sale_mode,
                )
            elif not origin:
                line["product_name"] = ql.description
                line["sale_mode"] = "length" if ql.sell_by_length else "unit"
            line.update(
                product_id=ql.product_id, unit=ql.unit or line["unit"],
                description=ql.description or (None if ql.product_id else "Ligne libre"),
                section_name=ql.section_name,
                quantity=float(ql.quantity or 1),
                cuts=[{"quantity": float(c.quantity), "length": float(c.length)}
                      for c in ql.cuts],
                unit_price=float(ql.unit_price or 0) or None,
                discount_percent=float(ql.discount_percent or 0),
                product_sure=True, confirmed=True, note=None, suggestions=[],
            )
            lines.append(line)
        pending = [line for line in request.lines if line_issue(line) is not None]
        request.lines = lines + pending
        request.undo_stack = []
        request.tax_percent = _tax_of(quote)
        request.quote_fingerprint = fingerprint(quote)

    async def read(self, request_id: int) -> RequestRead:
        return await self._serialize(await self._get(request_id))

    async def list_recent(self, limit: int = 20) -> list[RequestListItem]:
        rows = (await self.session.execute(
            select(AiQuoteRequest, Partner.name, Quote.reference)
            .outerjoin(Partner, Partner.id == AiQuoteRequest.partner_id)
            .outerjoin(Quote, Quote.id == AiQuoteRequest.quote_id)
            .where(AiQuoteRequest.company_id == await self._company_id())
            .order_by(AiQuoteRequest.id.desc())
            .limit(limit)
        )).all()
        return [
            RequestListItem(
                id=r.id, created_at=r.created_at, source_type=r.source_type,
                source_name=r.source_name, partner_name=partner, quote_reference=reference,
                lines_count=len(r.lines),
                pending_count=sum(line_issue(line) is not None for line in r.lines),
            )
            for r, partner, reference in rows
        ]

    async def _serialize(self, request: AiQuoteRequest) -> RequestRead:
        quote = await self._quote(request)
        partner_name = None
        if request.partner_id:
            partner_name = (await self.session.execute(
                select(Partner.name).where(Partner.id == request.partner_id)
            )).scalar_one_or_none()
        index = None
        if any(line["suggestions"] for line in request.lines):
            index = await CatalogueIndex.load(self.session, request.company_id)

        priced = iter(_ordered(quote) if quote else [])
        lines = []
        for line in request.lines:
            issue = line_issue(line)
            ready = issue is None
            ql = next(priced, None) if ready else None
            if ql is not None and not float(ql.unit_price or 0):
                issue = "Prix absent du catalogue : ligne à 0 dans le devis."
            lines.append(LineRead(
                id=line["id"], raw_text=line["raw_text"], product_id=line["product_id"],
                product_name=line["product_name"] or line["description"],
                reference=line["reference"], variant_label=line["variant_label"],
                by_length=line["sale_mode"] == "length", unit=line["unit"],
                quantity=line["quantity"], cuts=line["cuts"],
                discount_percent=line["discount_percent"] or 0,
                ready=ready, issue=issue,
                suggestions=[
                    Suggestion(product_id=pid, name=index.by_id[pid].name,
                               reference=index.by_id[pid].reference)
                    for pid in line["suggestions"]
                    if index and pid in index.by_id and not ready
                ],
                unit_price=float(ql.unit_price) if ql else None,
                subtotal=float(ql.subtotal) if ql else None,
            ))
        return RequestRead(
            id=request.id, source_type=request.source_type, source_name=request.source_name,
            client_hint=request.client_hint, remarks=request.remarks,
            partner_id=request.partner_id, partner_name=partner_name,
            created_at=request.created_at, can_undo=bool(request.undo_stack),
            lines=lines, messages=request.messages,
            quote=QuoteSummary(
                id=quote.id, reference=quote.reference, status=quote.status,
                currency_code=quote.currency_code,
                amount_untaxed=float(quote.amount_untaxed or 0),
                tax_amount=float(quote.tax_amount or 0),
                amount_total=float(quote.amount_total or 0),
            ) if quote else None,
        )

    # ---------------------------- Analyse ---------------------------- #
    async def analyze(
        self, source_type: str, source_name: str | None,
        content: list[dict[str, Any]], partner_id: int | None,
    ) -> RequestRead:
        company_id = await self._company_id()
        if partner_id is not None:
            await self._check_partner(partner_id, company_id)
        midnight = datetime.combine(datetime.utcnow().date(), time.min)
        used = (await self.session.execute(
            select(func.count(AiQuoteRequest.id))
            .where(AiQuoteRequest.company_id == company_id,
                   AiQuoteRequest.created_at >= midnight)
        )).scalar_one()
        if used >= settings.ai_daily_requests:
            raise AIError("Limite quotidienne de demandes IA atteinte pour l'entreprise.", 429)

        llm = await self._model()
        # Libère la connexion à la base pendant l'appel réseau.
        await self.session.commit()
        extracted = await llm.structured(
            prompts.EXTRACT_SYSTEM,
            [*content, {"type": "text", "text": "Relève les articles de cette demande."}],
            prompts.EXTRACT_SCHEMA,
        )
        wanted = [w for w in extracted["lines"] if w["designation"].strip()]
        if not wanted:
            raise AIError(
                "Aucun article trouvé dans cette demande. Vérifiez que la photo est nette "
                "ou recopiez la liste en texte.", 422,
            )
        if len(wanted) > MAX_LINES:
            raise AIError(f"Trop d'articles ({len(wanted)}) : maximum {MAX_LINES} par envoi.", 422)

        lines = await self._match(company_id, wanted)
        hint = (extracted.get("client_name") or "").strip()[:200] or None
        if partner_id is None and hint:
            partner_id = await self._partner_from_hint(hint, company_id)

        pending = sum(line_issue(line) is not None for line in lines)
        summary = f"J'ai relevé {len(lines)} article{'s' if len(lines) > 1 else ''}. "
        if pending == 0:
            summary += "Tous correspondent au catalogue."
        elif pending == 1:
            summary += "1 ligne est à vérifier ; elle n'entre pas encore dans le devis."
        else:
            summary += f"{pending} lignes sont à vérifier ; elles n'entrent pas encore dans le devis."
        if partner_id is None:
            summary += " Choisissez le client pour créer le brouillon."

        request = AiQuoteRequest(
            company_id=company_id, created_by=self.user.id, source_type=source_type,
            source_name=(source_name or "")[:255] or None, client_hint=hint,
            remarks=extracted.get("remarks"), partner_id=partner_id, lines=lines,
            messages=[{"role": "assistant", "text": summary}], undo_stack=[], tax_percent=0,
        )
        self.session.add(request)
        await self.session.commit()
        request_id = request.id
        try:
            await self._sync(request)
        except ValueError as exc:
            # La demande est déjà enregistrée : on l'affiche avec le motif.
            await self.session.rollback()
            request = await self._get(request_id)
            request.messages = [
                *request.messages,
                {"role": "assistant", "text": f"Le brouillon n'a pas pu être créé : {exc}"},
            ]
            await self.session.commit()
        return await self._serialize(request)

    async def _match(self, company_id: int, wanted: list[dict[str, Any]]) -> list[Line]:
        """Associe chaque article demandé à un produit du catalogue."""
        index = await CatalogueIndex.load(self.session, company_id)
        if not index.items:
            raise ValueError("Le catalogue ne contient aucun produit vendable.")
        labels = [normalize(w["designation"])[:200] for w in wanted]
        aliases = dict((await self.session.execute(
            select(AiProductAlias.label, AiProductAlias.product_id)
            .where(AiProductAlias.company_id == company_id, AiProductAlias.label.in_(labels))
        )).all())
        aliases = {label: pid for label, pid in aliases.items() if pid in index.by_id}
        llm = await self._model()
        await self.session.commit()

        lines: list[Line] = []
        for start in range(0, len(wanted), MATCH_BATCH):
            batch = wanted[start:start + MATCH_BATCH]
            catalogue = index.shortlist(
                [q for w in batch for q in (w["designation"], w["search_terms"])],
                forced=set(aliases.values()),
            )
            allowed = {item.id for item in catalogue}
            payload = [
                {
                    "line": number, "texte": w["raw_text"], "article": w["designation"],
                    "autres_noms": w["search_terms"], "quantite": w["quantity"],
                    "unite": w["unit"], "coupes": w["cuts"],
                    **({"produit_connu": aliases[labels[number]]}
                       if labels[number] in aliases else {}),
                }
                for number, w in enumerate(batch, start=start)
            ]
            answers: dict[int, dict[str, Any]] = {}
            if catalogue:
                result = await llm.structured(
                    prompts.MATCH_SYSTEM,
                    [
                        {"type": "text", "text": "Catalogue :\n" + json.dumps(
                            [item.describe() for item in catalogue], ensure_ascii=False)},
                        {"type": "text", "text": "Lignes demandées :\n" + json.dumps(
                            payload, ensure_ascii=False)},
                    ],
                    prompts.MATCH_SCHEMA,
                )
                answers = {answer["line"]: answer for answer in result["lines"]}
            for number, w in enumerate(batch, start=start):
                lines.append(self._build_line(
                    number + 1, w, answers.get(number), index, allowed,
                    aliases.get(labels[number]),
                ))
        return lines

    @staticmethod
    def _build_line(
        line_id: int, wanted: dict[str, Any], answer: dict[str, Any] | None,
        index: CatalogueIndex, allowed: set[int], known: int | None,
    ) -> Line:
        """Contrôle la proposition du modèle avant de l'accepter."""
        line = _new_line(line_id, wanted["raw_text"] or wanted["designation"],
                         wanted["designation"])
        line["quantity"] = _clean_quantity(wanted["quantity"])
        answer = answer or {}
        proposed = known or answer.get("product_id")
        options = [
            pid for pid in dict.fromkeys([proposed, *answer.get("alternatives", [])])
            if pid in allowed
        ]
        if not options and not answer.get("product_id"):
            options = [
                item.id for item in
                index.search(f"{wanted['designation']} {wanted['search_terms']}", limit=3)
            ]
        line["suggestions"] = options[:4]
        line["note"] = (answer.get("issue") or "").strip()[:300] or None
        if proposed not in allowed:
            return line

        item = index.by_id[proposed]
        _set_product(line, item)
        line["quantity"] = _clean_quantity(answer.get("quantity"))
        sure = known is not None or answer.get("confidence") == "high"
        try:
            _set_values(line, item, answer.get("value_ids", []))
            if item.by_length:
                line["cuts"] = _clean_cuts(answer.get("cuts") or wanted["cuts"])
        except ValueError as exc:
            sure, line["note"] = False, str(exc)
        line["product_sure"] = sure
        line["confirmed"] = sure and line["note"] is None
        return line

    async def _partner_from_hint(self, hint: str, company_id: int) -> int | None:
        """Client existant portant exactement ce nom, s'il est unique."""
        ids = (await self.session.execute(
            select(Partner.id).where(
                Partner.company_id == company_id,
                Partner.role.in_(["client", "both"]),
                func.lower(Partner.name) == hint.lower(),
            ).limit(2)
        )).scalars().all()
        return ids[0] if len(ids) == 1 else None

    async def _check_partner(self, partner_id: int, company_id: int) -> None:
        found = (await self.session.execute(
            select(Partner.id).where(Partner.id == partner_id, Partner.company_id == company_id)
        )).scalar_one_or_none()
        if found is None:
            raise ValueError("Client introuvable.")

    # --------------------------- Devis lié --------------------------- #
    async def _sync(self, request: AiQuoteRequest) -> None:
        """Recopie les lignes complètes dans le devis (créé au besoin)."""
        if get_current_company() is None:
            # Super-administrateur : la numérotation exige une entreprise.
            set_current_company(request.company_id)
        ready = [_to_quote_line(line) for line in request.lines if line_issue(line) is None]
        service = QuoteService(self.session)
        quote = await self._quote(request)
        if quote is None:
            if request.partner_id is None or not ready:
                await self.session.commit()
                return
            company = await self.session.get(Company, request.company_id)
            quote = await service.create_quote(
                QuoteCreate(
                    partner_id=request.partner_id, lines=ready,
                    tax_percent=float(request.tax_percent or 0),
                    currency_code=(company.currency_code if company else None) or "XOF",
                ),
                self.user,
                origin="ai",
            )
            request.quote_id = quote.id
        else:
            quote = await service.update_quote(
                quote.id,
                QuoteUpdate(
                    partner_id=request.partner_id, lines=ready,
                    tax_percent=float(request.tax_percent or 0),
                ),
                self.user,
                origin="ai",
            )
        request.quote_fingerprint = fingerprint(quote)
        await self.session.commit()

    async def _apply(self, request: AiQuoteRequest, lines: list[Line], tax: float) -> None:
        """Enregistre un nouvel état, annulable, puis met à jour le devis."""
        snapshot = {"lines": request.lines, "tax_percent": float(request.tax_percent or 0)}
        request.undo_stack = [*request.undo_stack, snapshot][-MAX_UNDO:]
        request.lines, request.tax_percent = lines, tax
        await self._sync(request)

    # ---------------------- Corrections manuelles --------------------- #
    async def set_partner(self, request_id: int, partner_id: int) -> RequestRead:
        request = await self._editable(request_id)
        await self._check_partner(partner_id, request.company_id)
        request.partner_id = partner_id
        await self._sync(request)
        return await self._serialize(request)

    async def update_line(self, request_id: int, line_id: int, data: LineUpdate) -> RequestRead:
        request = await self._editable(request_id)
        lines = copy.deepcopy(request.lines)
        line = _find(lines, line_id)
        if data.product_id is not None:
            index = await CatalogueIndex.load(self.session, request.company_id)
            item = index.by_id.get(data.product_id)
            if item is None:
                raise ValueError("Ce produit n'est pas vendable dans cet établissement.")
            _set_product(line, item)
            _validate(line)
            await self._learn(request.company_id, line["label"], item.id)
        if data.quantity is not None:
            line["quantity"] = _clean_quantity(data.quantity)
            _amount_checked(line)
        if data.cuts is not None:
            if line["sale_mode"] == "unit":
                raise ValueError("Ce produit ne se vend pas en longueurs de coupe.")
            line["cuts"] = _clean_cuts([c.model_dump() for c in data.cuts])
            _amount_checked(line)
        if data.confirm:
            if line["product_id"] is None:
                raise ValueError("Choisissez d'abord un produit.")
            _validate(line)
        await self._apply(request, lines, float(request.tax_percent or 0))
        return await self._serialize(request)

    async def remove_line(self, request_id: int, line_id: int) -> RequestRead:
        request = await self._editable(request_id)
        _find(request.lines, line_id)
        lines = [line for line in request.lines if line["id"] != line_id]
        await self._apply(request, lines, float(request.tax_percent or 0))
        return await self._serialize(request)

    async def undo(self, request_id: int) -> RequestRead:
        request = await self._editable(request_id)
        if not request.undo_stack:
            raise ValueError("Rien à annuler.")
        snapshot = request.undo_stack[-1]
        request.undo_stack = request.undo_stack[:-1]
        request.lines, request.tax_percent = snapshot["lines"], snapshot["tax_percent"]
        await self._sync(request)
        return await self._serialize(request)

    async def _learn(self, company_id: int, label: str, product_id: int) -> None:
        """Mémorise le vocabulaire du client pour les prochaines demandes."""
        if not label:
            return
        alias = (await self.session.execute(
            select(AiProductAlias).where(
                AiProductAlias.company_id == company_id, AiProductAlias.label == label,
            )
        )).scalar_one_or_none()
        if alias is None:
            self.session.add(AiProductAlias(
                company_id=company_id, label=label, product_id=product_id,
                created_by=self.user.id,
            ))
        else:
            alias.product_id = product_id

    # ---------------------------- Chatbot ---------------------------- #
    async def chat(self, request_id: int, text: str) -> RequestRead:
        request = await self._editable(request_id)
        if len(request.messages) >= MAX_MESSAGES:
            raise AIError(
                "Conversation trop longue : terminez les ajustements dans l'éditeur.", 422
            )
        index = await CatalogueIndex.load(self.session, request.company_id)
        llm = await self._model()
        await self.session.commit()

        draft = _Draft(copy.deepcopy(request.lines), float(request.tax_percent or 0), index)
        history = [{"role": m["role"], "content": m["text"]} for m in request.messages[-20:]]
        while history and history[0]["role"] != "user":
            history.pop(0)
        messages: list[dict[str, Any]] = [
            *history,
            {"role": "user", "content": "État actuel du devis :\n" + json.dumps(
                draft.describe(), ensure_ascii=False) + f"\n\nDemande du vendeur : {text}"},
        ]

        reply = ""
        for _ in range(MAX_TOOL_ROUNDS):
            response = await llm.turn(prompts.CHAT_SYSTEM, messages, prompts.CHAT_TOOLS)
            reply = " ".join(b.text for b in response.content if b.type == "text").strip()
            calls = [b for b in response.content if b.type == "tool_use"]
            if not calls:
                break
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": call.id, **draft.run(call.name, call.input)}
                for call in calls
            ]})
        else:
            # Boucle interrompue : ne rien appliquer d'incomplet.
            raise AIError("Demande trop complexe : découpez-la en plusieurs messages.", 422)

        request.messages = [
            *request.messages,
            {"role": "user", "text": text},
            {"role": "assistant", "text": reply or "C'est fait."},
        ]
        if draft.changed:
            await self._apply(request, draft.lines, draft.tax)
        else:
            await self.session.commit()
        return await self._serialize(request)


class _Draft:
    """Copie de travail manipulée par les outils du chatbot.

    Rien n'est enregistré avant la fin de la conversation avec le modèle :
    une erreur en cours de route laisse le devis intact.
    """

    def __init__(self, lines: list[Line], tax: float, index: CatalogueIndex):
        self.lines, self.tax, self.index = lines, tax, index
        self.changed = False

    def describe(self) -> dict[str, Any]:
        return {"lignes": [self._view(line) for line in self.lines], "tva_percent": self.tax}

    @staticmethod
    def _view(line: Line) -> dict[str, Any]:
        return {
            "id": line["id"], "demande": line["raw_text"], "product_id": line["product_id"],
            "produit": line["product_name"] or line["description"],
            "attributs": line["variant_label"], "quantite": line["quantity"],
            "unite": line["unit"], "coupes": line["cuts"],
            "remise_percent": line["discount_percent"],
            "etat": line_issue(line) or "dans le devis",
        }

    def run(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Exécute un outil ; une erreur est renvoyée au modèle, pas levée."""
        handler = getattr(self, f"_do_{name}", None)
        backup, tax = copy.deepcopy(self.lines), self.tax
        try:
            if handler is None:
                raise ValueError(f"Outil inconnu : {name}")
            result = handler(**args)
        except (ValueError, TypeError, KeyError) as exc:
            self.lines, self.tax = backup, tax
            return {"content": str(exc), "is_error": True}
        return {"content": json.dumps(result, ensure_ascii=False)}

    def _item(self, product_id: int) -> CatalogueItem:
        item = self.index.by_id.get(product_id)
        if item is None:
            raise ValueError("product_id inconnu : utilisez search_catalogue.")
        return item

    def _fill(self, line: Line, item: CatalogueItem | None, quantity: Any, cuts: Any,
              value_ids: Any) -> None:
        if item is None and (cuts is not None or value_ids is not None):
            raise ValueError("Cette ligne n'a pas encore de produit vendable.")
        if value_ids is not None:
            _set_values(line, item, value_ids)
        if quantity is not None:
            line["quantity"] = _clean_quantity(quantity)
            if line["quantity"] is None:
                raise ValueError("Quantité invalide.")
            if line["sale_mode"] == "length" and not cuts:
                raise ValueError("Produit vendu en longueurs de coupe : fournissez cuts.")
            if cuts is None:
                line["cuts"] = []  # vente à la pièce standard
        if cuts:
            if not item.by_length:
                raise ValueError("Ce produit ne se vend pas en longueurs de coupe.")
            line["cuts"] = _clean_cuts(cuts)

    def _do_search_catalogue(self, query: str) -> list[dict[str, Any]]:
        return [item.describe() for item in self.index.search(query, limit=10)]

    def _do_add_line(self, product_id: int, quantity: Any = None, cuts: Any = None,
                     value_ids: Any = None) -> dict[str, Any]:
        item = self._item(product_id)
        line = _new_line(_next_id(self.lines), "Ajouté avec l'assistant")
        _set_product(line, item)
        self._fill(line, item, quantity, cuts, value_ids)
        _validate(line)
        self.lines.append(line)
        self.changed = True
        return self._view(line)

    def _do_update_line(self, line_id: int, product_id: int | None = None, quantity: Any = None,
                        cuts: Any = None, value_ids: Any = None,
                        discount_percent: Any = None,
                        validate: bool = False) -> dict[str, Any]:
        line = _find(self.lines, line_id)
        if product_id is not None:
            _set_product(line, self._item(product_id))
        self._fill(line, self.index.by_id.get(line["product_id"]), quantity, cuts, value_ids)
        if discount_percent is not None:
            line["discount_percent"] = self._percent(discount_percent)
        if validate and line["product_id"] is None:
            raise ValueError("Aucun produit à valider : choisissez-en un.")
        if product_id is not None or validate:
            _validate(line)
        elif quantity is not None or cuts is not None:
            _amount_checked(line)
        self.changed = True
        return self._view(line)

    def _do_remove_line(self, line_id: int) -> dict[str, Any]:
        self.lines.remove(_find(self.lines, line_id))
        self.changed = True
        return {"supprimee": line_id}

    def _do_set_global_discount(self, discount_percent: Any) -> dict[str, Any]:
        percent = self._percent(discount_percent)
        for line in self.lines:
            line["discount_percent"] = percent
        self.changed = True
        return {"remise_percent": percent, "lignes": len(self.lines)}

    def _do_set_tax(self, tax_percent: Any) -> dict[str, Any]:
        self.tax = self._percent(tax_percent)
        self.changed = True
        return {"tva_percent": self.tax}

    @staticmethod
    def _percent(value: Any) -> float:
        percent = round(float(value), 2)
        if not 0 <= percent <= 100:
            raise ValueError("Le pourcentage doit être compris entre 0 et 100.")
        return percent
