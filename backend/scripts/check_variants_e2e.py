"""Scénario de bout en bout du lot variantes (HTTP réel, base de dev)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

import sys

sys.path.insert(0, ".")

from app.core.security import create_access_token  # noqa: E402
from app.modules.catalogue.services.product_service import normalize_label  # noqa: E402

BASE = "http://localhost:8001/api/v1"
TOKEN = create_access_token(1, company_id=1)
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}


def call(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=HEADERS, method=method)
    try:
        with urllib.request.urlopen(req) as response:
            body = response.read().decode()
            return response.status, (json.loads(body) if body else None)
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


def main() -> int:
    status, products = call("GET", "/catalogue/products?limit=50")
    print("produits:", status, len(products or []))
    tole = next(
        (p for p in products if "le" in (p.get("name") or "").lower() and "t" in (p.get("name") or "").lower()),
        None,
    )
    for p in products:
        print("   ", p["id"], p["name"], "| mode:", p.get("sale_mode"), "| prix/ml:", p.get("price_per_meter"), "| unité:", p.get("selling_price"))
    if tole is None:
        print("aucune tôle trouvée")
        return 1
    print("produit retenu:", tole["id"], tole["name"])

    # 1. Bibliothèque d'attributs
    status, properties = call("GET", "/catalogue/properties")
    print("propriétés existantes:", [(p["id"], p["name"]) for p in properties])
    epaisseur = next((p for p in properties if normalize_label(p["name"]) == "epaisseur"), None)
    if epaisseur is None:
        status, epaisseur = call(
            "POST", "/catalogue/properties",
            {"name": "Épaisseur", "values": ["0,25 mm", "0,30 mm"]},
        )
        print("création propriété:", status, epaisseur.get("name"), [v["value"] for v in epaisseur.get("values", [])])
    # Les valeurs utiles au scénario doivent exister sur cette propriété.
    for label in ("0,25 mm", "0,30 mm"):
        if not any(v["value"] == label for v in epaisseur["values"]):
            call("POST", f"/catalogue/properties/{epaisseur['id']}/values", {"value": label})
    status, properties = call("GET", "/catalogue/properties")
    epaisseur = next(p for p in properties if p["id"] == epaisseur["id"])
    v25 = next(v for v in epaisseur["values"] if v["value"] == "0,25 mm")
    v30 = next(v for v in epaisseur["values"] if v["value"] == "0,30 mm")

    # 2. Déclaration sur le produit
    existing_ids = [a["property_id"] for a in call("GET", f"/catalogue/products/{tole['id']}/attributes")[1]]
    wanted_ids = list(dict.fromkeys([*existing_ids, epaisseur["id"]]))
    status, attributes = call("PUT", f"/catalogue/products/{tole['id']}/attributes", {"property_ids": wanted_ids})
    print("déclaration attribut:", status, [(a["name"], a["values"]) for a in (attributes or [])])

    # 3. Écart de prix sur « 0,30 mm »
    status, value = call("PATCH", f"/catalogue/properties/values/{v30['id']}", {"price_delta": 2500, "price_per_meter_delta": 2500})
    print("écart 0,30 mm:", status, value.get("price_delta"), value.get("price_per_meter_delta"))

    # 4. Ligne de devis avec cases cochées
    status, quote = call(
        "POST", "/sales/quotes",
        {
            "partner_id": 1,
            "lines": [
                {
                    "product_id": tole["id"],
                    "sell_by_length": False,
                    "quantity": 2,
                    "variant_value_ids": [v30["id"]],
                }
            ],
        },
    )
    print("devis:", status)
    if status >= 400:
        print("   erreur:", quote)
        # le produit est peut-être vendu au ml : on retente avec des coupes
        status, quote = call(
            "POST", "/sales/quotes",
            {
                "partner_id": 1,
                "lines": [
                    {
                        "product_id": tole["id"],
                        "sell_by_length": True,
                        "unit_price": 0,
                        "variant_value_ids": [v30["id"]],
                        "cuts": [{"quantity": 1, "length": 4}],
                    }
                ],
            },
        )
        print("devis (au ml):", status)
    if status < 400 and quote:
        for line in quote.get("lines", []):
            print(
                "   ligne:", line.get("description"), "| variante:", line.get("variant_name"),
                "| prix:", line.get("unit_price"), "| total:", line.get("line_total"),
            )
        print("   total devis:", quote.get("total_amount"))
        call("DELETE", f"/sales/quotes/{quote['id']}")  # nettoyage

    # 5. Garde-fou : attribut non déclaré sur un autre produit
    autre = next((p for p in products if p["id"] != tole["id"]), None)
    if autre:
        status, error = call(
            "POST", "/sales/quotes",
            {
                "partner_id": 1,
                "lines": [
                    {
                        "product_id": autre["id"],
                        "quantity": 1,
                        "variant_value_ids": [v30["id"]],
                    }
                ],
            },
        )
        print("garde-fou produit sans attribut:", status, error.get("detail"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
