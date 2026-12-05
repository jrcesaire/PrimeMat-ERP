"""
Suite autonome — accueil et journal de la console (phase 7).

Vérifie de bout en bout, sur une base SQLite temporaire et l'API réelle :

1. l'indicateur **produits retirés** est fourni par le serveur (module
   catalogue) et porté par l'accueil, avec sa base de comparaison ;
2. « À traiter » reste plafonné à **3** anomalies, dans l'ordre d'actionnabilité,
   et inclut désormais les produits retirés (FR-04) ;
3. le journal est **filtrable** (action, auteur, entité, période) et **paginé**,
   avec le total du filtre et non celui de la table ;
4. la liste des actions proposées au filtre vient des données, pas d'une liste
   écrite à la main ;
5. les écritures de disponibilité sont **journalisées** (Q-12) ;
6. un compte sans `admin:view` n'obtient rien (`403`).

Exécution :

    cd backend
    python test_admin_audit.py
"""
import asyncio
import os
import sys

DB_NAME = "test_admin_audit.db"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///./{DB_NAME}"
os.environ["BOOTSTRAP_ON_STARTUP"] = "true"
os.environ["FIRST_COMPANY_CODE"] = "ABC"
os.environ["FIRST_ADMIN_EMAIL"] = "admin@abc.com"
os.environ["FIRST_ADMIN_PASSWORD"] = "Admin@12345"

BACKEND = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BACKEND)
os.chdir(BACKEND)

_DB_PATH = os.path.join(BACKEND, DB_NAME)
if os.path.exists(_DB_PATH):
    os.remove(_DB_PATH)

import logging  # noqa: E402

logging.disable(logging.INFO)

CHECKS: list[tuple[str, bool]] = []


def check(label: str, condition: object, detail: str = "") -> None:
    ok = bool(condition)
    CHECKS.append((label, ok))
    suffix = "" if ok or not detail else f" — {detail}"
    print(("  OK  " if ok else "  KO  ") + label + suffix)


def reset_login_rate_limit() -> None:
    try:
        import redis

        from app.core.config import settings

        client = redis.Redis.from_url(
            settings.redis_url, socket_connect_timeout=1, socket_timeout=1
        )
        for key in client.scan_iter("rl:*@abc.com"):
            client.delete(key)
    except Exception:  # noqa: BLE001 — repli mémoire : rien à nettoyer
        pass


