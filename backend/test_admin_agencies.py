"""
Suite autonome — administration des établissements (phase 5).

Vérifie de bout en bout, sur une base SQLite temporaire et l'API réelle :

1. liste enrichie du **nombre de comptes** par établissement ;
2. archivage **logique** (jamais de suppression), avec les trois refus :
   siège, dernier site actif, pièces rattachées (`409 agency_has_documents`) ;
3. un site archivé **disparaît de la sélection** à la connexion (T-5.3) mais
   reste visible dans la console ;
4. restauration : le site réapparaît ;
5. code court obligatoire (3 caractères) et unique par entreprise ;
6. affectation d'un compte à un établissement, puis retrait, avec compteur ;
7. délégation « administrateur groupe » réservée au superutilisateur ;
8. archivage et restauration journalisés.

Exécution :

    cd backend
    python test_admin_agencies.py
"""
import asyncio
import os
import sys

DB_NAME = "test_admin_agencies.db"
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
TEST_DOMAIN = "@abc.com"


def check(label: str, condition: object, detail: str = "") -> None:
    ok = bool(condition)
    CHECKS.append((label, ok))
    suffix = "" if ok or not detail else f" — {detail}"
    print(("  OK  " if ok else "  KO  ") + label + suffix)


def reset_login_rate_limit() -> None:
    """Efface les compteurs anti-brute-force des comptes de la suite."""
    try:
        import redis

        from app.core.config import settings

        client = redis.Redis.from_url(
            settings.redis_url, socket_connect_timeout=1, socket_timeout=1
        )
        for key in client.scan_iter(f"rl:*{TEST_DOMAIN}"):
            client.delete(key)
    except Exception:  # noqa: BLE001 — repli mémoire : rien à nettoyer
        pass


