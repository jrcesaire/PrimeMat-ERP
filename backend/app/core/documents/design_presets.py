"""Points de départ de l'éditeur : page vierge et reprise des modèles fournis."""
from __future__ import annotations

import itertools
from typing import Any

from app.core.documents.design import Design, with_branch
from app.core.documents.payment import PAYMENT_FIELDS

BLANK = "vierge"


class _Builder:
    """Fabrique rangées, colonnes et blocs en numérotant leurs identifiants."""

    def __init__(self) -> None:
        self._ids = itertools.count(1)

    def _id(self) -> str:
        return f"d{next(self._ids)}"

    def block(self, kind: str, **props: Any) -> dict[str, Any]:
        return {"id": self._id(), "type": kind, **props}

    def cell(self, *blocks: dict[str, Any], width: float = 1, **props: Any) -> dict[str, Any]:
        return {"id": self._id(), "width": width, "blocks": list(blocks), **props}

    def row(self, *cells: dict[str, Any], **props: Any) -> dict[str, Any]:
        return {"id": self._id(), "cells": list(cells), **props}

    def items(self, **props: Any) -> dict[str, Any]:
        labels = ("N°", "Description", "Quantité", "Prix unitaire", "Montant")
        keys = ("number", "name", "quantity", "price", "amount")
        widths = (8, 46, 14, 15, 17)
        columns = [
            {"key": k, "label": label, "width": w}
            for k, label, w in zip(keys, labels, widths, strict=True)
        ]
        return self.block("items", columns=columns, **props)

    def bank(self, **props: Any) -> dict[str, Any]:
        return self.block(
            "pair", label="Informations de paiement", fields=list(PAYMENT_FIELDS), **props
        )

    def qr(self, **props: Any) -> dict[str, Any]:
        return self.block("qr", width=100, label="Scannez pour payer", size=10, **props)


def _blank() -> dict[str, Any]:
    b = _Builder()
    return {
        "header": [
            b.row(
                b.cell(b.block("logo", width=200)),
                b.cell(
                    b.block("info", fields=["rccm", "ncc", "adresse", "telephone", "email"], size=11),
                    align="right",
                ),
            )
        ],
        "body": [
            b.row(b.cell(b.block("text", text="Devis {numero}", size=24, bold=True)), before=24),
            b.row(
                b.cell(b.block("info", fields=["client", "client_adresse", "client_telephone"])),
                b.cell(b.block("pair", label="Date du devis", fields=["date"])),
                b.cell(b.block("pair", label="Valable jusqu'au", fields=["validite"])),
                before=16,
            ),
            b.row(b.cell(b.items()), before=20),
            b.row(b.cell(width=3), b.cell(b.block("totals"), width=2), before=12),
            b.row(
                b.cell(
                    b.block(
                        "pair", label="Arrêté le présent devis à la somme de :",
                        fields=["montant_lettres"], bold=True,
                    ),
                    b.block("space", height=10),
                    b.bank(),
                    width=3,
                ),
                b.cell(b.qr(), width=1.2, align="center"),
                b.cell(
                    b.block(
                        "signature", text="{ville}, le {date}", label="Signature et cachet",
                        height=50,
                    ),
                    width=2, align="center",
                ),
                before=20,
            ),
        ],
        "footer": [
            b.row(b.cell(b.block("line", color="#c9d0da"))),
            b.row(
                b.cell(
                    b.block("info", fields=["adresse", "telephone", "email"], inline=True, size=10)
                ),
                before=6,
            ),
        ],
    }


