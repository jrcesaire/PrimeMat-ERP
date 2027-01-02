"""Modèles de devis dessinés : schéma, valeurs à imprimer et tracé des formes.

Un modèle est une page A4 de 794 × 1123 points (96 par pouce). Trois zones
(en-tête, corps, pied de page) contiennent des rangées de 1 à 9 colonnes, et
chaque colonne des blocs. Les formes libres se placent derrière ou devant.

``design_values`` prépare tous les textes : l'impression (``quote_design.html``)
et l'éditeur affichent donc les mêmes valeurs, sous la même forme.
"""
from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from markupsafe import Markup
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.documents.payment import PAYMENT_FIELDS, payment_info

PAGE_WIDTH = 794
PAGE_HEIGHT = 1123

#: Au-delà, le modèle serait trop lourd à charger et à imprimer (caractères).
MAX_DESIGN_SIZE = 6_000_000
_MAX_IMAGE = 2_000_000

Color = Annotated[str, StringConstraints(pattern=r"^(#[0-9a-fA-F]{6})?$")]
Ident = Annotated[str, StringConstraints(pattern=r"^[\w-]{1,40}$")]
Image = Annotated[
    str,
    StringConstraints(
        pattern=r"^(data:image/(png|jpeg);base64,[A-Za-z0-9+/=]+)?$", max_length=_MAX_IMAGE
    ),
]
Coordinate = Annotated[float, Field(ge=-5000, le=5000, allow_inf_nan=False)]

#: Informations utilisables dans un modèle : clé → (libellé, préfixe, groupe).
FIELDS: dict[str, tuple[str, str, str]] = {
    "entreprise": ("Nom de l'entreprise", "", "company"),
    "slogan": ("Slogan", "", "company"),
    "rccm": ("RCCM", "N° RCCM : ", "company"),
    "ncc": ("NCC", "N° CC : ", "company"),
    "adresse": ("Adresse", "", "company"),
    "ville": ("Ville", "", "company"),
    "telephone": ("Téléphone", "Tél. : ", "company"),
    "email": ("E-mail", "", "company"),
    "site": ("Site web", "", "company"),
    "capital": ("Capital", "Capital : ", "company"),
    **{key: (label, f"{label} : ", "payment") for key, (label, _) in PAYMENT_FIELDS.items()},
    "succursale": ("Nom de la succursale", "Succursale : ", "branch"),
    "succursale_adresse": ("Adresse de la succursale", "", "branch"),
    "succursale_telephone": ("Téléphone de la succursale", "Tél. : ", "branch"),
    "succursale_email": ("E-mail de la succursale", "", "branch"),
    "client": ("Nom du client", "", "client"),
    "client_adresse": ("Adresse du client", "", "client"),
    "client_telephone": ("Téléphone du client", "Tél. : ", "client"),
    "client_email": ("E-mail du client", "", "client"),
    "numero": ("Numéro du devis", "", "quote"),
    "date": ("Date du devis", "", "quote"),
    "validite": ("Fin de validité", "", "quote"),
    "commercial": ("Contact commercial", "", "quote"),
    "commercial_telephone": ("Téléphone du commercial", "Tél. : ", "quote"),
    "commercial_email": ("E-mail du commercial", "", "quote"),
    "conditions": ("Conditions de paiement", "", "quote"),
    "montant": ("Montant total", "", "quote"),
    "montant_lettres": ("Montant en lettres", "", "quote"),
}
BRANCH_FIELDS = tuple(key for key, (_, _, group) in FIELDS.items() if group == "branch")
FieldKey = Literal[tuple(FIELDS)]  # type: ignore[valid-type]

ITEM_COLUMNS = ("number", "name", "quantity", "price", "amount")


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ItemColumn(_Part):
    key: Literal["number", "name", "quantity", "price", "amount"]
    label: str = Field("", max_length=60)
    width: float = Field(20, ge=4, le=100)
    shown: bool = True


