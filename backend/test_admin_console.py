"""
Suite autonome — console d'administration (phase 1).

Vérifie de bout en bout, sur une base SQLite temporaire et l'API réelle :

1. connexion d'un superutilisateur et horodatage de la dernière connexion ;
2. accès à ``/core/admin/overview`` et cohérence des indicateurs ;
3. présence du référentiel : permission ``admin:view`` + rôle ``platform_admin`` ;
4. **refus 403** pour un compte sans ``admin:view`` (garde serveur, pas visuelle) ;
5. accès accordé après attribution du rôle ``platform_admin`` ;
6. journal d'administration ``/core/admin/activity`` ;
7. archivage d'un établissement : sorti des « actifs », compté dans « archivés ».

Exécution :

    cd backend
    python test_admin_console.py
"""
import asyncio
import os
import sys

DB_NAME = "test_admin_console.db"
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
    """Enregistre et affiche le résultat d'une vérification."""
    ok = bool(condition)
    CHECKS.append((label, ok))
    suffix = "" if ok or not detail else f" — {detail}"
    print(("  OK  " if ok else "  KO  ") + label + suffix)


TEST_EMAILS_DOMAIN = "@abc.com"


def reset_login_rate_limit() -> None:
    """Libère le compteur anti-brute-force des comptes de la suite.

    Le limiteur de connexion (``app/core/api/auth.py``) compte les tentatives
    par (IP, e-mail) sur 5 minutes. Relancer la suite plusieurs fois de suite
    atteindrait la limite et ferait échouer la vérification « login 200 » pour
    une raison sans rapport avec le code testé. On efface **uniquement** les
    compteurs des comptes de test : aucun réglage de sécurité n'est modifié.

    Sans Redis (repli en mémoire du limiteur), il n'y a rien à nettoyer : le
    compteur disparaît avec le processus.
    """
    try:
        import redis

        from app.core.config import settings

        client = redis.Redis.from_url(
            settings.redis_url, socket_connect_timeout=1, socket_timeout=1
        )
        for key in client.scan_iter(f"rl:*{TEST_EMAILS_DOMAIN}"):
            client.delete(key)
    except Exception:  # noqa: BLE001 — repli mémoire : rien à nettoyer
        pass


