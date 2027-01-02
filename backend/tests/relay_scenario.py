"""Un serveur et un poste relais face à face (lancé par test_relay.py).

Chaque ERP est un vrai processus, avec sa base : couper internet revient à
arrêter le serveur.
"""
from __future__ import annotations

import os
import random
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
FOLDER = Path(sys.argv[1])
ADMIN = {"email": "chef@exemple.ci", "password": "Essai-2027!"}
SELLER = {"email": "jean@exemple.ci", "password": "Essai-2027!"}
API = "/api/v1"
#: SQLite ne contrôle pas les liens entre tables par défaut ; PostgreSQL, si.
LAUNCH = """
import sys, uvicorn
from sqlalchemy import Engine, event
@event.listens_for(Engine, "connect")
def strict(connection, record):
    connection.execute("PRAGMA foreign_keys=ON")
uvicorn.run("app.main:app", port=int(sys.argv[1]))
"""
BEGIN = time.monotonic()
HTTP = httpx.Client()


def free_port() -> int:
    # Tiré au sort : deux parcours lancés ensemble ne prennent pas le même.
    while True:
        port = random.randint(20000, 45000)
        with closing(socket.socket()) as probe:
            if probe.connect_ex(("127.0.0.1", port)):
                return port


class Erp:
    """Un ERP en marche sur sa propre base."""

    def __init__(self, name: str, relay: bool):
        self.base = FOLDER / f"{name}.db"
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.log = open(FOLDER / f"{name}.log", "a", encoding="utf-8")
        self.env = {
            **os.environ,
            "DATABASE_URL": f"sqlite+aiosqlite:///{self.base.as_posix()}",
            "LOCAL_STORAGE_PATH": str(FOLDER / f"{name}-fichiers"),
            "BACKUP_DIR": str(FOLDER / f"{name}-sauvegardes"),
            "RELAY_MODE": "true" if relay else "false", "RELAY_PING_SECONDS": "1",
            "DEBUG": "false", "BOOTSTRAP_ON_STARTUP": "false", "DOCS_ENABLED": "false",
            "MAIL_DRY_RUN": "true", "REDIS_URL": "redis://127.0.0.1:1/0", "ENVIRONMENT": "development", "SITE_URL": "", "S3_ACCESS_KEY": "", "S3_SECRET_KEY": "",
            "SECRET_KEY": f"essai-{name}-" + "x" * 40,
            "PYTHONPATH": str(BACKEND), "PYTHONIOENCODING": "utf-8",
        }
        self.process: subprocess.Popen | None = None
        self.auth: dict[str, str] = {}

    def start(self) -> None:
        assert self.process is None, "déjà démarré"
        print(f"{time.monotonic() - BEGIN:.0f} s : {self.base.stem} démarre", flush=True)
        self.process = subprocess.Popen(
            [sys.executable, "-c", LAUNCH, str(self.port)],
            cwd=BACKEND, env=self.env, stdout=self.log, stderr=self.log,
        )
        wait(lambda: HTTP.get(f"{self.url}/health").status_code == 200, "démarrage")

    def stop(self) -> None:
        if self.process:
            self.process.kill()
            self.process.wait()
            self.process = None

    def call(self, method: str, path: str, expect: int | None = None, **options):
        answer = HTTP.request(
            method, f"{self.url}{API}{path}", headers=self.auth, timeout=30,
            follow_redirects=True, **options
        )
        if expect is None:
            assert answer.status_code < 400, (method, path, answer.status_code, answer.text)
        else:
            assert answer.status_code == expect, (method, path, answer.status_code, answer.text)
        return answer.json() if answer.content else None

    def login(self, who: dict[str, str], agency: int | None = None) -> None:
        self.auth = {}
        token = self.call("POST", "/core/auth/login", json=who)
        self.auth = {"Authorization": f"Bearer {token['access_token']}"}
        if token["requires_agency_selection"]:
            token = self.call("POST", "/core/auth/select-agency", json={"agency_id": agency})
            self.auth = {"Authorization": f"Bearer {token['access_token']}"}

    def sql(self, query: str, *args) -> list[tuple]:
        with closing(sqlite3.connect(self.base, timeout=20)) as connection, connection:
            return connection.execute(query, args).fetchall()