class Block(_Part):
    """Élément d'une colonne. Chaque type n'utilise que ses propres réglages."""

    id: Ident
    type: Literal[
        "logo", "image", "text", "info", "pair", "items", "totals",
        "signature", "terms", "line", "space", "qr",
    ]
    size: float = Field(12, ge=6, le=72)
    color: Color = ""
    bold: bool = False
    caps: bool = False
    #: Texte libre ; ``{numero}``, ``{date}``… sont remplacés à l'impression.
    text: str = Field("", max_length=5000)
    label: str = Field("", max_length=300)
    label_color: Color = ""
    fields: list[FieldKey] = Field(default_factory=list, max_length=len(FIELDS))
    prefixes: bool = True
    inline: bool = False
    width: float = Field(200, ge=10, le=PAGE_WIDTH)
    height: float = Field(20, ge=0, le=600)
    thickness: float = Field(1, ge=0.5, le=20)
    dash: bool = False
    src: Image = ""
    columns: list[ItemColumn] = Field(default_factory=list, max_length=len(ITEM_COLUMNS))
    fill: Color = ""
    head_fill: Color = ""
    head_color: Color = ""
    line_color: Color = "#c9d0da"


class Cell(_Part):
    id: Ident
    width: float = Field(1, ge=0.05, le=100)
    align: Literal["left", "center", "right"] = "left"
    valign: Literal["top", "middle", "bottom"] = "top"
    blocks: list[Block] = Field(default_factory=list, max_length=40)


class Row(_Part):
    id: Ident
    cells: list[Cell] = Field(min_length=1, max_length=9)
    gap: float = Field(16, ge=0, le=100)
    before: float = Field(0, ge=0, le=300)
    padding: float = Field(0, ge=0, le=100)
    fill: Color = ""
    bleed: bool = False


class Point(_Part):
    """Point d'un tracé et ses deux poignées ; ``m`` ouvre un nouveau contour."""

    x: Coordinate
    y: Coordinate
    ix: Coordinate
    iy: Coordinate
    ox: Coordinate
    oy: Coordinate
    b: bool = False
    m: bool = False


class Shape(_Part):
    id: Ident
    pts: list[Point] = Field(min_length=2, max_length=3000)
    closed: bool = True
    fill: Color = ""
    stroke: Color = ""
    w: float = Field(2, ge=0.5, le=60)
    dash: bool = False
    op: float = Field(100, ge=0, le=100)
    front: bool = False
    pages: Literal["first", "all"] = "first"
    image: Image = ""
    #: Formes importées ensemble, déplacées d'un bloc dans l'éditeur.
    group: Annotated[str, StringConstraints(pattern=r"^[\w-]{0,40}$")] = ""


class Page(_Part):
    margin_x: float = Field(36, ge=0, le=150)
    margin_top: float = Field(30, ge=0, le=200)
    margin_bottom: float = Field(36, ge=20, le=200)
    color: Color = "#1d2433"
    repeat_header: bool = False


class Design(_Part):
    version: Literal[1] = 1
    page: Page = Field(default_factory=Page)
    header: list[Row] = Field(default_factory=list, max_length=40)
    body: list[Row] = Field(default_factory=list, max_length=60)
    footer: list[Row] = Field(default_factory=list, max_length=20)
    shapes: list[Shape] = Field(default_factory=list, max_length=400)

    @model_validator(mode="after")
    def _items_once(self) -> "Design":
        tables = sum(
            block.type == "items"
            for zone in (self.header, self.body, self.footer)
            for row in zone
            for cell in row.cells
            for block in cell.blocks
        )
        in_body = sum(
            block.type == "items" for r in self.body for c in r.cells for block in c.blocks
        )
        if tables != 1 or in_body != 1:
            raise ValueError("Le modèle doit contenir un tableau des articles, dans le corps.")
        return self


