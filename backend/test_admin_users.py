"""
Suite autonome — administration des comptes (phase 3).

Vérifie de bout en bout, sur une base SQLite temporaire et l'API réelle :

1. création **sans mot de passe** : mot de passe généré, montré une seule fois,
   changement imposé à la première connexion ;
2. liste filtrée côté serveur (recherche, statut, comptes sans rôle) ;
3. affectation atomique des rôles, avec refus d'élévation de privilège ;
4. affectation des établissements et établissement par défaut ;
5. **révocation** : suspension + invalidation immédiate du jeton en cours ;
6. réactivation, puis réinitialisation du mot de passe (jeton coupé, changement imposé) ;
7. suppression refusée dès qu'une trace existe, refus de se supprimer soi-même ;
8. journalisation de chaque écriture dans `audit_log` ;
9. unicité de l'adresse e-mail.

Exécution :

    cd backend
    python test_admin_users.py
"""
import asyncio
import os
import sys

DB_NAME = "test_admin_users.db"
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
    from app.core.models.user import User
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
        check("liste initiale 200", r.status_code == 200, r.text[:200])
        company_id = r.json()["items"][0]["company_id"]

        reset_tenant_context()
        async with AsyncSessionLocal() as session:
            roles = {
                role.code: role.id
                for role in (await session.execute(select(Role))).scalars().all()
            }
        sales_role = roles.get("sales")
        platform_role = roles.get("platform_admin")
        check("rôles système disponibles", bool(sales_role) and bool(platform_role))

        r = await client.post(
            "/api/v1/core/agencies/",
            headers=admin_auth,
            json={"name": "Yopougon", "short_code": "YOP"},
        )
        check("second établissement créé", r.status_code == 201, r.text[:200])
        yop_id = r.json()["id"]

        # Référentiels utilisés par les sélecteurs de la console.
        r = await client.get("/api/v1/core/roles/", headers=admin_auth)
        check(
            "référentiel des rôles lisible",
            r.status_code == 200 and len(r.json()) >= 7,
            r.text[:200],
        )

        r = await client.get("/api/v1/core/agencies/", headers=admin_auth)
        check(
            "référentiel des établissements lisible",
            r.status_code == 200
            and any(agency.get("short_code") for agency in r.json()),
            r.text[:200],
        )

        # ------------------------------------------------------------ #
        # 1. Création sans mot de passe
        # ------------------------------------------------------------ #
        print("\n[1] Création : mot de passe généré, changement imposé")
        r = await client.post(
            "/api/v1/core/users/",
            headers=admin_auth,
            json={
                "email": "awa@abc.com",
                "first_name": "Awa",
                "last_name": "Koné",
                "company_id": company_id,
                "role_ids": [sales_role],
                "agency_ids": [hq_id],
            },
        )
        check("création 201", r.status_code == 201, r.text[:300])
        created = r.json()
        user_id = created["id"]
        generated = created.get("generated_password")
        check(
            "mot de passe généré renvoyé",
            isinstance(generated, str) and len(generated) >= 12,
            str(generated),
        )
        check(
            "changement imposé",
            created.get("must_change_password") is True,
            str(created.get("must_change_password")),
        )

        # Mot de passe courant d'Awa. Un compte créé — ou réinitialisé — par un
        # administrateur n'accède à **rien** tant qu'il n'a pas choisi son mot de
        # passe (403 password_change_required). Chaque connexion de la suite
        # passe donc par ``lift_provisional``, qui lève la contrainte.
        awa_password: str = generated or ""

        async def lift_provisional(
            headers: dict[str, str], used: str
        ) -> dict[str, str]:
            """Lève le changement de mot de passe imposé, s'il est encore posé.

            Renvoie les en-têtes utilisables — le changement invalide le jeton
            courant (``token_version``), le serveur en réémet donc un autre.
            """
            nonlocal awa_password
            me = await client.get("/api/v1/core/auth/me", headers=headers)
            if me.status_code != 200 or not me.json().get("must_change_password"):
                awa_password = used
                return headers

            chosen = "AwaChoisi123!"
            changed = await client.post(
                "/api/v1/core/auth/change-password",
                headers=headers,
                json={"current_password": used, "new_password": chosen},
            )
            check(
                "changement de mot de passe imposé accepté",
                changed.status_code == 200,
                changed.text[:200],
            )
            awa_password = chosen
            return auth(changed.json()["access_token"])
        check(
            "rôle attribué",
            [role["code"] for role in created.get("roles", [])] == ["sales"],
            str(created.get("roles")),
        )
        check(
            "établissement affecté",
            created.get("agency_ids") == [hq_id],
            str(created.get("agency_ids")),
        )
        check(
            "nom d'établissement résolu",
            created.get("agency_name") is not None,
            str(created.get("agency_name")),
        )

        r = await client.post(
            "/api/v1/core/users/",
            headers=admin_auth,
            json={
                "email": "awa@abc.com",
                "first_name": "Doublon",
                "last_name": "Test",
                "company_id": company_id,
            },
        )
        check("doublon d'e-mail refusé (409)", r.status_code == 409, r.text[:200])
        check(
            "code d'erreur du doublon",
            r.json().get("detail", {}).get("code") == "user_email_exists",
            str(r.json())[:200],
        )

        r = await login("awa@abc.com", generated or "")
        check(
            "connexion avec le mot de passe généré",
            r.status_code == 200,
            r.text[:200],
        )
        awa_auth = await lift_provisional(
            auth(r.json()["access_token"]), awa_password
        )

        # ------------------------------------------------------------ #
        # 2. Liste et filtres serveur
        # ------------------------------------------------------------ #
        print("\n[2] Liste et filtres (côté serveur)")
        r = await client.get("/api/v1/core/users/?q=awa", headers=admin_auth)
        check(
            "recherche par nom",
            r.status_code == 200 and r.json()["total"] == 1,
            r.text[:200],
        )

        r = await client.get("/api/v1/core/users/?q=zzz-introuvable", headers=admin_auth)
        check("recherche sans résultat", r.json()["total"] == 0, r.text[:200])

        r = await client.get("/api/v1/core/users/?is_active=true", headers=admin_auth)
        check(
            "filtre « actifs »",
            all(item["is_active"] for item in r.json()["items"]),
            r.text[:200],
        )

        r = await client.get(
            f"/api/v1/core/users/?role_id={sales_role}", headers=admin_auth
        )
        check(
            "filtre par rôle",
            [item["id"] for item in r.json()["items"]] == [user_id],
            r.text[:200],
        )

        r = await client.get("/api/v1/core/users/?without_role=true", headers=admin_auth)
        check(
            "filtre « sans rôle » exclut Awa",
            user_id not in [item["id"] for item in r.json()["items"]],
            r.text[:200],
        )

        r = await client.get("/api/v1/core/users/?limit=1", headers=admin_auth)
        page = r.json()
        check(
            "pagination cohérente",
            len(page["items"]) == 1 and page["has_more"] is (page["total"] > 1),
            str({key: page[key] for key in ("total", "limit", "has_more")}),
        )

        r = await client.get("/api/v1/core/users/?limit=500", headers=admin_auth)
        check("limite hors bornes refusée (422)", r.status_code == 422, r.text[:200])

        # ------------------------------------------------------------ #
        # 3. Rôles et élévation de privilège
        # ------------------------------------------------------------ #
        print("\n[3] Rôles et élévation de privilège")
        r = await client.put(
            f"/api/v1/core/users/{user_id}/roles",
            headers=admin_auth,
            json={"role_ids": [sales_role, platform_role]},
        )
        check(
            "attribution de deux rôles",
            r.status_code == 200 and len(r.json()["roles"]) == 2,
            r.text[:300],
        )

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
        check("second compte créé", r.status_code == 201, r.text[:200])
        koffi_id = r.json()["id"]
        check(
            "mot de passe fourni : aucune génération",
            r.json().get("generated_password") is None,
            str(r.json().get("generated_password")),
        )

        r = await client.put(
            f"/api/v1/core/users/{koffi_id}/identity",
            headers=admin_auth,
            json={
                "first_name": "Koffi",
                "last_name": "N'Guessan",
                "phone": "+225 07 00 00 00 00",
            },
        )
        check(
            "identité modifiée",
            r.status_code == 200 and r.json().get("last_name") == "N'Guessan",
            r.text[:200],
        )
        check(
            "téléphone enregistré",
            r.json().get("phone") == "+225 07 00 00 00 00",
            str(r.json().get("phone")),
        )

        r = await client.put(
            f"/api/v1/core/users/{koffi_id}/identity",
            headers=admin_auth,
            json={"email": "awa@abc.com"},
        )
        check(
            "e-mail déjà attribué refusé (409)",
            r.status_code == 409,
            r.text[:200],
        )

        r = await login("awa@abc.com", awa_password)
        awa_auth = await lift_provisional(auth(r.json()["access_token"]), awa_password)

        r = await client.put(
            f"/api/v1/core/users/{koffi_id}/roles",
            headers=awa_auth,
            json={"role_ids": [platform_role]},
        )
        check(
            "élévation de privilège refusée (403)",
            r.status_code == 403,
            r.text[:200],
        )

        r = await client.put(
            f"/api/v1/core/users/{koffi_id}/roles",
            headers=awa_auth,
            json={"role_ids": [sales_role]},
        )
        check("rôle sans accès console autorisé", r.status_code == 200, r.text[:200])

        # ------------------------------------------------------------ #
        # 4. Établissements
        # ------------------------------------------------------------ #
        print("\n[4] Affectations aux établissements")
        r = await client.put(
            f"/api/v1/core/users/{user_id}/agencies",
            headers=admin_auth,
            json={"agency_ids": [hq_id, yop_id], "default_agency_id": yop_id},
        )
        body = r.json()
        check(
            "deux établissements affectés",
            body.get("agency_ids") == sorted([hq_id, yop_id]),
            str(body.get("agency_ids")),
        )
        check(
            "établissement principal synchronisé",
            body.get("agency_id") == yop_id,
            str(body.get("agency_id")),
        )

        r = await client.put(
            f"/api/v1/core/users/{user_id}/agencies",
            headers=admin_auth,
            json={"agency_ids": [hq_id], "default_agency_id": yop_id},
        )
        check(
            "défaut hors affectations refusé (400)",
            r.status_code == 400,
            r.text[:200],
        )

        # ------------------------------------------------------------ #
        # 5. Révocation : le jeton en cours tombe immédiatement
        # ------------------------------------------------------------ #
        print("\n[5] Révocation de l'accès")
        r = await client.post(f"/api/v1/core/users/{user_id}/revoke", headers=admin_auth)
        check("révocation 200", r.status_code == 200, r.text[:300])
        check("compte suspendu", r.json().get("is_active") is False)

        r = await client.get("/api/v1/core/auth/me", headers=awa_auth)
        check("jeton en cours invalidé (401)", r.status_code == 401, r.text[:200])

        r = await login("awa@abc.com", awa_password)
        check(
            "connexion refusée pendant la suspension",
            r.status_code in (401, 403),
            r.text[:200],
        )

        r = await client.post(
            f"/api/v1/core/users/{user_id}/reactivate", headers=admin_auth
        )
        check(
            "réactivation 200",
            r.status_code == 200 and r.json().get("is_active") is True,
            r.text[:200],
        )

        r = await login("awa@abc.com", awa_password)
        check("connexion rétablie", r.status_code == 200, r.text[:200])
        awa_auth = await lift_provisional(auth(r.json()["access_token"]), awa_password)

        # ------------------------------------------------------------ #
        # 6. Réinitialisation du mot de passe
        # ------------------------------------------------------------ #
        print("\n[6] Réinitialisation du mot de passe")
        r = await client.post(
            f"/api/v1/core/users/{user_id}/reset-password",
            headers=admin_auth,
            json={},
        )
        check("réinitialisation 200", r.status_code == 200, r.text[:300])
        new_password = r.json().get("generated_password")
        check(
            "nouveau mot de passe généré",
            isinstance(new_password, str) and len(new_password) >= 12,
        )
        check(
            "changement de nouveau imposé",
            r.json().get("must_change_password") is True,
        )

        r = await client.get("/api/v1/core/auth/me", headers=awa_auth)
        check("session coupée par la réinitialisation (401)", r.status_code == 401)

        r = await login("awa@abc.com", new_password or "")
        check(
            "connexion avec le nouveau mot de passe",
            r.status_code == 200,
            r.text[:200],
        )
        # La réinitialisation a réarmé la contrainte : on la lève pour la suite.
        awa_auth = await lift_provisional(
            auth(r.json()["access_token"]), new_password or ""
        )

        # ------------------------------------------------------------ #
        # 7. Suppression conditionnée à l'absence d'historique
        # ------------------------------------------------------------ #
        print("\n[7] Suppression")
        r = await client.get("/api/v1/core/auth/me", headers=admin_auth)
        admin_id = r.json()["id"]

        r = await client.delete(f"/api/v1/core/users/{admin_id}", headers=admin_auth)
        check("suppression de son propre compte refusée (403)", r.status_code == 403)

        # Awa a attribué des rôles : elle a laissé une trace.
        r = await client.get(f"/api/v1/core/users/{user_id}", headers=admin_auth)
        check(
            "fiche : historique détecté",
            r.json().get("has_history") is True,
            str(r.json().get("has_history")),
        )

        r = await client.delete(f"/api/v1/core/users/{user_id}", headers=admin_auth)
        check("suppression refusée (409)", r.status_code == 409, r.text[:200])
        check(
            "code d'erreur de la suppression",
            r.json().get("detail", {}).get("code") == "user_has_history",
            str(r.json())[:200],
        )

        r = await client.get(f"/api/v1/core/users/{user_id}", headers=admin_auth)
        check("compte conservé", r.status_code == 200)

        # Koffi n'a rien fait : sa suppression est possible.
        r = await client.delete(f"/api/v1/core/users/{koffi_id}", headers=admin_auth)
        check("suppression d'un compte sans historique (204)", r.status_code == 204)

        r = await client.get(f"/api/v1/core/users/{koffi_id}", headers=admin_auth)
        check("compte supprimé (404)", r.status_code == 404, r.text[:200])

        # ------------------------------------------------------------ #
        # 8. Journalisation
        # ------------------------------------------------------------ #
        print("\n[8] Journalisation des écritures")
        reset_tenant_context()
        async with AsyncSessionLocal() as session:
            actions = [
                row[0]
                for row in (await session.execute(select(AuditLog.action))).all()
            ]
        for expected in (
            "user.create",
            "user.role_change",
            "user.agency_change",
            "user.revoke",
            "user.reset_password",
            "user.delete",
        ):
            check(f"action « {expected} » journalisée", expected in actions)

        # ------------------------------------------------------------ #
        # 9. Accès console conservé pour l'administrateur plateforme
        # ------------------------------------------------------------ #
        print("\n[9] Accès console")
        r = await login("koffi@abc.com", "Koffi@123456")
        check("compte supprimé : connexion impossible", r.status_code in (401, 403))

        # Awa a deux établissements : le jeton doit d'abord en choisir un.
        r = await client.get("/api/v1/core/admin/overview", headers=awa_auth)
        check(
            "choix d'établissement exigé avant tout (403 agency_required)",
            r.status_code == 403
            and r.json().get("detail", {}).get("code") == "agency_required",
            r.text[:200],
        )

        r = await client.post(
            "/api/v1/core/auth/select-agency",
            headers=awa_auth,
            json={"agency_id": yop_id},
        )
        check("sélection d'établissement 200", r.status_code == 200, r.text[:200])
        awa_auth = auth(r.json()["access_token"])

        r = await client.get("/api/v1/core/admin/overview", headers=awa_auth)
        check(
            "administrateur plateforme : accès console conservé",
            r.status_code == 200,
            r.text[:200],
        )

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