def wait(check, what: str, seconds: float = 40) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if check():
                return
        except (httpx.HTTPError, sqlite3.OperationalError):
            pass
        time.sleep(0.2)
    raise AssertionError(f"délai dépassé : {what}")


def quote(partner: int, product: int, quantity: float = 2, **more) -> dict:
    return {
        "partner_id": partner, "tax_percent": 18,
        "lines": [{
            "product_id": product, "description": "Ciment", "quantity": quantity,
            "unit_price": 5000,
        }],
        **more,
    }


def install(server: Erp):
    """Entreprise, deux succursales, et de quoi créer des comptes."""
    server.start()
    server.call("POST", "/core/setup/admin", json={
        **ADMIN, "company_name": "Essai", "company_code": "ESS",
        "first_name": "Awa", "last_name": "Chef",
    })
    server.login(ADMIN)
    server.call("POST", "/core/setup/company", json={
        "name": "Essai", "phone": "0700000000", "street": "Rue 1", "city": "Abidjan",
        "country": "Côte d'Ivoire",
    })
    here = server.sql("select id from agencies")[0][0]
    server.sql("update agencies set short_code = 'AZG' where id = ?", here)
    away = server.call("POST", "/core/agencies", json={"name": "Autre", "short_code": "AUT"})["id"]
    server.login(ADMIN, here)

    # Responsable de la succursale, et un autre compte qui n'y travaille pas.
    role = server.sql("select id from roles where code = 'admin'")
    columns = [c[1] for c in server.sql("pragma table_info(users)")]
    def account(email: str, agency: int, code: str) -> int:
        row = dict(zip(columns, server.sql("select * from users where email = ?", ADMIN["email"])[0]))
        row |= {"id": None, "email": email, "agency_id": agency, "is_superuser": 0,
                "first_name": "Jean", "last_name": "Kouassi", "short_code": code}
        marks = ",".join("?" * len(row))
        server.sql(f"insert into users ({','.join(row)}) values ({marks})", *row.values())
        user = server.sql("select id from users where email = ?", email)[0][0]
        if role:
            server.sql("insert into users_roles (user_id, role_id) values (?, ?)", user, role[0][0])
        server.sql("insert into user_agencies (user_id, agency_id, is_default) values (?, ?, 1)",
                   user, agency)
        return user
    assert role, "rôle administrateur absent"
    return here, away, account


def attach(server: Erp, relay: Erp, agency: int) -> int:
    """Déclare un poste, le rattache et attend la première réception."""
    post = server.call("POST", "/core/relay/posts", json={"name": "Relais", "agency_id": agency})
    relay.start()
    relay.call("POST", "/core/relay/local/pair",
               json={"server_url": server.url, "code": post["code"]})
    wait(lambda: relay.call("GET", "/core/setup/status")["relay"] == "ready", "première réception")
    return post["id"]


def clean_logs() -> None:
    """Aucune erreur interne pendant le parcours."""
    for erp in ("serveur", "relais"):
        text = (FOLDER / f"{erp}.log").read_text(encoding="utf-8", errors="replace")
        for sign in ('" 500 ', "Synchronisation interrompue", "Dépôt illisible"):
            assert sign not in text, text[max(text.index(sign) - 500, 0):][:4000]