def with_branch(design: Design) -> Design:
    """Le modèle, avec la succursale en pied de page s'il ne la cite nulle part.

    Tout devis d'une succursale doit l'indiquer. La rangée ne s'imprime pas pour
    le siège, dont les informations de succursale sont vides.
    """
    for row in (*design.header, *design.body, *design.footer):
        for block in (block for cell in row.cells for block in cell.blocks):
            if any(key in BRANCH_FIELDS for key in block.fields) or any(
                f"{{{key}}}" in text for key in BRANCH_FIELDS for text in (block.text, block.label)
            ):
                return design
    row = Row(
        id="succursale",
        before=2,
        cells=[
            Cell(
                id="succursale-c",
                blocks=[
                    Block(
                        id="succursale-b", type="info", fields=list(BRANCH_FIELDS),
                        inline=True, size=10.5,
                    )
                ],
            )
        ],
    )
    return design.model_copy(update={"footer": [*design.footer, row]})


# --------------------------------------------------------------------------- #
# Valeurs à imprimer
# --------------------------------------------------------------------------- #
def design_values(context: dict[str, Any]) -> dict[str, Any]:
    """Textes d'un devis, prêts à afficher, depuis le contexte de ``quote.html``."""
    from app.core.documents.engine import (
        _company_monogram,
        _fmt_addr,
        amount_in_words,
        cut_label,
        fmt_date,
        fmt_num,
        line_qty_parts,
    )

    quote, company = context["quote"], context.get("company")
    branch = context.get("branch")
    partner, seller = context.get("partner"), context.get("salesperson")
    currency = context.get("currency") or ""

    def of(source: Any, name: str) -> str:
        return str(getattr(source, name, None) or "").strip()

    full_name = of(seller, "full_name") or f"{of(seller, 'first_name')} {of(seller, 'last_name')}"
    address = getattr(company, "address", None) or {}
    total = quote.amount_total
    payment = context.get("payment_details") or payment_info(company)
    fields = {
        **payment["fields"],
        "entreprise": of(company, "name"),
        "slogan": of(company, "slogan"),
        "rccm": of(company, "rccm"),
        "ncc": of(company, "ncc"),
        "adresse": _fmt_addr(company),
        "ville": str(address.get("city") or "") if isinstance(address, dict) else "",
        "telephone": of(company, "phone"),
        "email": of(company, "email"),
        "site": of(company, "website"),
        "capital": of(company, "share_capital"),
        "succursale": of(branch, "name"),
        "succursale_adresse": _fmt_addr(branch),
        "succursale_telephone": of(branch, "phone"),
        "succursale_email": of(branch, "email"),
        "client": of(partner, "name"),
        "client_adresse": of(quote, "billing_address") or _fmt_addr(partner),
        "client_telephone": of(partner, "phone"),
        "client_email": of(partner, "email"),
        "numero": of(quote, "reference"),
        "date": fmt_date(quote.quote_date) or fmt_date(quote.created_at),
        "validite": fmt_date(quote.valid_until),
        "commercial": full_name.strip(),
        "commercial_telephone": of(seller, "phone"),
        "commercial_email": of(seller, "email"),
        "conditions": of(quote, "terms"),
        "montant": f"{fmt_num(total)} {currency}".strip(),
        "montant_lettres": amount_in_words(total, currency),
    }

    items: list[dict[str, Any]] = []
    section, section_total = None, 0.0

    def close_section() -> None:
        if section:
            items.append({"kind": "subtotal", "name": section, "amount": fmt_num(section_total)})

    for number, line in enumerate(context.get("lines") or [], start=1):
        name = line.section_name or None
        if name != section:
            close_section()
            section, section_total = name, 0.0
            if name:
                items.append({"kind": "section", "name": name})
        section_total += float(line.subtotal or 0)
        quantity, unit = line_qty_parts(line)
        product = of(line.product, "name")
        items.append(
            {
                "kind": "line",
                "number": f"{number:03d}",
                "name": product or of(line, "description") or "Produit",
                "variant": of(line, "variant_name"),
                "details": ([of(line, "description")] if product and of(line, "description") else [])
                + [label for label in map(cut_label, line.cuts or []) if label],
                "quantity": quantity,
                "unit": unit,
                "price": fmt_num(line.unit_price),
                "amount": fmt_num(line.subtotal),
            }
        )
    close_section()

    untaxed = quote.amount_untaxed if quote.amount_untaxed is not None else total
    totals = [["Sous-total HT", fmt_num(untaxed)]]
    if quote.discount_amount:
        totals.append(["Remise", f"- {fmt_num(quote.discount_amount)}"])
    if quote.tax_amount:
        totals.append(["TVA", fmt_num(quote.tax_amount)])
    if quote.shipping_included:
        totals.append(["Expédition", "Incluse"])
    else:
        shipping = quote.shipping_amount
        totals.append(["Expédition", fmt_num(shipping) if shipping else "Non incluse"])

    return {
        "fields": fields,
        "items": items,
        "totals": totals,
        "terms": context.get("cgv") or "",
        "logo": of(company, "logo"),
        "qr": payment["qr"],
        "monogram": _company_monogram(company),
    }


