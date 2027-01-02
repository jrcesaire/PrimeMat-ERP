"""Ventes sans internet : commandes, stock et livraisons (lancé par test_relay.py).

Mêmes deux ERP réels que ``relay_scenario`` ; ici le poste vend pendant les
coupures, parfois en même temps que le serveur, et les deux stocks doivent
finir identiques.
"""
from __future__ import annotations

from relay_scenario import ADMIN, SELLER, Erp, attach, clean_logs, install, quote, run, wait

#: Tables qui doivent être identiques des deux côtés une fois l'échange terminé.
SAME = {
    "quotes": "id, reference, status, amount_total",
    "sales_orders": "id, reference, status, quote_id, partner_id, amount_total",
    "sales_order_lines": "id, order_id, quantity_ordered, quantity_reserved, quantity_delivered",
    "delivery_notes": "id, reference, status, order_id, stock_consumed_at is null, delivery_date",
    "delivery_lines": "id, delivery_id, order_line_id, product_id, quantity",
    "stock_movements": "id, movement_type, warehouse_id, product_id, quantity, reference_id",
    "stock_levels": "id, warehouse_id, product_id, quantity_on_hand, quantity_reserved",
    "stock_reservations": "id, level_id, order_id, quantity, status",
}


#: Le poste ne reçoit que les ventes de sa succursale.
ONLY = {
    "sales_order_lines": "order_id in (select id from sales_orders where agency_id = {0})",
    "delivery_lines": "delivery_id in (select id from delivery_notes where agency_id = {0})",
    "stock_reservations": "order_id in (select id from sales_orders where agency_id = {0})",
    "stock_levels": "1 = 1",
}


class Shop:
    """Gestes d'un vendeur sur l'un des deux ERP."""

    def __init__(self, erp: Erp):
        self.erp = erp

    def quote(self, partner: int, product: int, quantity: float, **more) -> dict:
        return self.erp.call("POST", "/sales/quotes", json=quote(partner, product, quantity, **more))

    def confirm(self, quote_id: int) -> dict:
        return self.erp.call("POST", f"/sales/quotes/{quote_id}/confirm")

    def sell(self, partner: int, product: int, quantity: float, **more) -> dict:
        return self.confirm(self.quote(partner, product, quantity, **more)["id"])

    def note(self, order_id: int) -> dict:
        return self.erp.call("POST", "/delivery/notes/from-order", json={"order_id": order_id})

    def status(self, note_id: int, status: str, expect: int | None = None, **more):  # noqa: ANN201
        return self.erp.call("POST", f"/delivery/notes/{note_id}/status", expect,
                             json={"status": status, **more})

    def deliver(self, order_id: int, **more) -> dict:
        note = self.note(order_id)
        self.status(note["id"], "in_progress")
        return self.status(note["id"], "delivered", **more)

    def pay(self, order: dict, amount: float | None = None) -> dict:
        bill = self.erp.call("POST", "/invoicing/invoices/from-order", json={"order_id": order["id"]})
        self.erp.call("POST", f"/invoicing/invoices/{bill['id']}/post")
        self.erp.call("POST", "/payments/payments", json={
            "partner_id": order["partner_id"], "invoice_id": bill["id"],
            "amount": amount or bill["amount_total"], "method": "cash",
        })
        return bill

    def stock(self, product: int, warehouse: int) -> tuple[float, float]:
        rows = self.erp.sql("select quantity_on_hand, quantity_reserved from stock_levels"
                            " where product_id = ? and warehouse_id = ?", product, warehouse)
        return rows[0] if rows else (0, 0)

    def move(self, kind: str, warehouse: int, product: int, quantity: float, **more) -> dict:
        return self.erp.call("POST", "/stock/movements", json={
            "movement_type": kind, "warehouse_id": warehouse, "product_id": product,
            "quantity": quantity, **more,
        })