def main(server: Erp, relay: Erp) -> None:
    here, away, account = install(server)
    seller = account(SELLER["email"], here, "JK")
    account("loin@exemple.ci", away, "LO")

    product = server.call("POST", "/catalogue/products", json={
        "name": "Ciment", "selling_price": 5000, "sale_mode": "unit",
    })["id"]
    color = server.call("POST", "/catalogue/properties", json={"name": "Couleur", "values": ["Bleu", "Rouge"]})
    blue, red = (value["id"] for value in color["values"])
    server.sql("insert into product_property_links (product_id, property_id, position, company_id,"
               " created_at, updated_at) values (?, ?, 0, 1, '2027-01-01', '2027-01-01')",
               product, color["id"])
    shared = server.call("POST", "/crm/partners", json={"name": "Client commun", "role": "client"})["id"]
    other = server.call("POST", "/crm/partners", json={"name": "Autre client", "role": "client"})["id"]
    old = server.call("POST", "/sales/quotes", json=quote(shared, product))
    contested = server.call("POST", "/sales/quotes", json=quote(shared, product))
    photo = FOLDER / "serveur-fichiers" / "watermark.png"
    photo.parent.mkdir(exist_ok=True)
    photo.write_bytes(b"filigrane")
    (photo.parent / "justificatif.pdf").write_bytes(b"prive")
    server.sql("insert into settings (company_id, key, value, type, is_public, created_at, updated_at)"
               " values (1, 'com_smtp_password', 'secret-smtp', 'string', 0, '2027-01-01', '2027-01-01')")

    # --- Rattachement -------------------------------------------------- #
    post = server.call("POST", "/core/relay/posts", json={"name": "Relais AZG", "agency_id": here})
    relay.start()
    assert relay.call("GET", "/core/setup/status")["relay"] == "pair"
    relay.call("POST", "/core/setup/admin", 409, json={})
    pair = {"server_url": server.url, "code": "AAAAA-AAAAA"}
    relay.call("POST", "/core/relay/local/pair", 400, json=pair)
    pair["code"] = post["code"]
    assert relay.call("POST", "/core/relay/local/pair", json=pair)["relay_name"] == "Relais AZG"
    server.call("POST", "/core/relay/pair", 400, json={"code": post["code"], "schema_id": "x"})
    wait(lambda: relay.call("GET", "/core/setup/status")["relay"] == "ready", "première réception")

    hashes = dict(relay.sql("select email, password_hash from users"))
    assert hashes[ADMIN["email"]] == hashes["loin@exemple.ci"] == "!"
    assert hashes[SELLER["email"]].startswith("$2")
    assert not relay.sql("select 1 from settings where value like '%secret-smtp%'")
    files = FOLDER / "relais-fichiers"
    assert (files / "watermark.png").read_bytes() == b"filigrane"
    assert not (files / "justificatif.pdf").exists()
    relay.auth = {}
    relay.call("POST", "/core/auth/login", 401, json=ADMIN)
    relay.login(SELLER)
    status = relay.call("GET", "/core/relay/local/status")
    assert status["online"] and status["pending"] == [], status
    assert relay.call("GET", f"/sales/quotes/{old['id']}")["reference"] == old["reference"]
    assert server.call("GET", "/core/relay/local/status") == {"relay": False}

    # --- En ligne : numéro de la série normale --------------------------- #
    sent = lambda: not relay.call("GET", "/core/relay/local/status")["pending"]  # noqa: E731
    online = relay.call("POST", "/sales/quotes", json=quote(shared, product))
    assert "JK" not in online["reference"] and online["id"] >= 10_000_000, online
    wait(sent, "envoi en ligne")
    seen = server.call("GET", f"/sales/quotes/{online['id']}")
    assert seen["reference"] == online["reference"] and seen["amount_total"] == online["amount_total"]
    # Le serveur garde sa propre plage d'identifiants.
    mine = server.call("POST", "/sales/quotes", json=quote(shared, product))
    assert mine["id"] < 10_000_000, mine["id"]
    assert mine["reference"] != online["reference"]

    # --- Coupure -------------------------------------------------------- #
    server.stop()
    client = relay.call("POST", "/crm/partners", json={
        "name": "Client hors ligne", "role": "client", "phone": "0701020304",
        "customer_account": "4111001",
        "contacts": [{"first_name": "Ali", "last_name": "Koné"}],
        "addresses": [{"line_1": "Rue 9", "city": "Agboville"}],
    })
    site = relay.call("POST", f"/crm/sites?partner_id={client['id']}", json={"name": "Villa 4"})
    offline = relay.call("POST", "/sales/quotes", json=quote(client["id"], product, site_id=site["id"]))
    assert offline["reference"].endswith("JK"), offline["reference"]
    offline = relay.call("PUT", f"/sales/quotes/{offline['id']}", json=quote(client["id"], product, 7))
    relay.call("PUT", f"/crm/partners/{other}", json={"phone": "0799999999"})
    relay.call("PUT", f"/sales/quotes/{old['id']}", json=quote(shared, product, 30))
    relay.call("PUT", f"/sales/quotes/{contested['id']}", json=quote(shared, product, 40))
    assert b"%PDF" in HTTP.get(
        f"{relay.url}{API}/sales/quotes/{offline['id']}/print", headers=relay.auth, timeout=60
    ).content[:10]
    for method, path in (
        ("POST", f"/sales/quotes/{offline['id']}/invoice"), ("DELETE", f"/crm/partners/{other}"),
        ("POST", "/catalogue/products"), ("PUT", "/core/settings/relay_rules"),
        ("POST", "/payments/payments"),
    ):
        relay.call(method, path, 409, json={})
    # Combinaison de valeurs jamais vendue : la variante naît sur le relais…
    painted = quote(shared, product)
    painted["lines"][0]["variant_value_ids"] = [blue]
    painted = relay.call("POST", "/sales/quotes", json=painted)
    assert painted["lines"][0]["variant_name"] == "Bleu"
    status = relay.call("GET", "/core/relay/local/status")
    assert not status["online"] and len(status["pending"]) == 7, status

    # Le poste redémarre pendant la coupure : rien n'est perdu.
    relay.stop()
    relay.start()
    relay.login(SELLER)
    assert len(relay.call("GET", "/core/relay/local/status")["pending"]) == 7

    # --- Retour d'internet ------------------------------------------------ #
    server.start()
    server.login(ADMIN, here)
    wait(sent, "envoi au retour d'internet")
    seen = server.call("GET", f"/sales/quotes/{offline['id']}")
    assert seen["reference"] == offline["reference"]
    assert seen["amount_total"] == offline["amount_total"]
    assert [line["quantity"] for line in seen["lines"]] == [7]
    partner = server.call("GET", f"/crm/partners/{client['id']}")
    assert partner["name"] == "Client hors ligne" and partner["customer_account"], partner
    assert server.sql("select count(*) from contacts where partner_id = ?", client["id"])[0][0] == 1
    assert server.sql("select created_by from quotes where id = ?", offline["id"])[0][0] == seller
    assert server.call("GET", f"/sales/quotes/{old['id']}")["lines"][0]["quantity"] == 30
    local = server.sql(
        "select phone, agency_id from partners where override_of_id = ?", other)
    assert local == [("0799999999", here)], local
    history = server.sql(
        "select count(*) from audit_logs where entity_type = 'quote' and entity_id = ?", offline["id"])
    assert history[0][0] >= 2, history
    # Les détails du relais prennent les identifiants du serveur.
    wait(lambda: relay.sql("select id from quote_lines where quote_id = ?", offline["id"])
         == server.sql("select id from quote_lines where quote_id = ?", offline["id"]), "relecture")
    assert relay.call("GET", f"/crm/partners/{client['id']}")["customer_account"]
    assert server.call("GET", "/core/relay/conflicts") == []
    # … et le serveur lui donne son identifiant définitif.
    variants = "select id, name_suffix from product_variants order by id"
    assert [name for _, name in server.sql(variants)] == ["Bleu"]
    wait(lambda: relay.sql(variants) == server.sql(variants), "variante reprise")
    line = "select variant_id from quote_lines where quote_id = ?"
    wait(lambda: relay.sql(line, painted["id"]) == server.sql(line, painted["id"])
         == [(server.sql(variants)[0][0],)], "variante du devis")

    # --- Modifié des deux côtés -------------------------------------------- #
    # Le serveur change le devis pendant que le relais est arrêté, sans que le
    # relais l'ait relu : on coupe, on modifie ici, puis là-bas.
    relay.stop()
    server.call("PUT", f"/sales/quotes/{contested['id']}", json=quote(shared, product, 11))
    server.call("PUT", f"/crm/partners/{shared}", json={"phone": "0100000000"})
    server.stop()
    relay.start()
    relay.login(SELLER)
    relay.call("PUT", f"/sales/quotes/{contested['id']}", json=quote(shared, product, 99))
    relay.call("PUT", f"/crm/partners/{shared}", json={"phone": "0200000000"})
    follow = relay.call("POST", "/sales/quotes", json=quote(
        relay.sql("select id from partners where override_of_id = ?", shared)[0][0], product))
    server.start()
    server.login(ADMIN, here)
    wait(sent, "envoi après conflit")
    assert server.call("GET", f"/sales/quotes/{contested['id']}")["lines"][0]["quantity"] == 11
    wait(lambda: relay.call("GET", f"/sales/quotes/{contested['id']}")["lines"][0]["quantity"] == 11,
         "version du serveur reprise")
    conflicts = server.call("GET", "/core/relay/conflicts")
    assert {item["table"] for item in conflicts} == {"quotes", "partners"}, conflicts
    payload = next(item for item in conflicts if item["table"] == "quotes")["payload"]
    assert payload["_children"]["quote_lines"][0]["quantity"] == "99"
    # Une seule fiche locale par client, et le devis qui la citait suit.
    kept = server.sql("select id, phone from partners where override_of_id = ?", shared)
    assert len(kept) == 1 and kept[0][1] == "0100000000", kept
    for erp in (server, relay):
        assert erp.sql("select partner_id from quotes where id = ?", follow["id"]) == [(kept[0][0],)]
        assert erp.sql("select id from partners where override_of_id = ?", shared) == [(kept[0][0],)]
    server.call("POST", f"/core/relay/conflicts/{conflicts[0]['id']}/resolve")
    assert len(server.call("GET", "/core/relay/conflicts")) == 1

    # --- Poste révoqué puis rattaché de nouveau ----------------------------- #
    listed = server.call("GET", "/core/relay/posts")["posts"][0]
    assert listed["pending_count"] == 0 and listed["last_sync_at"] and listed["conflicts"] == 1
    server.call("POST", f"/core/relay/posts/{post['id']}/revoke")
    relay.call("POST", "/core/relay/local/sync")
    wait(lambda: "autorisé" in (relay.call("GET", "/core/relay/local/status")["last_error"] or ""),
         "révocation vue")
    late = relay.call("POST", "/sales/quotes", json=quote(shared, product))
    assert late["reference"].endswith("JK")
    pair["code"] = server.call("POST", f"/core/relay/posts/{post['id']}/code")["code"]
    relay.call("POST", "/core/relay/local/pair", json=pair)
    wait(sent, "envoi après nouveau rattachement")
    assert server.call("GET", f"/sales/quotes/{late['id']}")["reference"] == late["reference"]

    # --- Écarts restants : aucun -------------------------------------------- #
    relay.call("POST", "/core/relay/local/sync")
    time.sleep(3)
    for name in ("quotes", "quote_lines", "partners", "contacts", "sites", "products"):
        columns = "id, company_id" + (", reference, amount_total" if name == "quotes" else "")
        query = f"select {columns} from {name} order by id"
        assert relay.sql(query) == server.sql(query), name
    clean_logs()


def run(scenario) -> None:  # noqa: ANN001
    """Deux bases neuves, puis le parcours."""
    first, second = Erp("serveur", relay=False), Erp("relais", relay=True)
    blank = os.environ.get("RELAY_BLANK_DB")
    if blank:
        shutil.copy(blank, first.base)
    else:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND,
            env=first.env, stdout=first.log, stderr=first.log, check=True,
        )
    shutil.copy(first.base, second.base)
    try:
        scenario(first, second)
        print("PARCOURS COMPLET")
    finally:
        first.stop()
        second.stop()


if __name__ == "__main__":
    run(main)