_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def fill_text(text: str, fields: dict[str, str]) -> str:
    """Remplace ``{numero}``, ``{date}``… Une ligne dont tout est vide disparaît."""
    lines = []
    for line in text.split("\n"):
        keys = [key for key in _PLACEHOLDER.findall(line) if key in fields]
        if keys and not any(fields[key] for key in keys):
            continue
        lines.append(
            _PLACEHOLDER.sub(lambda m: fields.get(m.group(1), m.group(0)), line)
        )
    return "\n".join(lines)


def info_lines(block: Block, fields: dict[str, str]) -> list[str]:
    """Lignes d'un bloc d'informations ; une information absente est sautée."""
    lines = [
        (FIELDS[key][1] if block.prefixes else "") + fields[key]
        for key in block.fields
        if fields.get(key)
    ]
    return [" | ".join(lines)] if block.inline and lines else lines


# --------------------------------------------------------------------------- #
# Formes
# --------------------------------------------------------------------------- #
def shape_path(shape: Shape) -> str:
    """Attribut ``d`` du tracé, un contour par point ``m``."""

    def n(value: float) -> str:
        return f"{value:.1f}".rstrip("0").rstrip(".")

    contours: list[list[Point]] = []
    for point in shape.pts:
        if not contours or point.m:
            contours.append([])
        contours[-1].append(point)
    parts = []
    for points in contours:
        parts.append(f"M{n(points[0].x)} {n(points[0].y)}")
        following = points[1:] + (points[:1] if shape.closed else [])
        for a, b in zip(points, following, strict=False):
            parts.append("C" + " ".join(map(n, (a.ox, a.oy, b.ix, b.iy, b.x, b.y))))
        if shape.closed:
            parts.append("Z")
    return "".join(parts)


def shapes_svg(design: Design, *, front: bool, pages: str) -> Markup:
    """Calque SVG des formes d'un plan et d'une portée (vide si aucune)."""
    drawn = []
    for shape in design.shapes:
        if shape.front != front or shape.pages != pages:
            continue
        if shape.image:
            xs, ys = [p.x for p in shape.pts], [p.y for p in shape.pts]
            drawn.append(
                Markup(
                    '<image href="{}" x="{}" y="{}" width="{}" height="{}" '
                    'preserveAspectRatio="none" opacity="{}"/>'
                ).format(
                    shape.image, min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys),
                    shape.op / 100,
                )
            )
            continue
        dash = f"{shape.w * 4} {shape.w * 3}" if shape.dash else "none"
        drawn.append(
            Markup(
                '<path d="{}" fill="{}" fill-rule="evenodd" stroke="{}" stroke-width="{}" '
                'stroke-linejoin="round" stroke-dasharray="{}" opacity="{}"/>'
            ).format(
                shape_path(shape), shape.fill or "none", shape.stroke or "none", shape.w, dash,
                shape.op / 100,
            )
        )
    if not drawn:
        return Markup("")
    return Markup('<svg class="{}{}" viewBox="0 0 {} {}" preserveAspectRatio="none">{}</svg>').format(
        "all" if pages == "all" else "first",
        " front" if front else "",
        PAGE_WIDTH,
        PAGE_HEIGHT,
        Markup("").join(drawn),
    )