def main(server: Erp, relay: Erp) -> None:
    here, away, account = install(server)
    account(SELLER["email"], here, "JK")
    hq, shop = Shop(server), Shop(relay)

    def product(name: str, **more) -> int:
        return server.call("POST", "/catalogue/products", json={
            "name": name, "selling_price": 5000, "sale_mode": "unit", **more})["id"]

    def client(name: str) -> int:
        return server.call("POST", "/crm/partners", json={"name": name, "role": "client"})["id"]

    def online() -> None:
        if server.process is None:
            server.start()
            server.login(ADMIN, here)
        wait(lambda: not relay.call("GET", "/core/relay/local/status")["pending"], "envoi")
        same()

    def cut(change=None) -> None:  # noqa: ANN001
        """Coupe internet ; ``change`` : ce que le serveur fait sans le poste."""
        if change:
            relay.stop()
            change()
        server.stop()
        if change:
            relay.start()
            relay.login(SELLER)

    def same() -> None:
        relay.call("POST", "/core/relay/local/sync")
        for name, columns in SAME.items():
            only = ONLY.get(name, "agency_id = {0}").format(here)
            query = f"select {columns} from {name} where {only} order by id"
            try:
                wait(lambda query=query: relay.sql(query) == server.sql(query), name, 15)
            except AssertionError:
                left, right = set(relay.sql(query)), set(server.sql(query))
                raise AssertionError((name, "relais", left - right, "serveur", right - left)) from None
        # Le stock réservé est toujours la somme des réservations en cours.
        gaps = server.sql(
            "select l.id, l.quantity_reserved, coalesce(sum(r.quantity), 0) from stock_levels l"
            " left join stock_reservations r on r.level_id = l.id and r.status = 'active'"
            " group by l.id having abs(l.quantity_reserved - coalesce(sum(r.quantity), 0)) > 0.001")
        assert not gaps, gaps

    def queue() -> list[str]:
        """Fiches à envoyer ; une commande jamais partie puis annulée n'en est plus une."""
        return [item["label"] for item in relay.call("GET", "/core/relay/local/status")["pending"]
                if "supprimée" not in item["label"]]

    def conflicts(*expected: str) -> None:
        """Avis attendus, puis marqués comme vérifiés."""
        found = server.call("GET", "/core/relay/conflicts")
        assert sorted(item["table"] for item in found) == sorted(expected), found
        for item in found:
            server.call("POST", f"/core/relay/conflicts/{item['id']}/resolve")

    metal = server.call("POST", "/catalogue/categories", json={"name": "Tôles", "sale_mode": "length"})
    cement, nail, brick = product("Ciment"), product("Clou"), product("Brique")
    sheet = product("Tôle", category_id=metal["id"], price_per_meter=1000)
    store = server.call("POST", "/stock/warehouses", json={"name": "Dépôt"})["id"]
    small = server.call("POST", "/stock/warehouses", json={"name": "Magasin", "agency_id": here})["id"]
    hq.move("inbound", store, cement, 1000, unit_cost=4000)
    hq.move("inbound", store, sheet, 500)
    hq.move("inbound", store, brick, 30)
    awa, ben, cas, dia, eli, fia = (
        client(name) for name in ("Awa", "Ben", "Cas", "Dia", "Eli", "Fia"))
    # Dia doit déjà 177 000 FCFA dans l'autre succursale.
    server.login(ADMIN, away)
    debt = hq.sell(dia, cement, 30)
    hq.deliver(debt["id"], credit_override=True)
    server.login(ADMIN, here)
    prepaid = hq.sell(awa, cement, 100)
    hq.pay(prepaid)
    planned = server.sql("select id from delivery_notes where order_id = ?", prepaid["id"])[0][0]
    attach(server, relay, here)
    relay.login(SELLER)
    assert shop.stock(cement, store) == (970, 100)
    assert relay.sql("select partner_id, amount from relay_balances") == [(dia, 177000)]

    # --- En ligne : numéros de la série normale ---------------------------- #
    first = shop.sell(ben, cement, 10)
    assert first["reference"].startswith("COM-AZG-") and first["status"] == "confirmed", first
    wait(lambda: server.sql("select 1 from sales_orders where id = ?", first["id"]), "commande")
    assert hq.stock(cement, store) == (970, 110)
    undone = shop.sell(ben, cement, 5)
    online()

    # --- Coupure : parcours complet ------------------------------------------ #
    cut()
    order = shop.sell(cas, cement, 20)
    assert order["reference"].startswith("COM-AZGH-"), order["reference"]
    assert shop.stock(cement, store) == (970, 135)
    note = shop.note(order["id"])
    assert note["reference"].startswith("BL-AZGH-"), note["reference"]
    relay.call("POST", "/delivery/notes/from-order", 400, json={"order_id": order["id"]})
    shop.status(note["id"], "in_progress")
    # 118 000 FCFA non payés : l'accord d'un responsable suffit, puis plus rien.
    refusal = shop.status(note["id"], "delivered", 409)
    assert refusal["detail"]["code"] == "credit_limit", refusal
    shop.status(note["id"], "delivered", credit_override=True)
    assert shop.stock(cement, store) == (950, 115)
    second = shop.note(shop.sell(cas, cement, 20)["id"])
    assert shop.status(second["id"], "delivered", 409, credit_override=True)["detail"]["code"] \
        == "credit_blocked"
    # Dette connue dans l'autre succursale : 177 000 + 29 500 dépasse le plafond.
    third = shop.note(shop.sell(dia, cement, 5)["id"])
    refusal = shop.status(third["id"], "delivered", 409, credit_override=True)
    assert refusal["detail"]["code"] == "credit_blocked" and "177 000" in refusal["detail"]["message"]
    # Vente payée avant la coupure : elle part sans accord.
    shop.status(planned, "delivered")
    # Commande annulée avant d'avoir été envoyée, puis une autre déjà envoyée.
    gone = shop.sell(ben, cement, 7)
    before = shop.stock(cement, store)
    for item in (gone, undone):
        relay.call("POST", f"/sales/quotes/{item['quote_id']}/cancel")
    assert shop.stock(cement, store) == (before[0], before[1] - 12)
    # Article jamais stocké : réception sur place, puis vente.
    shop.move("inbound", small, nail, 50, unit_cost=100)
    nails = shop.sell(ben, nail, 8)
    assert shop.stock(nail, small) == (50, 8)
    shop.deliver(nails["id"], credit_override=True)
    assert shop.stock(nail, small) == (42, 0)
    # Inventaire : 3 clous de moins que prévu.
    shop.move("adjustment", small, nail, 39)
    # Au mètre, avec des coupes : 2 × 5 m + 3 × 4 m.
    cuts = quote(ben, sheet, 5)
    cuts["lines"][0] |= {"sell_by_length": True, "unit_price": 1000, "unit": "m", "cuts": [
        {"quantity": 2, "length": 5}, {"quantity": 3, "length": 4}]}
    sheets = shop.confirm(relay.call("POST", "/sales/quotes", json=cuts)["id"])
    shop.deliver(sheets["id"], credit_override=True)
    assert shop.stock(sheet, store) == (478, 0)
    # Commande directe, corrigée avant d'être confirmée.
    direct = relay.call("POST", "/sales/orders", json={
        "partner_id": ben, "lines": [{"product_id": cement, "quantity_ordered": 3, "unit_price": 5000}]})
    relay.call("PUT", f"/sales/orders/{direct['id']}", json={
        "lines": [{"product_id": cement, "quantity_ordered": 4, "unit_price": 5000}]})
    relay.call("POST", f"/sales/orders/{direct['id']}/confirm")
    relay.call("PATCH", f"/delivery/notes/{second['id']}/schedule", json={"expected_date": "2027-02-01"})
    relay.call("POST", f"/sales/quotes/{order['quote_id']}/history/notes", json={"text": "Client pressé"})
    for path in (f"/delivery/notes/{note['id']}/print", f"/sales/orders/{order['id']}"):
        relay.call("GET", path) if "print" not in path else None
    waiting = queue()
    assert len(waiting) >= 20, waiting
    relay.stop()
    relay.start()
    relay.login(SELLER)
    assert queue() == waiting
    online()
    conflicts()
    assert hq.stock(nail, small) == (39, 0) and hq.stock(sheet, store) == (478, 0)
    assert hq.stock(cement, store)[0] == 970 - 20 - 100
    assert server.call("GET", f"/sales/orders/{order['id']}")["reference"] == order["reference"]
    assert not server.sql("select 1 from sales_orders where id in (?, ?)", gone["id"], undone["id"])
    assert server.sql("select count(*) from audit_logs where entity_type = 'delivery'"
                      " and entity_id = ? and user_id is not null", note["id"])[0][0] >= 3
    assert server.sql("select count(*) from sales_order_line_cuts")[0][0] == 2
    # La dette née sur le poste compte maintenant partout.
    credit = server.call("GET", f"/delivery/notes/{second['id']}/credit")
    assert credit["other_due"] == 118000, credit
    # Le serveur facture et encaisse la vente faite hors ligne ; le poste le voit.
    hq.pay(server.call("GET", f"/sales/orders/{order['id']}"))
    relay.call("POST", "/core/relay/local/sync")
    wait(lambda: relay.sql("select 1 from invoices where order_id = ? and status = 'paid'", order["id"]),
         "facture reçue")
    same()

    # --- Des deux côtés à la fois ---------------------------------------------- #
    twice = shop.quote(eli, cement, 2)
    edited = shop.quote(eli, cement, 2)
    both = shop.sell(eli, cement, 3)
    replaced = shop.sell(eli, cement, 4)
    kept = shop.sell(eli, cement, 6)
    left, stayed = shop.sell(fia, cement, 5), shop.sell(fia, cement, 1)
    online()

    def elsewhere() -> None:
        hq.confirm(twice["id"])
        server.call("PUT", f"/sales/quotes/{edited['id']}", json=quote(eli, cement, 9))
        hq.deliver(both["id"], credit_override=True)
        hq.note(replaced["id"])
        server.call("POST", "/invoicing/invoices/from-order", json={"order_id": kept["id"]})
        for item in (left, stayed):
            server.call("POST", f"/sales/quotes/{item['quote_id']}/cancel")
        hq.move("outbound", store, brick, 22)

    cut(elsewhere)
    mine = shop.confirm(twice["id"])
    shop.deliver(mine["id"], credit_override=True)
    wins = shop.confirm(edited["id"])
    shop.deliver(both["id"], credit_override=True)
    paper = shop.deliver(replaced["id"], credit_override=True)
    relay.call("POST", f"/sales/quotes/{kept['quote_id']}/cancel")
    shop.deliver(left["id"], credit_override=True)
    idle = shop.note(stayed["id"])
    last = shop.sell(cas, brick, 20)
    shop.deliver(last["id"], credit_override=True)
    online()
    conflicts(
        "sales_orders",                       # devis confirmé des deux côtés
        "quotes",                             # devis modifié là-bas, confirmé ici
        "delivery_notes", "stock_movements",  # vente livrée des deux côtés
        "quotes", "sales_orders",             # annulée ici, facturée là-bas
        "sales_orders",                       # annulée là-bas, livrée ici
        "sales_orders", "delivery_notes",     # annulée là-bas, bon préparé ici
        "stock_levels",                       # briques vendues deux fois
    )
    orders = server.sql("select id from sales_orders where quote_id = ?", twice["id"])
    assert len(orders) == 1 and orders[0][0] < 10_000_000, orders
    assert server.sql("select quantity_delivered from sales_order_lines where order_id = ?",
                      orders[0][0]) == [(2,)]
    assert server.sql("select status from delivery_notes where order_id = ?", orders[0][0]) \
        == [("delivered",)]
    assert server.sql("select status, amount_total from quotes where id = ?", edited["id"]) \
        == [("confirmed", 11800)]
    assert server.sql("select amount_total from sales_orders where id = ?", wins["id"]) == [(11800,)]
    assert server.sql("select count(*) from delivery_notes where order_id = ?", both["id"]) == [(1,)]
    assert server.sql("select reference, status from delivery_notes where order_id = ? order by id",
                      replaced["id"])[1] == (paper["reference"], "delivered")
    assert server.sql("select status from sales_orders where id = ?", kept["id"]) == [("confirmed",)]
    assert hq.stock(brick, store)[0] == -12
    assert server.sql("select status from sales_orders where id = ?", left["id"]) == [("confirmed",)]
    assert not server.sql("select 1 from sales_orders where id = ?", stayed["id"])
    assert not relay.sql("select 1 from delivery_notes where id = ?", idle["id"])
    # Ciment : 2 (twice) + 3 (both, une seule fois) + 4 (replaced) + 5 (left).
    assert hq.stock(cement, store)[0] == 850 - 14

    # --- Une pièce supprimée ne prête pas son identifiant, même après un arrêt --- #
    cut()
    first = shop.sell(fia, nail, 1)
    relay.call("POST", f"/sales/quotes/{first['quote_id']}/cancel")
    relay.stop()
    relay.start()
    relay.login(SELLER)
    assert shop.sell(fia, nail, 1)["id"] > first["id"]
    online()
    conflicts()

    # --- Poste toujours utilisable ensuite --------------------------------------- #
    shop.deliver(shop.sell(fia, nail, 1)["id"], credit_override=True)
    online()
    conflicts()
    clean_logs()


if __name__ == "__main__":
    run(main)
