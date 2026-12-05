"""
Suite autonome — changement de mot de passe imposé (Q-14).

Vérifie la **contrainte**, pas seulement le drapeau :

1. un compte créé par un administrateur (mot de passe généré) a
   ``must_change_password`` à vrai ;
2. ce compte peut se connecter et lire son profil, mais **rien d'autre** :
   ``403 password_change_required`` sur toute route métier ;
3. le changement exige le mot de passe **actuel** (un jeton volé ne suffit pas) ;
4. le nouveau mot de passe doit différer de l'ancien et respecter la longueur ;
5. après changement : drapeau retombé, **ancien jeton invalidé** (token_version),
   nouveau jeton utilisable, accès métier rétabli ;
6. une **réinitialisation** par un administrateur réarme la contrainte ;
7. l'opération est journalisée.

Exécution :

    cd backend
    python test_password_change.py
"""
import asyncio
import os
import sys

DB_NAME = "test_password_change.db"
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

    from app.core.database import Base, engine
    from app.core.services.seed_service import run_bootstrap_if_needed
    from app.main import app as fastapi_app

    import app.core.models  # noqa: F401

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
        print("\n[0] Compte créé par un administrateur")
        response = await client.post(
            "/api/v1/core/auth/login",
            json={"email": "admin@abc.com", "password": "Admin@12345"},
        )
        admin = {"Authorization": f"Bearer {response.json()['access_token']}"}
        hq_id = response.json().get("agency_id")

        response = await client.get("/api/v1/core/auth/me", headers=admin)
        company_id = response.json()["company_id"]

        # Pas de mot de passe fourni → génération + changement imposé.
        response = await client.post(
            "/api/v1/core/users/",
            headers=admin,
            json={
                "email": "nouveau@abc.com",
                "first_name": "Nouveau",
                "last_name": "Compte",
                "company_id": company_id,
            },
        )
        check("compte créé", response.status_code == 201, response.text[:300])
        created = response.json()
        user_id = created["id"]
        generated = created.get("generated_password")
        check("mot de passe généré renvoyé", bool(generated), str(created)[:200])
        check(
            "changement imposé à la création",
            created.get("must_change_password") is True,
            str(created.get("must_change_password")),
        )

        await client.put(
            f"/api/v1/core/users/{user_id}/agencies",
            headers=admin,
            json={"agency_ids": [hq_id], "default_agency_id": hq_id},
        )

        # ------------------------------------------------------------ #
        print("\n[1] La contrainte bloque tout sauf le changement")
        response = await login("nouveau@abc.com", generated)
        check("connexion acceptée", response.status_code == 200, response.text[:200])
        token = response.json()["access_token"]
        user_auth = {"Authorization": f"Bearer {token}"}

        response = await client.get("/api/v1/core/auth/me", headers=user_auth)
        check("profil lisible", response.status_code == 200, response.text[:200])
        check(
            "le profil annonce le changement dû",
            response.json().get("must_change_password") is True,
            str(response.json().get("must_change_password")),
        )

        for path in (
            "/api/v1/core/agencies/",
            "/api/v1/core/auth/agencies",
            "/api/v1/catalogue/products",
        ):
            response = await client.get(path, headers=user_auth)
            code = (response.json().get("detail") or {}).get("code") if response.status_code == 403 else None
            check(
                f"« {path} » refusé (403 password_change_required)",
                response.status_code == 403 and code == "password_change_required",
                f"{response.status_code} {str(response.json())[:120]}",
            )

        # ------------------------------------------------------------ #
        print("\n[2] Le changement exige le mot de passe actuel")
        response = await client.post(
            "/api/v1/core/auth/change-password",
            headers=user_auth,
            json={"current_password": "MauvaisMotDePasse", "new_password": "MonNouveau123!"},
        )
        check(
            "mot de passe actuel erroné refusé (400)",
            response.status_code == 400,
            response.text[:200],
        )
        check(
            "code d'erreur explicite",
            (response.json().get("detail") or {}).get("code") == "wrong_password",
            str(response.json())[:200],
        )

        response = await client.post(
            "/api/v1/core/auth/change-password",
            headers=user_auth,
            json={"current_password": generated, "new_password": generated},
        )
        check(
            "nouveau = ancien refusé (400)",
            response.status_code == 400
            and (response.json().get("detail") or {}).get("code") == "same_password",
            response.text[:200],
        )

        response = await client.post(
            "/api/v1/core/auth/change-password",
            headers=user_auth,
            json={"current_password": generated, "new_password": "court"},
        )
        check("mot de passe trop court refusé (422)", response.status_code == 422, response.text[:200])

        # ------------------------------------------------------------ #
        print("\n[3] Changement accepté : effet immédiat")
        response = await client.post(
            "/api/v1/core/auth/change-password",
            headers=user_auth,
            json={
                "current_password": generated,
                "new_password": "MonNouveau123!",
            },
        )
        check("changement 200", response.status_code == 200, response.text[:300])
        new_token = response.json().get("access_token")
        check("nouveau jeton renvoyé", bool(new_token))
        new_auth = {"Authorization": f"Bearer {new_token}"}

        response = await client.get("/api/v1/core/auth/me", headers=user_auth)
        check(
            "l'ancien jeton est invalidé (401)",
            response.status_code == 401,
            f"{response.status_code} {response.text[:120]}",
        )

        response = await client.get("/api/v1/core/auth/me", headers=new_auth)
        check(
            "le nouveau jeton fonctionne et le drapeau est retombé",
            response.status_code == 200
            and response.json().get("must_change_password") is False,
            f"{response.status_code} {str(response.json())[:150]}",
        )

        response = await client.get("/api/v1/core/auth/agencies", headers=new_auth)
        check(
            "accès métier rétabli (plus de password_change_required)",
            response.status_code == 200,
            f"{response.status_code} {response.text[:150]}",
        )

        response = await login("nouveau@abc.com", "MonNouveau123!")
        check("connexion avec le nouveau mot de passe", response.status_code == 200)
        response = await login("nouveau@abc.com", generated)
        check("l'ancien mot de passe ne fonctionne plus (401)", response.status_code == 401)

        response = await client.get(
            "/api/v1/core/admin/audit",
            headers=admin,
            params={"action": "user.change_password"},
        )
        check(
            "changement journalisé",
            response.status_code == 200 and response.json()["total"] >= 1,
            response.text[:200],
        )

        # ------------------------------------------------------------ #
        print("\n[4] Une réinitialisation réarme la contrainte")
        response = await client.post(
            f"/api/v1/core/users/{user_id}/reset-password", headers=admin, json={}
        )
        check("réinitialisation 200", response.status_code == 200, response.text[:200])
        reset_password = response.json().get("generated_password") or response.json().get(
            "password"
        )
        check("nouveau mot de passe généré", bool(reset_password), str(response.json())[:200])

        response = await login("nouveau@abc.com", reset_password)
        check("connexion après réinitialisation", response.status_code == 200, response.text[:200])
        reset_auth = {"Authorization": f"Bearer {response.json()['access_token']}"}

        response = await client.get("/api/v1/core/auth/agencies", headers=reset_auth)
        check(
            "la contrainte est de nouveau active",
            response.status_code == 403
            and (response.json().get("detail") or {}).get("code")
            == "password_change_required",
            f"{response.status_code} {response.text[:150]}",
        )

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
