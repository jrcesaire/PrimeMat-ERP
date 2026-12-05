"""
Suite autonome — administration des rôles (phase 4).

Vérifie de bout en bout, sur une base SQLite temporaire et l'API réelle :

1. **C-1** — le catalogue `/roles/permissions` répond `200` (il répondait `422` :
   la route était capturée par `/{role_id}`) ;
2. la fiche d'un rôle expose ses **permissions réelles** (l'API renvoyait
   toujours une liste vide) et ses compteurs ;
3. un rôle **système** refuse la modification et la suppression (`400`) ;
4. la **duplication** d'un rôle système produit un rôle modifiable (Q-09) ;
5. **C-2** — `PUT /roles/{id}` enregistre réellement `permission_ids` ;
6. suppression refusée tant qu'un compte porte le rôle (`409 role_in_use`) ;
7. code de rôle unique par entreprise (`409 role_code_exists`) ;
8. permission inconnue refusée (`400`) ;
9. chaque écriture est journalisée (`role.create|update|duplicate|delete`).

Exécution :

    cd backend
    python test_admin_roles.py
"""
import asyncio
import os
import sys

DB_NAME = "test_admin_roles.db"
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
    from app.core.models.role import Role
    from app.core.services.seed_service import run_bootstrap_if_needed
    from app.core.tenant import reset_tenant_context
    from app.main import app as fastapi_app

    import app.core.models  # noqa: F401  (enregistre les tables du Core)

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

        reset_tenant_context()
        async with AsyncSessionLocal() as session:
            roles = {
                role.code: role.id
                for role in (await session.execute(select(Role))).scalars().all()
            }
        manager_id = roles.get("manager")
        check("rôle système manager présent", bool(manager_id))

        # ------------------------------------------------------------ #
        # 1. Catalogue des permissions (C-1)
        # ------------------------------------------------------------ #
        print("\n[1] Catalogue des permissions (correctif C-1)")
        r = await client.get("/api/v1/core/roles/permissions", headers=admin_auth)
        check(
            "catalogue 200 (et non 422)",
            r.status_code == 200,
            f"{r.status_code} {r.text[:200]}",
        )
        catalog = r.json()
        check("catalogue non vide", len(catalog) > 50, str(len(catalog)))
        codes = [f"{p['resource']}:{p['action']}" for p in catalog]
        check("aucun doublon de code", len(codes) == len(set(codes)), str(len(codes)))
        check(
            "permissions attendues présentes",
            {"product:view", "invoice:create", "admin:view"} <= set(codes),
            str(sorted(set(codes) - {"product:view", "invoice:create", "admin:view"})[:3]),
        )
        check(
            "identifiants utilisables pour composer un rôle",
            all(isinstance(p["id"], int) for p in catalog),
        )

        # ------------------------------------------------------------ #
        # 2. Liste et fiche d'un rôle
        # ------------------------------------------------------------ #
        print("\n[2] Liste et fiche")
        r = await client.get("/api/v1/core/roles/", headers=admin_auth)
        check("liste 200", r.status_code == 200, r.text[:200])
        listed = r.json()
        check("au moins 8 rôles système", len(listed) >= 8, str(len(listed)))
        manager_summary = next(
            (role for role in listed if role["code"] == "manager"), None
        )
        check("compteurs présents dans la liste", manager_summary is not None)
        check(
            "nombre de permissions du manager",
            (manager_summary or {}).get("permission_count", 0) > 20,
            str((manager_summary or {}).get("permission_count")),
        )
        check(
            "rôles système listés en premier",
            listed[0].get("is_system") is True,
            str(listed[0].get("code")),
        )

        r = await client.get(f"/api/v1/core/roles/{manager_id}", headers=admin_auth)
        check("fiche 200", r.status_code == 200, r.text[:200])
        manager = r.json()
        check(
            "la fiche expose les permissions réelles",
            len(manager.get("permissions", [])) > 20,
            str(len(manager.get("permissions", []))),
        )
        check(
            "permissions triées par ressource",
            [p["resource"] for p in manager["permissions"]]
            == sorted(p["resource"] for p in manager["permissions"]),
        )

        # ------------------------------------------------------------ #
        # 3. Rôle système verrouillé
        # ------------------------------------------------------------ #
        print("\n[3] Rôle système verrouillé (Q-09)")
        r = await client.put(
            f"/api/v1/core/roles/{manager_id}",
            headers=admin_auth,
            json={"name": "Manager modifié"},
        )
        check("modification refusée (400)", r.status_code == 400, r.text[:200])
        check(
            "code d'erreur du verrou",
            r.json().get("detail", {}).get("code") == "role_system_locked",
            str(r.json())[:200],
        )

        r = await client.delete(f"/api/v1/core/roles/{manager_id}", headers=admin_auth)
        check("suppression refusée (400)", r.status_code == 400, r.text[:200])

        # ------------------------------------------------------------ #
        # 4. Duplication
        # ------------------------------------------------------------ #
        print("\n[4] Duplication d'un rôle système")
        r = await client.post(
            f"/api/v1/core/roles/{manager_id}/duplicate",
            headers=admin_auth,
            json={"name": "Chef de dépôt", "code": "chef_depot"},
        )
        check("duplication 201", r.status_code == 201, r.text[:300])
        clone = r.json()
        clone_id = clone.get("id")
        check("le clone n'est pas un rôle système", clone.get("is_system") is False)
        check(
            "les permissions sont copiées",
            len(clone.get("permissions", [])) == len(manager.get("permissions", [])),
            f"{len(clone.get('permissions', []))} vs {len(manager.get('permissions', []))}",
        )
        check("compteur de comptes à zéro", clone.get("user_count") == 0)

        r = await client.post(
            f"/api/v1/core/roles/{manager_id}/duplicate",
            headers=admin_auth,
            json={"name": "Doublon", "code": "chef_depot"},
        )
        check("code déjà pris refusé (409)", r.status_code == 409, r.text[:200])
        check(
            "code d'erreur du doublon",
            r.json().get("detail", {}).get("code") == "role_code_exists",
            str(r.json())[:200],
        )

        # ------------------------------------------------------------ #
        # 5. Enregistrement des permissions (C-2)
        # ------------------------------------------------------------ #
        print("\n[5] PUT enregistre réellement les permissions (correctif C-2)")
        keep = {p["id"] for p in catalog if p["resource"] in {"product", "partner"}}
        check("sous-ensemble non trivial", len(keep) >= 4, str(len(keep)))

        r = await client.put(
            f"/api/v1/core/roles/{clone_id}",
            headers=admin_auth,
            json={"permission_ids": sorted(keep)},
        )
        check("mise à jour 200", r.status_code == 200, r.text[:300])
        check(
            "les permissions renvoyées sont celles enregistrées",
            {p["id"] for p in r.json().get("permissions", [])} == keep,
            str(len(r.json().get("permissions", []))),
        )

        r = await client.get(f"/api/v1/core/roles/{clone_id}", headers=admin_auth)
        check(
            "la relecture confirme (aucune permission fantôme)",
            {p["id"] for p in r.json().get("permissions", [])} == keep,
            str(len(r.json().get("permissions", []))),
        )

        r = await client.put(
            f"/api/v1/core/roles/{clone_id}",
            headers=admin_auth,
            json={"permission_ids": [999_999]},
        )
        check("permission inconnue refusée (400)", r.status_code == 400, r.text[:200])

        r = await client.put(
            f"/api/v1/core/roles/{clone_id}",
            headers=admin_auth,
            json={"name": "Chef de dépôt (magasin)"},
        )
        check(
            "renommage sans toucher aux permissions",
            r.status_code == 200
            and r.json().get("name") == "Chef de dépôt (magasin)"
            and {p["id"] for p in r.json().get("permissions", [])} == keep,
            r.text[:200],
        )

        # ------------------------------------------------------------ #
        # 6. Rôle porté : suppression refusée
        # ------------------------------------------------------------ #
        print("\n[6] Suppression conditionnée à l'usage")
        r = await client.post(
            "/api/v1/core/users/",
            headers=admin_auth,
            json={
                "email": "koffi@abc.com",
                "first_name": "Koffi",
                "last_name": "Nguessan",
                "company_id": company_id,
                "password": "Koffi@123456",
                "role_ids": [clone_id],
            },
        )
        check("compte créé avec le rôle dupliqué", r.status_code == 201, r.text[:200])
        user_id = r.json()["id"]

        r = await client.get(f"/api/v1/core/roles/{clone_id}", headers=admin_auth)
        check(
            "compteur d'usage à jour",
            r.json().get("user_count") == 1,
            str(r.json().get("user_count")),
        )

        r = await client.delete(f"/api/v1/core/roles/{clone_id}", headers=admin_auth)
        check("suppression refusée (409)", r.status_code == 409, r.text[:200])
        check(
            "code d'erreur de l'usage",
            r.json().get("detail", {}).get("code") == "role_in_use",
            str(r.json())[:200],
        )

        r = await client.put(
            f"/api/v1/core/users/{user_id}/roles", headers=admin_auth, json={"role_ids": []}
        )
        check("rôle retiré du compte", r.status_code == 200, r.text[:200])

        r = await client.delete(f"/api/v1/core/roles/{clone_id}", headers=admin_auth)
        check("suppression acceptée (204)", r.status_code == 204, r.text[:200])

        r = await client.get(f"/api/v1/core/roles/{clone_id}", headers=admin_auth)
        check("rôle supprimé (404)", r.status_code == 404, r.text[:200])

        # ------------------------------------------------------------ #
        # 7. Création d'un rôle personnalisé
        # ------------------------------------------------------------ #
        print("\n[7] Création")
        r = await client.post(
            "/api/v1/core/roles/",
            headers=admin_auth,
            json={
                "name": "Caissier",
                "code": "caissier",
                "description": "Encaissement comptoir uniquement",
                "permission_ids": sorted(keep),
                "is_system": True,
            },
        )
        check("création 201", r.status_code == 201, r.text[:300])
        created = r.json()
        check(
            "is_system forcé à False",
            created.get("is_system") is False,
            str(created.get("is_system")),
        )
        check(
            "permissions enregistrées à la création",
            {p["id"] for p in created.get("permissions", [])} == keep,
        )

        r = await client.post(
            "/api/v1/core/roles/",
            headers=admin_auth,
            json={"name": "Autre", "code": "caissier"},
        )
        check("code déjà pris refusé (409)", r.status_code == 409, r.text[:200])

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
        for expected in (
            "role.create",
            "role.update",
            "role.duplicate",
            "role.delete",
        ):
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