async def main() -> int:  # noqa: PLR0915
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select

    from app.core.database import AsyncSessionLocal, Base, engine
    from app.core.models.audit_log import AuditLog
    from app.core.services.seed_service import run_bootstrap_if_needed
    from app.core.tenant import reset_tenant_context, set_current_agency, set_current_company
    from app.main import app as fastapi_app

    import app.core.models  # noqa: F401  (enregistre les tables du Core)
    import app.modules.finance.models  # noqa: F401  (table `expenses` : pièce réelle)

    from app.modules.finance.models.expense import Expense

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

        def auth(token: str) -> dict[str, str]:
            return {"Authorization": f"Bearer {token}"}

        # ------------------------------------------------------------ #
        # Mise en place
        # ------------------------------------------------------------ #
        print("\n[0] Mise en place")
        r = await login("admin@abc.com", "Admin@12345")
        check("login superadmin 200", r.status_code == 200, r.text[:200])
        admin_auth = auth(r.json()["access_token"])
        hq_id = r.json().get("agency_id")

        r = await client.get("/api/v1/core/users/", headers=admin_auth)
        company_id = r.json()["items"][0]["company_id"]

        r = await client.post(
            "/api/v1/core/agencies/",
            headers=admin_auth,
            json={"name": "Yopougon", "short_code": "YOP", "is_active": True},
        )
        check("création Yopougon 201", r.status_code == 201, r.text[:300])
        yop_id = r.json()["id"]
        check("compteur de comptes présent", r.json().get("user_count") == 0, str(r.json().get("user_count")))

        # ------------------------------------------------------------ #
        # 1. Liste enrichie
        # ------------------------------------------------------------ #
        print("\n[1] Liste et compteurs")
        r = await client.get("/api/v1/core/agencies/", headers=admin_auth)
        check("liste 200", r.status_code == 200, r.text[:200])
        agencies = r.json()
        check("deux établissements", len(agencies) == 2, str(len(agencies)))
        hq = next((agency for agency in agencies if agency["id"] == hq_id), None)
        yop = next((agency for agency in agencies if agency["id"] == yop_id), None)
        check(
            "compteur du siège (superadmin affecté)",
            (hq or {}).get("user_count", 0) >= 1,
            str((hq or {}).get("user_count")),
        )
        check("compteur du nouveau site", (yop or {}).get("user_count") == 0)
        check(
            "siège listé en premier",
            agencies[0].get("is_headquarters") is True,
            str(agencies[0].get("name")),
        )

        # ------------------------------------------------------------ #
        # 2. Code court : obligatoire et unique
        # ------------------------------------------------------------ #
        print("\n[2] Code court")
        r = await client.post(
            "/api/v1/core/agencies/",
            headers=admin_auth,
            json={"name": "Sans code", "is_active": True},
        )
        check("code court absent refusé (422)", r.status_code == 422, r.text[:200])

        r = await client.post(
            "/api/v1/core/agencies/",
            headers=admin_auth,
            json={"name": "Doublon", "short_code": "YOP"},
        )
        check("code court déjà pris (409)", r.status_code == 409, r.text[:200])
        check(
            "code d'erreur du doublon",
            r.json().get("detail", {}).get("code") == "agency_code_exists",
            str(r.json())[:200],
        )

        # ------------------------------------------------------------ #
        # 3. Archivage : les trois refus
        # ------------------------------------------------------------ #
        print("\n[3] Archivage")
        r = await client.delete(f"/api/v1/core/agencies/{hq_id}", headers=admin_auth)
        check("archivage du siège refusé (409)", r.status_code == 409, r.text[:200])
        check(
            "code d'erreur du siège",
            r.json().get("detail", {}).get("code") == "agency_archive_forbidden",
            str(r.json())[:200],
        )

        # Une pièce (dépense) sur Yopougon empêche son archivage.
        reset_tenant_context()
        async with AsyncSessionLocal() as session:
            session.add(
                Expense(
                    reference="DEP-TEST-001",
                    label="Achat de ciment",
                    amount=150000,
                    company_id=company_id,
                    agency_id=yop_id,
                )
            )
            await session.commit()

        r = await client.delete(f"/api/v1/core/agencies/{yop_id}", headers=admin_auth)
        check("archivage refusé si pièces (409)", r.status_code == 409, r.text[:200])
        detail = r.json().get("detail", {})
        check(
            "code d'erreur des pièces",
            detail.get("code") == "agency_has_documents",
            str(detail)[:200],
        )
        check(
            "table bloquante identifiée",
            detail.get("table") == "expenses",
            str(detail.get("table")),
        )

        reset_tenant_context()
        async with AsyncSessionLocal() as session:
            set_current_company(company_id)
            expense = (
                await session.execute(
                    select(Expense).where(Expense.reference == "DEP-TEST-001")
                )
            ).scalars().first()
            if expense is not None:
                await session.delete(expense)
            await session.commit()

        r = await client.delete(f"/api/v1/core/agencies/{yop_id}", headers=admin_auth)
        check("archivage accepté (200)", r.status_code == 200, r.text[:300])
        check("site marqué archivé", r.json().get("is_archived") is True)
        check("date d'archivage posée", r.json().get("archived_at") is not None)

        # ------------------------------------------------------------ #
        # 4. Sélection à la connexion (T-5.3)
        # ------------------------------------------------------------ #
        print("\n[4] Sélection à la connexion")
        r = await client.get("/api/v1/core/auth/agencies", headers=admin_auth)
        check("sélection 200", r.status_code == 200, r.text[:200])
        selectable = [agency["id"] for agency in r.json()]
        check(
            "site archivé exclu de la sélection",
            yop_id not in selectable,
            str(selectable),
        )
        check("siège toujours proposé", hq_id in selectable, str(selectable))

        r = await client.get("/api/v1/core/agencies/", headers=admin_auth)
        check(
            "site archivé toujours visible dans la console",
            any(agency["id"] == yop_id for agency in r.json()),
        )

        r = await client.post(
            "/api/v1/core/auth/select-agency",
            headers=admin_auth,
            json={"agency_id": yop_id},
        )
        check(
            "impossible d'entrer dans un site archivé (403)",
            r.status_code == 403,
            r.text[:200],
        )

        # ------------------------------------------------------------ #
        # 5. Restauration
        # ------------------------------------------------------------ #
        print("\n[5] Restauration")
        r = await client.post(
            f"/api/v1/core/agencies/{yop_id}/restore", headers=admin_auth
        )
        check("restauration 200", r.status_code == 200, r.text[:300])
        check("site de nouveau actif", r.json().get("is_archived") is False)
        check("date d'archivage effacée", r.json().get("archived_at") is None)

        r = await client.get("/api/v1/core/auth/agencies", headers=admin_auth)
        check(
            "site restauré de nouveau proposé",
            yop_id in [agency["id"] for agency in r.json()],
        )

        # ------------------------------------------------------------ #
        # 6. Affectation des membres
        # ------------------------------------------------------------ #
        print("\n[6] Membres de l'établissement")
        r = await client.post(
            "/api/v1/core/users/",
            headers=admin_auth,
            json={
                "email": "koffi@abc.com",
                "first_name": "Koffi",
                "last_name": "Nguessan",
                "company_id": company_id,
                "password": "Koffi@123456",
            },
        )
        check("compte créé", r.status_code == 201, r.text[:200])
        koffi_id = r.json()["id"]

        r = await client.post(
            f"/api/v1/core/agencies/{yop_id}/users",
            headers=admin_auth,
            json={"user_ids": [koffi_id]},
        )
        check("affectation 200", r.status_code == 200, r.text[:300])
        check(
            "compte présent dans les membres",
            any(member["id"] == koffi_id for member in r.json()),
            str(len(r.json())),
        )

        r = await client.get(f"/api/v1/core/agencies/{yop_id}", headers=admin_auth)
        check(
            "compteur d'usage à jour",
            r.json().get("user_count") == 1,
            str(r.json().get("user_count")),
        )

        r = await client.delete(
            f"/api/v1/core/agencies/{yop_id}/users/{koffi_id}", headers=admin_auth
        )
        check("retrait 204", r.status_code == 204, r.text[:200])

        r = await client.get(f"/api/v1/core/agencies/{yop_id}", headers=admin_auth)
        check(
            "compteur revenu à zéro",
            r.json().get("user_count") == 0,
            str(r.json().get("user_count")),
        )

        # ------------------------------------------------------------ #
        # 7. Délégation « administrateur groupe »
        # ------------------------------------------------------------ #
        print("\n[7] Délégation groupe")
        r = await client.put(
            f"/api/v1/core/agencies/{yop_id}/roles",
            headers=admin_auth,
            json={"user_id": koffi_id, "group_admin": True},
        )
        check("délégation par le superadmin 200", r.status_code == 200, r.text[:200])

        r = await login("koffi@abc.com", "Koffi@123456")
        check("connexion du délégué", r.status_code == 200, r.text[:200])
        koffi_auth = auth(r.json()["access_token"])

        r = await client.put(
            f"/api/v1/core/agencies/{yop_id}/roles",
            headers=koffi_auth,
            json={"user_id": koffi_id, "group_auditor": True},
        )
        check(
            "délégation refusée au non-superadmin (403)",
            r.status_code == 403,
            r.text[:200],
        )

        # ------------------------------------------------------------ #
        # 8. Journalisation
        # ------------------------------------------------------------ #
        print("\n[8] Journalisation")
        reset_tenant_context()
        async with AsyncSessionLocal() as session:
            actions = [
                row[0]
                for row in (await session.execute(select(AuditLog.action))).all()
            ]
        for expected in ("agency.archive", "agency.restore"):
            check(f"action « {expected} » journalisée", expected in actions)

    # -------------------------------------------------------------- #
    # Bilan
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



