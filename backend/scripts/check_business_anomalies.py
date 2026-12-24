"""Contrôle en LECTURE SEULE des anomalies laissées par d'anciens défauts.

Usage : ``python backend/scripts/check_business_anomalies.py``

La base contrôlée est celle de ``DATABASE_URL``. Rien n'est modifié : la
connexion est ouverte en lecture seule. Le script peut être lancé avant ou
après les migrations. Chaque ligne est un cas **à vérifier**, pas une erreur
certaine : une commande modifiée après facturation, par exemple, ressort aussi.

Code de sortie : 0 si rien n'est signalé, 1 sinon.
"""
from __future__ import annotations

import asyncio
import os
import re
import sys

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)
os.chdir(BACKEND)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine  # noqa: E402

from app.core.config import settings  # noqa: E402

ISSUED = "('posted', 'partially_paid', 'paid')"

CHECKS: list[tuple[str, str]] = [
    (
        "Commandes facturées au-delà de leur montant",
        f"""SELECT o.company_id AS societe, o.reference AS commande,
                   o.amount_total AS commande_ttc, SUM(i.amount_total) AS facture_ttc,
                   COUNT(i.id) AS nb_factures
            FROM sales_orders o JOIN invoices i ON i.order_id = o.id
            WHERE i.status IN {ISSUED}
            GROUP BY o.id, o.company_id, o.reference, o.amount_total
            HAVING SUM(i.amount_total) > o.amount_total + 1
            ORDER BY o.company_id, o.reference""",
    ),
    (
        "Commandes portant plusieurs factures complètes (hors acomptes et soldes)",
        f"""SELECT o.company_id AS societe, o.reference AS commande,
                   COUNT(i.id) AS nb_factures, SUM(i.amount_total) AS facture_ttc
            FROM sales_orders o JOIN invoices i ON i.order_id = o.id
            WHERE i.status IN {ISSUED}
              AND NOT EXISTS (SELECT 1 FROM invoice_lines l
                              WHERE l.invoice_id = i.id
                                AND (l.description LIKE 'Acompte %'
                                     OR l.description LIKE 'Solde %'))
            GROUP BY o.id, o.company_id, o.reference
            HAVING COUNT(i.id) > 1
            ORDER BY o.company_id, o.reference""",
    ),
    (
        "Achats reçus au-delà de la quantité commandée",
        """SELECT p.company_id AS societe, p.number AS achat, l.description AS article,
                  l.quantity AS commande, SUM(r.quantity) AS recu
           FROM purchase_order_lines l
           JOIN purchase_orders p ON p.id = l.order_id
           JOIN purchase_reception_lines r ON r.order_line_id = l.id
           JOIN purchase_receptions b ON b.id = r.reception_id
           WHERE b.status = 'validated'
           GROUP BY l.id, p.company_id, p.number, l.description, l.quantity
           HAVING SUM(r.quantity) > l.quantity + 0.001
           ORDER BY p.company_id, p.number""",
    ),
    (
        "Réceptions dont l'entrée en stock diffère du bon",
        """SELECT b.company_id AS societe, b.number AS reception, x.product_id AS produit,
                  x.q AS quantite_bon,
                  COALESCE((SELECT SUM(m.quantity) FROM stock_movements m
                            WHERE m.reference_document = 'purchase_reception'
                              AND m.reference_id = b.id
                              AND m.product_id = x.product_id), 0) AS entree_stock
           FROM purchase_receptions b
           JOIN (SELECT reception_id, product_id, SUM(quantity) AS q
                 FROM purchase_reception_lines WHERE product_id IS NOT NULL
                 GROUP BY reception_id, product_id) x ON x.reception_id = b.id
           WHERE b.status = 'validated'
             AND ABS(x.q - COALESCE((SELECT SUM(m.quantity) FROM stock_movements m
                                     WHERE m.reference_document = 'purchase_reception'
                                       AND m.reference_id = b.id
                                       AND m.product_id = x.product_id), 0)) > 0.001
           ORDER BY b.company_id, b.number""",
    ),
    (
        "Stocks négatifs ou réservés au-delà du disponible",
        """SELECT company_id AS societe, product_id AS produit, warehouse_id AS depot,
                  quantity_on_hand AS en_stock, quantity_reserved AS reserve
           FROM stock_levels
           WHERE quantity_on_hand < 0 OR quantity_reserved > quantity_on_hand + 0.001
           ORDER BY company_id, product_id""",
    ),
    (
        "Devis validés dont la commande est restée en brouillon (stock non réservé)",
        """SELECT q.company_id AS societe, q.reference AS devis, o.reference AS commande,
                  o.amount_total AS montant_ttc
           FROM quotes q JOIN sales_orders o ON o.quote_id = q.id
           WHERE q.status = 'confirmed' AND o.status = 'draft'
           ORDER BY q.company_id, q.reference""",
    ),
]

DEPOSITS = f"""SELECT i.company_id AS societe, i.reference AS facture,
                      o.reference AS commande, l.description AS libelle,
                      o.amount_total AS commande_ttc, i.amount_total AS facture_ttc
               FROM invoices i
               JOIN invoice_lines l ON l.invoice_id = i.id
               JOIN sales_orders o ON o.id = i.order_id
               WHERE i.status IN {ISSUED} AND l.description LIKE 'Acompte %'
               ORDER BY i.company_id, i.reference"""


async def _rows(connection: AsyncConnection, sql: str) -> list[dict]:
    return [dict(row) for row in (await connection.execute(text(sql))).mappings()]


async def _overcharged_deposits(connection: AsyncConnection) -> list[dict]:
    """Acomptes en % dont le total dépasse le pourcentage annoncé (TVA en double)."""
    found: dict[str, dict] = {}
    for row in await _rows(connection, DEPOSITS):
        match = re.match(r"Acompte ([\d.,]+) %", row["libelle"])
        if not match:
            continue
        rate = float(match.group(1).replace(",", "."))
        expected = round(float(row["commande_ttc"]) * rate / 100, 2)
        if float(row["facture_ttc"]) > expected + 1:
            key = f"{row['societe']}-{row['facture']}"
            found[key] = {
                "societe": row["societe"],
                "facture": row["facture"],
                "commande": row["commande"],
                "acompte": f"{rate:g} %",
                "attendu_ttc": expected,
                "facture_ttc": row["facture_ttc"],
            }
    return list(found.values())


def _print(title: str, rows: list[dict]) -> None:
    print(f"\n{'[OK]' if not rows else f'[{len(rows)} à vérifier]'} {title}")
    for row in rows:
        print("   " + " | ".join(f"{key}={value}" for key, value in row.items()))


async def main() -> int:
    engine = create_async_engine(str(settings.database_url))
    total = 0
    try:
        async with engine.connect() as connection:
            read_only = (
                "PRAGMA query_only = ON"
                if engine.dialect.name == "sqlite"
                else "SET TRANSACTION READ ONLY"
            )
            await connection.execute(text(read_only))
            deposits = await _overcharged_deposits(connection)
            _print("Acomptes surfacturés (TVA comptée deux fois)", deposits)
            total += len(deposits)
            for title, sql in CHECKS:
                rows = await _rows(connection, sql)
                _print(title, rows)
                total += len(rows)
            await connection.rollback()
    finally:
        await engine.dispose()
    print(f"\n{total} cas à vérifier. Aucune donnée n'a été modifiée.")
    return 1 if total else 0


if __name__ == "__main__":
    if sys.platform == "win32":
        # psycopg asynchrone refuse la boucle d'événements par défaut de Windows.
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    raise SystemExit(asyncio.run(main()))
