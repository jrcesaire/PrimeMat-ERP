"""
Suite autonome — disponibilité produit × établissement (phase 6).

Vérifie de bout en bout, sur une base SQLite temporaire et l'API réelle :

1. le **défaut est l'activation** : aucun produit n'est restreint avant action ;
2. désactiver 3 produits pour un site crée **exactement 3 lignes** (registre
   d'exceptions, pas de copie du catalogue) ;
3. ces produits **disparaissent** des listes vendables du site (catalogue, qui
   alimente aussi la grille du PoS et les sélecteurs) et **restent** visibles
   pour l'autre site (R-42) ;
4. le scan (`/catalogue/products/lookup`) les déclare introuvables **et**
   désactivés, pour que le vendeur comprenne ;
5. la garde de vente refuse une ligne de devis forgée (T-6.5) ;
6. réactiver **supprime** la ligne (idempotence, R-40) ;
7. l'application en masse par catégorie couvre la descendance ;
8. les compteurs (par site et consolidés) sont justes.

Exécution :

    cd backend
    python test_product_agency.py
"""
import asyncio
import os
import sys

DB_NAME = "test_product_agency.db"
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
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import func, select

    from app.core.database import AsyncSessionLocal, Base, engine
    from app.core.services.seed_service import run_bootstrap_if_needed
    from app.main import app as fastapi_app
    from app.modules.catalogue.models.product_agency import ProductAgency
    from app.modules.catalogue.services.product_agency_service import (
        ProductAvailabilityService,
        assert_available,
    )

    import app.core.models  # noqa: F401  (tables du Core)
    import app.modules.catalogue.models  # noqa: F401  (tables du catalogue)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await run_bootstrap_if_needed()
    reset_login_rate_limit()

    transport = ASGITransport(app=fastapi_app)
    async with AsyncClient(
        transport=transport, base_url="http://test", follow_redirects=True
    ) as client:

        async def login() -> str:
            response = await client.post(
                "/api/v1/core/auth/login",
                json={"email": "admin@abc.com", "password": "Admin@12345"},
            )
            return response.json()["access_token"]

        async def token_for_agency(agency_id: int) -> str:
            """Jeton portant l'établissement demandé (contexte des listes)."""
            token = await login()
            response = await client.post(
                "/api/v1/core/auth/select-agency",
                headers={"Authorization": f"Bearer {token}"},
                json={"agency_id": agency_id},
            )
            payload = response.json()
            return payload.get("access_token") or token

        # ------------------------------------------------------------ #
        print("\n[0] Mise en place")
        root = await login()
        auth = {"Authorization": f"Bearer {root}"}

        response = await client.get("/api/v1/core/auth/me", headers=auth)
        company_id = response.json()["company_id"]
        hq_id = response.json().get("agency_id")

        response = await client.post(
            "/api/v1/core/agencies/",
            headers=auth,
            json={"name": "Yopougon", "short_code": "YOP", "is_active": True},
        )
        check("établissement secondaire créé", response.status_code == 201, response.text[:200])
        yop_id = response.json()["id"]

        products: list[dict] = []
        for index in range(4):
            response = await client.post(
                "/api/v1/catalogue/products",
                headers=auth,
                json={
                    "name": f"Produit test {index + 1}",
                    "reference": f"TST-{index + 1:03d}",
                    "selling_price": 1000 + index,
                },
            )
            check(f"produit {index + 1} créé", response.status_code == 201, response.text[:200])
            products.append(response.json())
        product_ids = [product["id"] for product in products]

        # ------------------------------------------------------------ #
        print("\n[1] Défaut : tout est actif, aucune ligne")
        response = await client.get(
            f"/api/v1/catalogue/agencies/{yop_id}/products", headers=auth
        )
        check("liste de disponibilité 200", response.status_code == 200, response.text[:200])
        page = response.json()
        check("4 produits listés", page["total"] == 4, str(page["total"]))
        check("aucun produit désactivé", page["disabled_total"] == 0, str(page["disabled_total"]))
        check(
            "tous actifs par défaut",
            all(item["is_active_for_agency"] for item in page["items"]),
        )

        # ------------------------------------------------------------ #
        print("\n[2] Désactivation de 3 produits")
        response = await client.put(
            f"/api/v1/catalogue/agencies/{yop_id}/products",
            headers=auth,
            json={
                "items": [
                    {"product_id": product_ids[0], "is_active": False},
                    {"product_id": product_ids[1], "is_active": False},
                    {"product_id": product_ids[2], "is_active": False},
                ]
            },
        )
        check("mise à jour 200", response.status_code == 200, response.text[:300])
        check("3 désactivations", response.json()["disabled"] == 3, str(response.json()))

        async with AsyncSessionLocal() as session:
            rows = await session.scalar(
                select(func.count()).select_from(ProductAgency)
            )
        check(
            "exactement 3 lignes créées (registre d'exceptions)",
            rows == 3,
            str(rows),
        )

        response = await client.get(
            f"/api/v1/catalogue/agencies/{yop_id}/products?status=disabled",
            headers=auth,
        )
        check(
            "filtre « désactivés » renvoie 3 produits",
            response.json()["total"] == 3,
            str(response.json()["total"]),
        )
        check("compteur global à 3", response.json()["disabled_total"] == 3)

        response = await client.get(
            f"/api/v1/catalogue/agencies/{hq_id}/products?status=disabled",
            headers=auth,
        )
        check(
            "l'autre établissement n'est pas touché (R-42)",
            response.json()["total"] == 0,
            str(response.json()["total"]),
        )

        # ------------------------------------------------------------ #
        print("\n[3] Visibilité dans les listes vendables (T-6.5)")
        yop_auth = {"Authorization": f"Bearer {await token_for_agency(yop_id)}"}
        hq_auth = {"Authorization": f"Bearer {await token_for_agency(hq_id)}"}

        response = await client.get("/api/v1/catalogue/products", headers=yop_auth)
        check(
            "catalogue du site : 1 produit vendable",
            len(response.json()) == 1,
            str(len(response.json())),
        )
        check(
            "les produits retirés ne sont pas dans la liste",
            all(item["id"] not in product_ids[:3] for item in response.json()),
        )

        response = await client.get("/api/v1/catalogue/products", headers=hq_auth)
        check(
            "catalogue de l'autre site : 4 produits",
            len(response.json()) == 4,
            str(len(response.json())),
        )

        response = await client.get(
            "/api/v1/catalogue/products", headers=yop_auth, params={"search": "TST-001"}
        )
        check(
            "recherche d'un produit retiré : aucun résultat",
            len(response.json()) == 0,
            str(response.json())[:200],
        )

        response = await client.get(
            "/api/v1/catalogue/products/lookup",
            headers=yop_auth,
            params={"code": "TST-001"},
        )
        payload = response.json()
        check("scan d'un produit retiré : introuvable", payload.get("found") is False, str(payload)[:200])
        check("le scan explique pourquoi", payload.get("disabled") is True, str(payload)[:200])

        response = await client.get(
            "/api/v1/catalogue/products/lookup",
            headers=hq_auth,
            params={"code": "TST-001"},
        )
        check(
            "scan accepté pour l'autre site",
            response.json().get("found") is True,
            str(response.json())[:200],
        )

        # Garde de vente : même avec l'identifiant, la ligne est refusée.
        async with AsyncSessionLocal() as session:
            from app.modules.catalogue.models.product import Product

            product = await session.get(Product, product_ids[0])
            try:
                await assert_available(session, product, yop_id)
                blocked = False
            except ValueError:
                blocked = True
            check("garde de vente : ligne refusée pour le site", blocked)

            service = ProductAvailabilityService(session)
            check(
                "garde de vente : autorisée pour l'autre site",
                await service.is_available(product_ids[0], hq_id),
            )

        # ------------------------------------------------------------ #
        print("\n[4] Réactivation = suppression de la ligne")
        response = await client.put(
            f"/api/v1/catalogue/agencies/{yop_id}/products",
            headers=auth,
            json={"items": [{"product_id": product_ids[0], "is_active": True}]},
        )
        check("réactivation 200", response.status_code == 200, response.text[:200])
        check("1 réactivation", response.json()["enabled"] == 1, str(response.json()))

        async with AsyncSessionLocal() as session:
            rows = await session.scalar(select(func.count()).select_from(ProductAgency))
        check("le registre revient à 2 lignes", rows == 2, str(rows))

        response = await client.put(
            f"/api/v1/catalogue/agencies/{yop_id}/products",
            headers=auth,
            json={"items": [{"product_id": product_ids[0], "is_active": True}]},
        )
        check("rejouable sans effet (idempotence)", response.status_code == 200)

        response = await client.get("/api/v1/catalogue/products", headers=yop_auth)
        check(
            "le produit réactivé réapparaît",
            any(item["id"] == product_ids[0] for item in response.json()),
        )

        # ------------------------------------------------------------ #
        print("\n[5] Application en masse par catégorie")
        response = await client.post(
            "/api/v1/catalogue/categories",
            headers=auth,
            json={"name": "Ciment", "code": "CIM"},
        )
        check("catégorie créée", response.status_code in (200, 201), response.text[:200])
        category_id = response.json()["id"]

        response = await client.put(
            f"/api/v1/catalogue/products/{product_ids[0]}",
            headers=auth,
            json={"category_id": category_id},
        )
        check("produit classé dans la catégorie", response.status_code == 200, response.text[:200])

        response = await client.post(
            f"/api/v1/catalogue/agencies/{yop_id}/products/bulk",
            headers=auth,
            json={"category_id": category_id, "is_active": False},
        )
        check("lot par catégorie 200", response.status_code == 200, response.text[:300])
        check("1 produit traité", response.json()["products"] == 1, str(response.json()))

        response = await client.get(
            f"/api/v1/catalogue/agencies/{yop_id}/products?status=disabled",
            headers=auth,
        )
        check(
            "3 produits retirés au total",
            response.json()["disabled_total"] == 3,
            str(response.json()["disabled_total"]),
        )

        response = await client.post(
            f"/api/v1/catalogue/agencies/{yop_id}/products/bulk",
            headers=auth,
            json={"is_active": False},
        )
        check("lot sans cible refusé (422)", response.status_code == 422, response.text[:200])

        # ------------------------------------------------------------ #
        print("\n[6] Compteurs")
        response = await client.get("/api/v1/catalogue/agencies/availability", headers=auth)
        check("résumé 200", response.status_code == 200, response.text[:300])
        summary = response.json()
        check("3 produits désactivés au total", summary["total_disabled"] == 3, str(summary))
        check("1 établissement concerné", summary["agencies_affected"] == 1, str(summary))
        check(
            "compteur du site correct",
            any(
                item["agency_id"] == yop_id and item["disabled_products"] == 3
                for item in summary["items"]
            ),
            str(summary["items"]),
        )

        # ------------------------------------------------------------ #
        print("\n[7] Erreurs et périmètre")
        response = await client.put(
            "/api/v1/catalogue/agencies/99999/products",
            headers=auth,
            json={"items": [{"product_id": product_ids[0], "is_active": False}]},
        )
        check("établissement inconnu (404)", response.status_code == 404, response.text[:200])

        response = await client.put(
            f"/api/v1/catalogue/agencies/{yop_id}/products",
            headers=auth,
            json={"items": [{"product_id": 999999, "is_active": False}]},
        )
        check("produit inconnu (404)", response.status_code == 404, response.text[:200])

        response = await client.get(
            f"/api/v1/catalogue/agencies/{yop_id}/products?status=invalide",
            headers=auth,
        )
        check("statut inconnu refusé (422)", response.status_code == 422, response.text[:200])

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