def _model(
    *, title: str, ink: str, soft: str, page_color: str, band: bool, bar: str, panel: str,
    line: str, head_fill: str, head_color: str, zebra: str, logo: int,
) -> dict[str, Any]:
    """Structure commune aux deux modèles fournis ; seules les couleurs changent."""
    b = _Builder()
    label = {"label_color": soft}
    on_band = {"color": ink} if band else {}

    def heading(text: str) -> dict[str, Any]:
        return b.block("text", text=text, size=14, bold=True, color=title)

    return {
        "page": {"margin_x": 30, "margin_top": 15, "margin_bottom": 45, "color": page_color},
        "header": [
            b.row(b.cell(b.block("logo", width=logo)), b.cell()),
            *([] if band else [b.row(b.cell(b.block("line", color=line)), before=8)]),
            b.row(
                b.cell(
                    b.block(
                        "text", text="Devis", size=30 if band else 22, bold=True, caps=True,
                        color=ink if band else title,
                    ),
                    b.block("text", text="N° Devis : {numero}", size=13, **on_band),
                    b.block("space", height=4),
                    b.block(
                        "pair", label="Votre contact commercial", bold=True,
                        fields=["commercial", "commercial_telephone", "commercial_email"],
                        prefixes=False, **label, **on_band,
                    ),
                    width=5,
                ),
                b.cell(
                    b.block("pair", label="Date d'émission :", fields=["date"], **label, **on_band),
                    b.block(
                        "pair", label="Établi pour :",
                        fields=["client", "client_adresse", "client_telephone", "client_email"],
                        **label, **on_band,
                    ),
                    width=2.4,
                ),
                b.cell(
                    b.block("pair", label="Validité :", fields=["validite"], **label, **on_band),
                    width=1.4,
                ),
                before=14, padding=22 if band else 0, bleed=True, fill=panel if band else "",
            ),
        ],
        "body": [
            b.row(b.cell(heading("Désignation des travaux et fournitures")), before=22),
            b.row(
                b.cell(
                    b.items(
                        fill=zebra, head_fill=head_fill, head_color=head_color, line_color=line,
                    )
                ),
                before=8,
            ),
            b.row(
                b.cell(
                    heading("Informations de paiement"),
                    b.block("info", fields=["conditions", "telephone", "email", "ncc"]),
                    b.block("info", fields=list(PAYMENT_FIELDS)),
                    width=2.2,
                ),
                b.cell(b.qr(), width=1, align="center"),
                b.cell(
                    b.block("totals", fill=bar, color="#ffffff"),
                    b.block(
                        "pair", label="Arrêté le présent devis à la somme de :",
                        fields=["montant_lettres"], bold=True, size=11.5,
                    ),
                    width=2,
                ),
                before=18, gap=30,
            ),
            b.row(
                b.cell(
                    b.block(
                        "terms", label="Conditions Générales de Vente", label_color=title, size=11.5
                    ),
                    width=6,
                ),
                b.cell(
                    b.block(
                        "signature", text="{ville}, le {date}",
                        label="{entreprise}\nSignature & cachet", height=60,
                    ),
                    width=5, align="center",
                ),
                before=22, padding=18, gap=24, fill="#edf2fb" if band else "",
            ),
        ],
        "footer": [
            b.row(b.cell(b.block("line", color=line))),
            b.row(
                b.cell(
                    b.block("info", fields=["adresse", "telephone", "email"], inline=True, size=10.5),
                    width=3,
                ),
                b.cell(
                    b.block("info", fields=["rccm", "ncc", "capital"], inline=True, size=10),
                    width=2, align="right",
                ),
                before=8,
            ),
        ],
    }


#: Bandeau du modèle 3 : sommets, avec leurs poignées d'entrée et de sortie.
_BAND = (
    ((0, 0), (0, 0), (0, 0)),
    ((794, 0), (794, 0), (794, 0)),
    ((794, 148), (794, 148), (794, 148)),
    ((452, 148), (452, 148), (432, 148)),
    ((412, 169), (424, 158), (400, 180)),
    ((374, 188), (392, 188), (374, 188)),
    ((0, 188), (0, 188), (0, 188)),
)