async def main() -> int:  # noqa: PLR0915
    from datetime import datetime, timedelta

    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select

    from app.core.database import AsyncSessionLocal, Base, engine
    from app.core.models.company import Agency
    from app.core.models.role import Permission, Role, RolePermission
    from app.core.models.user import User, UserRole
    from app.core.services.seed_service import run_bootstrap_if_needed
    from app.core.tenant import reset_tenant_context
    from app.main import app as fastapi_app

    import app.core.models  # noqa: F401  (enregistre les tables du Core)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await run_bootstrap_if_needed()

    # Compteurs de connexion remis à zéro : une exécution répétée ne doit pas
    # échouer sur l'anti-brute-force (cf. ``reset_login_rate_limit``).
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
        # 1. Connexion superutilisateur + horodatage
        # ------------------------------------------------------------ #
        print("\n[1] Connexion superutilisateur")
        r = await login("admin@abc.com", "Admin@12345")
        check("login 200", r.status_code == 200, r.text[:200])
        body = r.json()
        admin_auth = auth(body["access_token"])
        check(
            "choix d'établissement non requis (mono-site)",
            body.get("requires_agency_selection") is False,
        )

        reset_tenant_context()
        async with AsyncSessionLocal() as session:
            admin = (
                await session.execute(
                    select(User).where(User.email == "admin@abc.com")
                )
            ).scalar_one()
            admin_id = admin.id
            company_id = admin.company_id
            check(
                "last_login_at renseigné",
                admin.last_login_at is not None,
                str(admin.last_login_at),
            )
            check(
                "must_change_password désactivé par défaut",
                admin.must_change_password is False,
            )

        # ------------------------------------------------------------ #
        # 2. Indicateurs — superutilisateur
        # ------------------------------------------------------------ #
        print("\n[2] GET /core/admin/overview (superutilisateur)")
        r = await client.get("/api/v1/core/admin/overview", headers=admin_auth)
        check("overview 200", r.status_code == 200, r.text[:300])
        overview = r.json()
        accounts = overview.get("accounts", {})
        establishments = overview.get("establishments", {})
        roles_block = overview.get("roles", {})

        check("comptes total >= 1", accounts.get("total", 0) >= 1, str(accounts))
        check("comptes actifs >= 1", accounts.get("active", 0) >= 1, str(accounts))
        check(
            "suspendus = total - actifs",
            accounts.get("suspended")
            == accounts.get("total", 0) - accounts.get("active", 0),
            str(accounts),
        )
        check(
            "un établissement actif (siège)",
            establishments.get("active") == 1,
            str(establishments),
        )
        check(
            "aucun établissement archivé au départ",
            establishments.get("archived") == 0,
            str(establishments),
        )
        check("rôles présents", roles_block.get("total", 0) >= 7, str(roles_block))
        check(
            "aucun rôle personnalisé au départ",
            roles_block.get("custom", 0) == 0,
            str(roles_block),
        )
        check(
            "périmètre exposé (toutes entreprises)",
            overview.get("scope_company_id") is None,
            str(overview.get("scope_company_id")),
        )
        check("anomalies calculées", isinstance(overview.get("attention"), list))

        # ------------------------------------------------------------ #
        # 3. Référentiel : permission et rôle système
        # ------------------------------------------------------------ #
        print("\n[3] Référentiel admin:view / platform_admin")
        reset_tenant_context()
        async with AsyncSessionLocal() as session:
            admin_perm = (
                (
                    await session.execute(
                        select(Permission).where(
                            Permission.resource == "admin",
                            Permission.action == "view",
                        )
                    )
                )
                .scalars()
                .first()
            )
            check("permission admin:view créée", admin_perm is not None)

            platform_role = (
                (await session.execute(select(Role).where(Role.code == "platform_admin")))
                .scalars()
                .first()
            )
            check("rôle platform_admin créé", platform_role is not None)
            check(
                "rôle platform_admin marqué système",
                platform_role is not None and platform_role.is_system is True,
            )

            granted: set[str] = set()
            if platform_role is not None:
                rows = (
                    await session.execute(
                        select(Permission.resource, Permission.action)
                        .join(
                            RolePermission,
                            Permission.id == RolePermission.permission_id,
                        )
                        .where(RolePermission.role_id == platform_role.id)
                    )
                ).all()
                granted = {f"{res}:{act}" for res, act in rows}
            check("platform_admin porte admin:view", "admin:view" in granted)
            check("platform_admin porte user:create", "user:create" in granted)
            check(
                "platform_admin sans droit d'exploitation (pas de invoice:create)",
                "invoice:create" not in granted,
            )

            sales_role = (
                (await session.execute(select(Role).where(Role.code == "sales")))
                .scalars()
                .first()
            )
            check("rôle système sales présent", sales_role is not None)
            sales_role_id = sales_role.id if sales_role else None

        # ------------------------------------------------------------ #
        # 4. Compte métier sans admin:view → 403
        # ------------------------------------------------------------ #
        print("\n[4] Compte sans admin:view : refus serveur")
        r = await client.post(
            "/api/v1/core/users/",
            headers=admin_auth,
            json={
                "email": "vendeur@abc.com",
                "password": "Vendeur@12345",
                "first_name": "Awa",
                "last_name": "Koné",
                "company_id": company_id,
                "role_ids": [sales_role_id] if sales_role_id else [],
            },
        )
        check("création du compte vendeur 201", r.status_code == 201, r.text[:300])
        seller_id = r.json().get("id")

        r = await login("vendeur@abc.com", "Vendeur@12345")
        check("login vendeur 200", r.status_code == 200, r.text[:200])
        seller_token = r.json()["access_token"]

        r = await client.get("/api/v1/core/admin/overview", headers=auth(seller_token))
        check("overview refusé (403)", r.status_code == 403, r.text[:300])
        detail = r.json().get("detail", {})
        check(
            "code d'erreur explicite",
            isinstance(detail, dict)
            and detail.get("code") == "admin_console_forbidden",
            str(detail)[:200],
        )

        # ------------------------------------------------------------ #
        # 5. Attribution de platform_admin → accès accordé
        # ------------------------------------------------------------ #
        print("\n[5] Attribution du rôle platform_admin")
        reset_tenant_context()
        async with AsyncSessionLocal() as session:
            platform = (
                (await session.execute(select(Role).where(Role.code == "platform_admin")))
                .scalars()
                .first()
            )
            await session.execute(
                UserRole.__table__.delete().where(UserRole.user_id == seller_id)
            )
            session.add(UserRole(user_id=seller_id, role_id=platform.id))
            await session.commit()

        r = await login("vendeur@abc.com", "Vendeur@12345")
        check("nouveau login 200", r.status_code == 200, r.text[:200])
        promoted_token = r.json()["access_token"]

        r = await client.get(
            "/api/v1/core/admin/overview", headers=auth(promoted_token)
        )
        check("overview autorisé (200)", r.status_code == 200, r.text[:300])
        scoped = r.json()
        check(
            "périmètre borné à l'entreprise du compte",
            scoped.get("scope_company_id") == company_id,
            str(scoped.get("scope_company_id")),
        )

        # ------------------------------------------------------------ #
        # 6. Journal d'administration
        # ------------------------------------------------------------ #
        print("\n[6] GET /core/admin/activity")
        r = await client.get("/api/v1/core/admin/activity", headers=admin_auth)
        check("activity 200", r.status_code == 200, r.text[:300])
        check("activity renvoie une liste", isinstance(r.json(), list))

        r = await client.get(
            "/api/v1/core/admin/activity?limit=500", headers=admin_auth
        )
        check("limite hors bornes refusée (422)", r.status_code == 422, r.text[:200])

        # ------------------------------------------------------------ #
        # 7. Archivage d'un établissement
        # ------------------------------------------------------------ #
        print("\n[7] Archivage : sorti des actifs, compté dans les archivés")
        r = await client.post(
            "/api/v1/core/agencies/",
            headers=admin_auth,
            json={"name": "Yopougon", "short_code": "YOP", "is_active": True},
        )
        check("création établissement 201", r.status_code == 201, r.text[:300])
        agency_id = r.json().get("id")

        r = await client.get("/api/v1/core/admin/overview", headers=admin_auth)
        before = r.json()["establishments"]
        check("2 établissements actifs", before["active"] == 2, str(before))

        reset_tenant_context()
        async with AsyncSessionLocal() as session:
            agency = await session.get(Agency, agency_id)
            agency.is_archived = True
            agency.archived_at = datetime.utcnow() - timedelta(days=1)
            await session.commit()

        r = await client.get("/api/v1/core/admin/overview", headers=admin_auth)
        after = r.json()["establishments"]
        check("actifs = 1 après archivage", after["active"] == 1, str(after))
        check("archivés = 1", after["archived"] == 1, str(after))
        check("total inchangé", after["total"] == before["total"], str(after))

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