async def main() -> int:  # noqa: PLR0915
    from datetime import datetime, timedelta

    from httpx import ASGITransport, AsyncClient

    from app.core.database import Base, engine
    from app.core.services.seed_service import run_bootstrap_if_needed
    from app.main import app as fastapi_app

    import app.core.models  # noqa: F401
    import app.modules.catalogue.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await run_bootstrap_if_needed()
    reset_login_rate_limit()

    transport = ASGITransport(app=fastapi_app)
    async with AsyncClient(
        transport=transport, base_url="http://test", follow_redirects=True
    ) as client:

        async def login(email: str, password: str):  # noqa: ANN202
            return await client.post(
                "/api/v1/core/auth/login",
                json={"email": email, "password": password},
            )

        # ------------------------------------------------------------ #
        print("\n[0] Mise en place")
        response = await login("admin@abc.com", "Admin@12345")
        auth = {"Authorization": f"Bearer {response.json()['access_token']}"}
        hq_id = response.json().get("agency_id")

        response = await client.get("/api/v1/core/auth/me", headers=auth)
        company_id = response.json()["company_id"]

        # Un site sans compte, un produit retiré du siège, un compte sans rôle :
        # trois anomalies distinctes, donc un « À traiter » plein.
        response = await client.post(
            "/api/v1/core/agencies/",
            headers=auth,
            json={"name": "Site sans compte", "short_code": "SNC"},
        )
        check("site sans compte créé", response.status_code == 201, response.text[:200])

        response = await client.post(
            "/api/v1/core/users/",
            headers=auth,
            json={
                "email": "sansrole@abc.com",
                "first_name": "Sans",
                "last_name": "Role",
                "company_id": company_id,
                "password": "Sansrole@12345",
            },
        )
        check("compte sans rôle créé", response.status_code == 201, response.text[:200])

        response = await client.post(
            "/api/v1/catalogue/products",
            headers=auth,
            json={
                "name": "Produit accueil",
                "reference": "ACC-001",
                "selling_price": 1500,
            },
        )
        check("produit créé", response.status_code == 201, response.text[:200])
        product_id = response.json()["id"]

        response = await client.put(
            f"/api/v1/catalogue/agencies/{hq_id}/products",
            headers=auth,
            json={"items": [{"product_id": product_id, "is_active": False}]},
        )
        check("produit retiré du site", response.status_code == 200, response.text[:200])

        # ------------------------------------------------------------ #
        print("\n[1] Accueil : indicateur produits et « À traiter »")
        response = await client.get("/api/v1/core/admin/overview", headers=auth)
        check("accueil 200", response.status_code == 200, response.text[:300])
        overview = response.json()

        products = overview.get("products")
        check("indicateur produits présent", products is not None, str(products))
        check("1 produit retiré", (products or {}).get("disabled") == 1, str(products))
        check(
            "1 établissement concerné",
            (products or {}).get("agencies_affected") == 1,
            str(products),
        )
        check(
            "base de comparaison : catalogue",
            (products or {}).get("catalogue_total") == 1,
            str(products),
        )
        check(
            "l'indicateur mène à la liste filtrée",
            any(
                item["key"] == "products_disabled"
                and item["href"] == "/console/catalogue?statut=disabled"
                for item in overview["attention"]
            ),
            str([item["key"] for item in overview["attention"]]),
        )

        keys = [item["key"] for item in overview["attention"]]
        check("au plus 3 anomalies", len(keys) <= 3, str(keys))
        check(
            "ordre d'actionnabilité respecté",
            keys[:2] == ["users_without_role", "agencies_without_user"],
            str(keys),
        )
        check(
            "« jamais connecté » écarté quand la liste est pleine",
            "users_never_connected" not in keys,
            str(keys),
        )

        # ------------------------------------------------------------ #
        print("\n[2] Journal : lecture et filtres")
        response = await client.get("/api/v1/core/admin/audit", headers=auth)
        check("journal 200", response.status_code == 200, response.text[:300])
        page = response.json()
        check("entrées présentes", page["total"] > 0, str(page["total"]))
        check("page 1", page["page"] == 1, str(page["page"]))
        check(
            "tri du plus récent au plus ancien",
            all(
                page["items"][index]["created_at"]
                >= page["items"][index + 1]["created_at"]
                for index in range(len(page["items"]) - 1)
            ),
        )

        response = await client.get(
            "/api/v1/core/admin/audit", headers=auth, params={"action": "user.create"}
        )
        filtered = response.json()
        check(
            "filtre par action",
            filtered["total"] >= 1
            and all(item["action"] == "user.create" for item in filtered["items"]),
            str(filtered["total"]),
        )

        response = await client.get(
            "/api/v1/core/admin/audit", headers=auth, params={"actor": "admin@abc"}
        )
        by_actor = response.json()
        check(
            "filtre par auteur (e-mail partiel)",
            by_actor["total"] >= 1
            and all(
                "admin@abc" in (item["user_email"] or "")
                for item in by_actor["items"]
            ),
            str(by_actor["total"]),
        )

        response = await client.get(
            "/api/v1/core/admin/audit", headers=auth, params={"entity_type": "agency"}
        )
        by_entity = response.json()
        check(
            "filtre par entité",
            all(item["entity_type"] == "agency" for item in by_entity["items"]),
            str(by_entity["total"]),
        )

        tomorrow = (datetime.utcnow() + timedelta(days=1)).isoformat()
        response = await client.get(
            "/api/v1/core/admin/audit", headers=auth, params={"date_from": tomorrow}
        )
        check(
            "filtre par période : rien dans le futur",
            response.json()["total"] == 0,
            str(response.json()["total"]),
        )

        yesterday = (datetime.utcnow() - timedelta(days=1)).isoformat()
        response = await client.get(
            "/api/v1/core/admin/audit",
            headers=auth,
            params={"date_from": yesterday, "date_to": tomorrow},
        )
        check(
            "période englobante : tout est inclus",
            response.json()["total"] == page["total"],
            f"{response.json()['total']} vs {page['total']}",
        )

        # ------------------------------------------------------------ #
        print("\n[3] Journal : pagination")
        # Volume minimal garanti : sans plusieurs entrées, une page 2 vide ne
        # prouverait rien (on testerait le cas « tout tient sur une page »).
        for index in range(1, 5):
            await client.post(
                "/api/v1/core/agencies/",
                headers=auth,
                json={"name": f"Site pagination {index}", "short_code": f"P{index:02d}"},
            )

        response = await client.get(
            "/api/v1/core/admin/audit",
            headers=auth,
            params={"page": 1, "page_size": 2},
        )
        first = response.json()
        check("2 entrées par page", len(first["items"]) == 2, str(len(first["items"])))
        check(
            "nombre de pages calculé sur le total",
            first["pages"] == max(1, (first["total"] + 1) // 2),
            f"{first['pages']} pages pour {first['total']} entrées",
        )
        response = await client.get(
            "/api/v1/core/admin/audit",
            headers=auth,
            params={"page": 2, "page_size": 2},
        )
        second = response.json()
        check(
            "page 2 différente de la page 1",
            second["items"][0]["id"] != first["items"][0]["id"],
            "contenu identique",
        )

        # ------------------------------------------------------------ #
        print("\n[4] Actions proposées au filtre")
        response = await client.get("/api/v1/core/admin/audit/actions", headers=auth)
        check("actions 200", response.status_code == 200, response.text[:200])
        actions = {item["action"]: item["count"] for item in response.json()}
        check(
            "les écritures de disponibilité sont journalisées",
            actions.get("product_availability.update", 0) >= 1,
            str(sorted(actions)[:8]),
        )
        check(
            "les créations de compte aussi",
            actions.get("user.create", 0) >= 1,
            str(sorted(actions)[:8]),
        )

        response = await client.post(
            f"/api/v1/catalogue/agencies/{hq_id}/products/bulk",
            headers=auth,
            json={"product_ids": [product_id], "is_active": True},
        )
        check("action de masse exécutée", response.status_code == 200, response.text[:200])

        response = await client.get("/api/v1/core/admin/audit/actions", headers=auth)
        actions = {item["action"]: item["count"] for item in response.json()}
        check(
            "l'action de masse a sa propre trace",
            actions.get("product_availability.bulk", 0) >= 1,
            str(sorted(actions)[:10]),
        )

        # ------------------------------------------------------------ #
        print("\n[5] Accès refusé hors console")
        response = await client.post(
            "/api/v1/core/users/",
            headers=auth,
            json={
                "email": "vendeur@abc.com",
                "first_name": "Ven",
                "last_name": "Deur",
                "company_id": company_id,
                "password": "Vendeur@12345",
            },
        )
        seller_id = response.json()["id"]
        response = await client.get("/api/v1/core/roles/", headers=auth)
        payload = response.json()
        # La liste des rôles est un tableau (pas d'enveloppe paginée).
        role_items = payload["items"] if isinstance(payload, dict) else payload
        roles = {role["code"]: role["id"] for role in role_items}
        await client.put(
            f"/api/v1/core/users/{seller_id}/roles",
            headers=auth,
            json={"role_ids": [roles["sales"]]},
        )

        response = await login("vendeur@abc.com", "Vendeur@12345")
        seller_auth = {"Authorization": f"Bearer {response.json()['access_token']}"}

        for path in ("/api/v1/core/admin/audit", "/api/v1/core/admin/audit/actions"):
            response = await client.get(path, headers=seller_auth)
            check(
                f"accès refusé au compte non habilité ({path})",
                response.status_code == 403,
                str(response.status_code),
            )

    # -------------------------------------------------------------- #
    total = len(CHECKS)
    passed = sum(1 for _, ok in CHECKS if ok)
    print(f"\n{passed}/{total} vérifications passées")
    if passed != total:
        print("ÉCHEC — vérifications en échec :")
        for label, ok in CHECKS:
            if not ok:
                print(f"  - {label}")
        return 1
    print("TOUTES LES VÉRIFICATIONS SONT PASSÉES")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