def _model_3(long_terms: bool) -> dict[str, Any]:
    """Devis du modèle 3, aux couleurs de ``invoice_modele_3.html``.

    ``long_terms`` : conditions trop longues pour un pied répété à chaque page.
    """
    b = _Builder()
    orange, blue = "#a8581a", "#1a6fa3"
    items = b.items(size=13, fill="#f4f5f7", line_color="#c9ced6")
    items["columns"][0]["shown"] = False  # pas de numéro de ligne sur ce modèle
    terms = b.row(
        b.cell(b.block("terms", label="Termes et conditions générales de vente", size=10)),
        before=14 if long_terms else 6,
    )
    return {
        "page": {"margin_x": 36, "margin_top": 30, "margin_bottom": 45, "color": "#1d2433"},
        "shapes": [
            {
                "id": "bandeau", "fill": "#faf2ec",
                "pts": [
                    {"x": x, "y": y, "ix": ix, "iy": iy, "ox": ox, "oy": oy}
                    for (x, y), (ix, iy), (ox, oy) in _BAND
                ],
            }
        ],
        "header": [
            b.row(
                b.cell(
                    b.block("logo", width=210),
                    b.block("info", fields=["slogan"], size=13, bold=True, color=orange),
                    width=2,
                ),
                # Hauteur du bandeau : sans logo ni slogan, le client ne remonte pas dessus.
                b.cell(b.block("space", height=112), width=0.05),
                b.cell(
                    b.block("info", fields=["rccm", "ncc"], inline=True, size=11, bold=True),
                    b.block("text", text="Siège social : {adresse}", size=11, bold=True),
                    b.block(
                        "info", fields=["telephone", "email"], inline=True, prefixes=False,
                        size=11, bold=True,
                    ),
                    width=3, align="right",
                ),
            ),
            b.row(
                b.cell(
                    b.block("text", text="Devis {numero}", size=27, color=orange), align="right"
                ),
                before=8,
            ),
        ],
        "body": [
            b.row(
                b.cell(
                    b.block("text", text="{client}", size=14, bold=True),
                    b.block(
                        "info", fields=["client_adresse", "client_telephone", "client_email"],
                        prefixes=False, size=13,
                    ),
                ),
                before=14,
            ),
            b.row(
                *(
                    b.cell(
                        b.block("pair", label=label, fields=fields, label_color=blue, size=13,
                                prefixes=False)
                    )
                    for label, fields in (
                        ("Date du devis", ["date"]),
                        ("Valable jusqu'au", ["validite"]),
                        ("Votre contact", ["commercial", "commercial_telephone"]),
                    )
                ),
                before=18,
            ),
            b.row(
                b.cell(items),
                before=18,
            ),
            b.row(
                b.cell(
                    b.block(
                        "pair", label="Arrêté le présent devis à la somme de :",
                        fields=["montant_lettres"], bold=True, size=13,
                    ),
                    width=3,
                ),
                b.cell(b.block("totals", size=13, color=orange, fill="#f4f5f7"), width=2),
                before=18, gap=30,
            ),
            b.row(
                b.cell(b.bank(label_color=blue, size=13), width=2),
                b.cell(b.qr(), width=1, align="center"),
                b.cell(
                    b.block(
                        "signature", text="{ville}, le {date}", label="Signature et cachet",
                        height=50, size=13,
                    ),
                    width=2, align="center",
                ),
                before=20,
            ),
            *([terms] if long_terms else []),
        ],
        "footer": [
            b.row(b.cell(b.block("line", color="#1d2433", thickness=1.5))),
            *([] if long_terms else [terms]),
        ],
    }


def preset(key: str, *, long_terms: bool = False) -> Design:
    """Mise en page de départ : ``vierge`` ou la clé d'un modèle fourni."""
    if key == "modele_1":
        raw = _model(
            title="#1f7fc1", ink="#ffffff", soft="#f39c12", page_color="#1a1a1a", band=True,
            bar="#f39c12", panel="#1f7fc1", line="#d7def0", head_fill="#1f7fc1",
            head_color="#ffffff", zebra="#edf2fb", logo=190,
        )
    elif key == "modele_2":
        raw = _model(
            title="#4b2a86", ink="#1f2430", soft="#6b7280", page_color="#1f2430", band=False,
            bar="#4b2a86", panel="", line="#d9d9e3", head_fill="#f3f2f6",
            head_color="#6b7280", zebra="#faf9fc", logo=155,
        )
    elif key == "modele_3":
        raw = _model_3(long_terms)
    else:
        raw = _blank()
    return with_branch(Design.model_validate(raw))
