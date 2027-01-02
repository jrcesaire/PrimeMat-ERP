"""
Suite autonome — multi-établissement simplifié.

Vérifie de bout en bout, sur une base SQLite temporaire et l'API réelle :

1. connexion d'un superadmin mono-établissement (aucun choix demandé) ;
2. création d'un second établissement ;
3. choix obligatoire lorsqu'il existe plusieurs établissements ;
4. blocage des routes métier tant que le choix n'est pas fait (403) ;
5. changement d'établissement et nouveau jeton ;
6. affectation d'un utilisateur à un seul établissement (accès direct) ;
7. refus de création d'établissement et de sélection hors périmètre ;
8. isolation des données : une dépense créée dans A est invisible depuis B ;
9. estampillage serveur (``agency_id`` renseigné sans le client) ;
10. visibilité du socle hérité (``agency_id`` NULL) depuis les deux.

Exécution :

    cd backend
    python test_tenant_agency.py
"""
import asyncio
import os
import sys

DB_NAME = "test_tenant_agency.db"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///./{DB_NAME}"
os.environ["BOOTSTRAP_ON_STARTUP"] = "true"
os.environ["FIRST_COMPANY_CODE"] = "ABC"
os.environ["FIRST_ADMIN_EMAIL"] = "admin@abc.com"
os.environ["FIRST_ADMIN_PASSWORD"] = "Admin@12345"

BACKEND = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BACKEND)
os.chdir(BACKEND)

# Base neuve à chaque exécution : une exécution interrompue ne doit pas
# polluer la suivante (elle contiendrait déjà les établissements de test).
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


async def main() -> int:  # noqa: PLR0915
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select

    from app.core.database import AsyncSessionLocal, Base, engine
    from app.core.models.company import Agency
    from app.core.models.user import User
    from app.core.security import hash_password
    from app.core.services.seed_service import run_bootstrap_if_needed
    from app.core.tenant import (
        reset_tenant_context,
        set_current_agency,
        set_current_company,
    )
    from app.main import app as fastapi_app

    import app.core.models  # noqa: F401  (enregistre les tables du Core)
    import app.modules.finance.models  # noqa: F401

    from app.modules.finance.models.expense import Expense
    from app.modules.sales.models.pos_session import PosSession
    from app.modules.stock.models.inventory import Warehouse

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await run_bootstrap_if_needed()

    transport = ASGITransport(app=fastapi_app)
    async with AsyncClient(transport=transport, base_url="http://test", follow_redirects=True) as client:

        async def login(email: str, password: str):
            return await client.post(
                "/api/v1/core/auth/login",
                json={"email": email, "password": password},
            )

        # ------------------------------------------------------------ #
        # 1. Superadmin, un seul établissement : pas de choix demandé
        # ------------------------------------------------------------ #
        print("\n[1] Connexion superadmin, mono-établissement")
        r = await login("admin@abc.com", "Admin@12345")
        check("login 200", r.status_code == 200, str(r.text[:200]))
        body = r.json()
        check("aucun choix demandé", body.get("requires_agency_selection") is False)
        check("un établissement proposé", len(body.get("agencies", [])) == 1)
        hq_id = body.get("agency_id")
        check("établissement actif porté par le jeton", hq_id is not None, str(hq_id))
        admin_token = body["access_token"]
        auth = {"Authorization": f"Bearer {admin_token}"}

        r = await client.get("/api/v1/core/auth/agencies", headers=auth)
        check("GET /auth/agencies → 200", r.status_code == 200, r.text[:200])
        check("liste = 1 établissement", len(r.json()) == 1)

        # ------------------------------------------------------------ #
        # 2. Création d'un second établissement
        # ------------------------------------------------------------ #
        print("\n[2] Création de l'établissement Yopougon")
        r = await client.post(
            "/api/v1/core/agencies/",
            headers=auth,
            json={
                "name": "Yopougon",
                "code": "AG-02",
                "short_code": "yop",
                "address": {"city": "Abidjan"},
                "phone": "+22501020304",
            },
        )
        check("création → 201", r.status_code == 201, r.text[:300])
        agency_b = r.json().get("id") if r.status_code == 201 else None
        check("identifiant retourné", agency_b is not None)
        check(
            "code court normalisé en majuscules",
            (r.json().get("short_code")) == "YOP",
            str(r.json().get("short_code")),
        )

        r = await client.post(
            "/api/v1/core/agencies/",
            headers=auth,
            json={"name": "Doublon", "code": "AG-02", "short_code": "DBL"},
        )
        check("code déjà utilisé → 409", r.status_code == 409, str(r.status_code))

        r = await client.post(
            "/api/v1/core/agencies/",
            headers=auth,
            json={"name": "Sans code court", "code": "AG-03"},
        )
        check("code court obligatoire → 422", r.status_code == 422, str(r.status_code))

        r = await client.post(
            "/api/v1/core/agencies/",
            headers=auth,
            json={"name": "Code court doublon", "code": "AG-04", "short_code": "YOP"},
        )
        check("code court déjà pris → 409", r.status_code == 409, str(r.status_code))

        # ------------------------------------------------------------ #
        # 3. Plusieurs établissements : choix obligatoire
        # ------------------------------------------------------------ #
        print("\n[3] Nouvelle connexion : choix obligatoire")
        r = await login("admin@abc.com", "Admin@12345")
        body = r.json()
        check("choix demandé", body.get("requires_agency_selection") is True)
        check("deux établissements", len(body.get("agencies", [])) == 2)
        check("aucun établissement actif", body.get("agency_id") is None)
        pending_auth = {"Authorization": f"Bearer {body['access_token']}"}

        r = await client.get("/api/v1/core/agencies/", headers=pending_auth)
        check(
            "paramètres du groupe accessibles avant le choix",
            r.status_code == 200,
            str(r.status_code),
        )
        check(
            "liste des établissements servie",
            isinstance(r.json(), list) and len(r.json()) >= 2,
            r.text[:200],
        )

        r = await client.get("/api/v1/core/users/", headers=pending_auth)
        check(
            "comptes du groupe accessibles avant le choix",
            r.status_code == 200,
            str(r.status_code),
        )

        r = await client.get("/api/v1/crm/partners", headers=pending_auth)
        check("route métier bloquée (403)", r.status_code == 403, str(r.status_code))
        check(
            "code machine agency_required",
            (r.json().get("detail") or {}).get("code") == "agency_required",
            r.text[:200],
        )

        # ------------------------------------------------------------ #
        # 4. Sélection puis changement d'établissement
        # ------------------------------------------------------------ #
        print("\n[4] Sélection puis changement d'établissement")
        r = await client.post(
            "/api/v1/core/auth/select-agency",
            headers=pending_auth,
            json={"agency_id": agency_b},
        )
        check("sélection → 200", r.status_code == 200, r.text[:300])
        selected = r.json()
        check(
            "jeton porteur de l'établissement", selected.get("agency_id") == agency_b
        )
        check(
            "plus de choix en attente",
            selected.get("requires_agency_selection") is False,
        )
        b_auth = {"Authorization": f"Bearer {selected['access_token']}"}

        r = await client.get("/api/v1/core/auth/me", headers=b_auth)
        me = r.json()
        check("me → 200", r.status_code == 200, r.text[:200])
        check(
            "établissement actif = Yopougon",
            (me.get("agency") or {}).get("name") == "Yopougon",
            str(me.get("agency")),
        )

        r = await client.post(
            "/api/v1/core/auth/select-agency",
            headers=b_auth,
            json={"agency_id": hq_id},
        )
        check("retour au siège → 200", r.status_code == 200, r.text[:200])
        check("jeton de retour au siège", r.json().get("agency_id") == hq_id)

        # ------------------------------------------------------------ #
        # 5. Utilisateur mono-affectation : accès direct
        # ------------------------------------------------------------ #
        print("\n[5] Utilisateur affecté à un seul établissement")
        async with AsyncSessionLocal() as session:
            reset_tenant_context()
            admin = (
                await session.execute(
                    select(User).where(User.email == "admin@abc.com")
                )
            ).scalar_one()
            company_id = admin.company_id
            cashier = User(
                email="caissier@abc.com",
                first_name="Caissier",
                last_name="Yopougon",
                password_hash=hash_password("Caissier@12345"),
                company_id=company_id,
                is_active=True,
                is_superuser=False,
            )
            session.add(cashier)
            await session.commit()
            cashier_id = cashier.id

        r = await client.post(
            f"/api/v1/core/agencies/{agency_b}/users",
            headers=auth,
            json={"user_ids": [cashier_id]},
        )
        check("affectation → 200", r.status_code == 200, r.text[:300])

        r = await login("caissier@abc.com", "Caissier@12345")
        body = r.json()
        check("connexion caissier 200", r.status_code == 200, r.text[:200])
        check("aucun choix demandé", body.get("requires_agency_selection") is False)
        check("établissement = Yopougon", body.get("agency_id") == agency_b)
        cashier_auth = {"Authorization": f"Bearer {body['access_token']}"}

        r = await client.post(
            "/api/v1/core/agencies/",
            headers=cashier_auth,
            json={"name": "Interdit", "code": "AG-99"},
        )
        check("création refusée au non-admin (403)", r.status_code == 403)

        r = await client.post(
            "/api/v1/core/auth/select-agency",
            headers=cashier_auth,
            json={"agency_id": hq_id},
        )
        check("sélection hors périmètre refusée (403)", r.status_code == 403)
        check(
            "code machine agency_forbidden",
            (r.json().get("detail") or {}).get("code") == "agency_forbidden",
            r.text[:200],
        )

        # ------------------------------------------------------------ #
        # 6. Isolation des données et socle hérité
        # ------------------------------------------------------------ #
        print("\n[6] Isolation des pièces par établissement")
        async with AsyncSessionLocal() as session:
            set_current_company(company_id)
            set_current_agency(hq_id)
            expense = Expense(
                reference="DEP-A-0001",
                label="Ciment chantier siège",
                amount=1000,
                company_id=company_id,
            )
            session.add(expense)
            await session.commit()
            check("estampillage serveur (agency_id = siège)", expense.agency_id == hq_id)

            set_current_agency(agency_b)
            from_b = (await session.execute(select(Expense))).scalars().all()
            check(
                "invisible depuis Yopougon", len(from_b) == 0, f"{len(from_b)} ligne(s)"
            )

            set_current_agency(hq_id)
            from_a = (await session.execute(select(Expense))).scalars().all()
            check("visible depuis le siège", len(from_a) == 1, f"{len(from_a)} ligne(s)")

            # Socle hérité : aucune entreprise/établissement dans le contexte.
            reset_tenant_context()
            shared = Expense(
                reference="DEP-SOCLE",
                label="Dépense du socle",
                amount=0,
                company_id=company_id,
            )

            session.add(shared)
            await session.commit()
            check("socle enregistré sans établissement", shared.agency_id is None)

            set_current_agency(hq_id)
            a_after = (await session.execute(select(Expense))).scalars().all()
            set_current_agency(agency_b)
            b_after = (await session.execute(select(Expense))).scalars().all()
            reset_tenant_context()

            check("socle visible depuis le siège", len(a_after) == 2, f"{len(a_after)}")
            check("socle visible depuis Yopougon", len(b_after) == 1, f"{len(b_after)}")

            agency_rows = (await session.execute(select(Agency))).scalars().all()
            check(
                "siège unique par entreprise",
                sum(1 for a in agency_rows if a.is_headquarters) == 1,
                str([(a.name, a.is_headquarters) for a in agency_rows]),
            )

        # ------------------------------------------------------------ #
        # 7. Administration : identité, RBAC groupe (D-02/D-09), jetons (D-10)
        # ------------------------------------------------------------ #
        print("\n[7] Administration : identité, RBAC groupe, invalidation")
        r = await client.put(
            f"/api/v1/core/agencies/{agency_b}",
            headers=auth,
            json={"slogan": "Site de Yopougon", "address": {"city": "Abidjan"}},
        )
        check("mise à jour → 200", r.status_code == 200, r.text[:200])
        check("identité enregistrée", r.json().get("slogan") == "Site de Yopougon")

        r = await client.get(f"/api/v1/core/agencies/{agency_b}", headers=auth)
        check("détail → 200", r.status_code == 200, r.text[:200])
        check("code conservé", (r.json().get("code")) == "AG-02")

        # D-02 — le droit passe par le rôle `group_admin` (permission RBAC).
        r = await client.put(
            f"/api/v1/core/agencies/{agency_b}/roles",
            headers=auth,
            json={"user_id": cashier_id, "group_admin": True},
        )
        check("rôle admin groupe accordé → 200", r.status_code == 200, r.text[:300])

        r = await client.get(
            f"/api/v1/core/agencies/{agency_b}/users", headers=auth
        )
        members = {m["id"]: m for m in r.json()} if r.status_code == 200 else {}
        check(
            "membre marqué administrateur groupe",
            members.get(cashier_id, {}).get("group_admin") is True,
            str(members.get(cashier_id)),
        )

        r = await client.put(
            f"/api/v1/core/agencies/{agency_b}/roles",
            headers=cashier_auth,
            json={"user_id": cashier_id, "group_admin": False},
        )
        check("délégation refusée au non-superadmin (403)", r.status_code == 403)

        # D-09 — rôle auditeur : consultation de tous les sites, sans écriture.
        # Le rôle d'administration est retiré dans le même appel : un auditeur
        # ne cumule pas les deux portées.
        r = await client.put(
            f"/api/v1/core/agencies/{agency_b}/roles",
            headers=auth,
            json={
                "user_id": cashier_id,
                "group_admin": False,
                "group_auditor": True,
            },
        )
        check("rôle auditeur accordé → 200", r.status_code == 200, r.text[:300])

        r = await client.post(
            "/api/v1/core/agencies/",
            headers=cashier_auth,
            json={"name": "Auditeur", "code": "AG-90", "short_code": "AUD"},
        )
        check("écriture toujours refusée à l'auditeur (403)", r.status_code == 403)

        r = await login("caissier@abc.com", "Caissier@12345")
        body = r.json()
        check(
            "l'auditeur voit tous les établissements",
            body.get("requires_agency_selection") is True
            and len(body.get("agencies", [])) == 2,
            r.text[:200],
        )

        # D-10 — invalidation forcée : un jeton émis avant la révocation tombe.
        async with AsyncSessionLocal() as session:
            reset_tenant_context()
            target = await session.get(User, cashier_id)
            target.token_version = int(target.token_version or 1) + 1
            await session.commit()

        r = await client.get("/api/v1/core/auth/me", headers=cashier_auth)
        check("jeton périmé refusé (401)", r.status_code == 401, str(r.status_code))

        r = await client.get("/api/v1/core/agencies/", headers=auth)
        check("liste → 200", r.status_code == 200, r.text[:200])
        check("deux établissements listés", len(r.json()) == 2)

        # ------------------------------------------------------------ #
        # 8. Périmètre opérationnel (D-05) : ventes/achats/stock isolés,
        #    entrepôts et niveaux de stock partagés
        # ------------------------------------------------------------ #
        print("\n[8] Périmètre opérationnel et socle logistique")
        async with AsyncSessionLocal() as session:
            set_current_company(company_id)
            set_current_agency(hq_id)
            session.add(PosSession(reference="POS-A-0001", company_id=company_id))
            await session.commit()

            set_current_agency(agency_b)
            sessions_b = (await session.execute(select(PosSession))).scalars().all()
            check(
                "session de caisse invisible depuis Yopougon",
                len(sessions_b) == 0,
                f"{len(sessions_b)} ligne(s)",
            )

            set_current_agency(hq_id)
            sessions_a = (await session.execute(select(PosSession))).scalars().all()
            check(
                "session de caisse visible depuis le siège",
                len(sessions_a) == 1,
                f"{len(sessions_a)} ligne(s)",
            )
            check(
                "session estampillée au siège",
                sessions_a[0].agency_id == hq_id if sessions_a else False,
            )

            # Socle logistique : un dépôt physique est commun aux sites.
            reset_tenant_context()
            session.add(
                Warehouse(name="Dépôt central", code="DEP", company_id=company_id)
            )
            await session.commit()

            set_current_agency(agency_b)
            depots_b = (await session.execute(select(Warehouse))).scalars().all()
            set_current_agency(hq_id)
            depots_a = (await session.execute(select(Warehouse))).scalars().all()
            reset_tenant_context()
            check(
                "entrepôt partagé visible depuis Yopougon",
                len(depots_b) == 1,
                f"{len(depots_b)}",
            )
            check(
                "entrepôt partagé visible depuis le siège",
                len(depots_a) == 1,
                f"{len(depots_a)}",
            )

        # ------------------------------------------------------------ #
        # 9. Socle surchargeable (D-06) : copy-on-write sur les tiers
        # ------------------------------------------------------------ #
        print("\n[9] Copy-on-write du socle (tiers)")
        r = await client.post(
            "/api/v1/crm/partners",
            headers=auth,
            json={"name": "Client Socle", "code": "CLI-001", "role": "client"},
        )
        check("création du tiers → 201", r.status_code == 201, r.text[:300])
        socle_partner = r.json()
        partner_id = socle_partner.get("id")
        check(
            "tiers créé au niveau du socle (agency_id nul)",
            socle_partner.get("agency_id") is None,
            str(socle_partner.get("agency_id")),
        )

        r = await client.get(f"/api/v1/crm/partners/{partner_id}", headers=b_auth)
        check(
            "tiers du socle visible depuis Yopougon",
            r.status_code == 200 and r.json().get("name") == "Client Socle",
            r.text[:200],
        )

        # Modification depuis le siège : une surcharge locale est créée.
        r = await client.put(
            f"/api/v1/crm/partners/{partner_id}",
            headers=auth,
            json={"name": "Client Socle — siège"},
        )
        check("modification locale → 200", r.status_code == 200, r.text[:300])
        localized = r.json()
        check(
            "la modification crée une surcharge",
            localized.get("override_of_id") == partner_id
            and localized.get("agency_id") == hq_id,
            str(localized.get("override_of_id")),
        )
        check("nom modifié localement", localized.get("name") == "Client Socle — siège")

        r = await client.get(f"/api/v1/crm/partners/{partner_id}", headers=b_auth)
        check(
            "la version groupe reste intacte pour l'autre site",
            r.json().get("name") == "Client Socle"
            and r.json().get("agency_id") is None,
            r.text[:200],
        )

        r = await client.get(f"/api/v1/crm/partners/{partner_id}", headers=auth)
        check(
            "le siège voit sa version personnalisée",
            r.json().get("name") == "Client Socle — siège",
            r.text[:200],
        )

        # « Rétablir la version groupe ».
        r = await client.delete(
            f"/api/v1/crm/partners/{partner_id}/override", headers=auth
        )
        check("rétablissement → 204", r.status_code == 204, r.text[:200])

        r = await client.get(f"/api/v1/crm/partners/{partner_id}", headers=auth)
        check(
            "retour à la version groupe",
            r.json().get("name") == "Client Socle"
            and r.json().get("override_of_id") is None,
            r.text[:200],
        )

        # Le superadministrateur supprime pour tous les établissements.
        r = await client.delete(
            f"/api/v1/crm/partners/{partner_id}", headers=auth
        )
        check("suppression par le superadmin → 204", r.status_code == 204, r.text[:200])
        r = await client.get(f"/api/v1/crm/partners/{partner_id}", headers=b_auth)
        check("tiers supprimé aussi à Yopougon", r.status_code == 404, str(r.status_code))

        # ------------------------------------------------------------ #
        # 10. Numérotation par établissement (D-03)
        # ------------------------------------------------------------ #
        print("\n[10] Numérotation préfixée par le code de l'établissement")

        r = await client.get("/api/v1/core/agencies/", headers=auth)
        codes = {row["id"]: (row.get("short_code") or "") for row in r.json()}
        hq_code = codes.get(hq_id) or ""
        check("le siège porte un code de numérotation", bool(hq_code), str(hq_code))

        r = await client.get("/api/v1/core/settings/sequences", headers=auth)
        payload = r.json()
        hq_quote = next(
            (s for s in payload.get("sequences", []) if s.get("model") == "quote"), {}
        )
        hq_preview = hq_quote.get("next_reference") or ""
        check(
            "aperçu du siège préfixé par son code",
            bool(hq_code) and f"-{hq_code}-" in hq_preview,
            hq_preview,
        )
        check(
            "code de l'établissement exposé par l'API",
            payload.get("agency_code") == hq_code,
            str(payload.get("agency_code")),
        )

        r = await client.get("/api/v1/core/settings/sequences", headers=b_auth)
        payload = r.json()
        yop_quote = next(
            (s for s in payload.get("sequences", []) if s.get("model") == "quote"), {}
        )
        yop_preview = yop_quote.get("next_reference") or ""
        check("aperçu du site préfixé par YOP", "-YOP-" in yop_preview, yop_preview)
        check(
            "numérotation distincte entre les deux sites",
            bool(hq_preview) and yop_preview != hq_preview,
            f"{hq_preview} / {yop_preview}",
        )
        check(
            "compteur du site encore vierge",
            yop_quote.get("last_number") == 0,
            str(yop_quote.get("last_number")),
        )

        # ------------------------------------------------------------ #
        # 11. Paramètres hiérarchiques (D-07)
        # ------------------------------------------------------------ #
        print("\n[11] Paramètres : global → entreprise → établissement")

        probe = "d07_probe"
        me = (await client.get("/api/v1/core/auth/me", headers=auth)).json()
        company_id = me.get("company_id")
        check("company_id du profil disponible", company_id is not None, str(company_id))

        # 1) Niveau global (aucune portée).
        r = await client.post(
            "/api/v1/core/settings/",
            headers=auth,
            json={"key": probe, "value": "global", "type": "string"},
        )
        check("règle globale créée", r.status_code == 201, r.text[:200])
        r = await client.get(f"/api/v1/core/settings/{probe}", headers=auth)
        check(
            "le paramètre global est lu",
            r.json().get("value") == "global" and r.json().get("scope") == "global",
            r.text[:200],
        )

        # 2) Niveau entreprise — plus spécifique, il prend la main.
        r = await client.post(
            "/api/v1/core/settings/",
            headers=auth,
            json={
                "key": probe,
                "value": "entreprise",
                "type": "string",
                "company_id": company_id,
            },
        )
        check("règle d'entreprise créée", r.status_code == 201, r.text[:200])
        r = await client.get(f"/api/v1/core/settings/{probe}", headers=auth)
        check(
            "le siège lit la règle de l'entreprise",
            r.json().get("value") == "entreprise" and r.json().get("scope") == "company",
            r.text[:200],
        )

        # 3) Surcharge propre à Yopougon — la plus spécifique.
        r = await client.post(
            "/api/v1/core/settings/",
            headers=b_auth,
            json={
                "key": probe,
                "value": "yopougon",
                "type": "string",
                "agency_id": agency_b,
            },
        )
        check("surcharge d'établissement créée", r.status_code == 201, r.text[:200])

        r = await client.get(f"/api/v1/core/settings/{probe}", headers=b_auth)
        check(
            "le site lit sa surcharge",
            r.json().get("value") == "yopougon" and r.json().get("scope") == "agency",
            r.text[:200],
        )

        r = await client.get(f"/api/v1/core/settings/{probe}", headers=auth)
        check(
            "la règle du groupe reste inchangée",
            r.json().get("value") == "entreprise" and r.json().get("scope") == "company",
            r.text[:200],
        )

        # Retour au réglage du groupe.
        r = await client.delete(
            f"/api/v1/core/settings/{probe}/override", headers=b_auth
        )
        check("suppression de la surcharge → 204", r.status_code == 204, r.text[:200])

        r = await client.get(f"/api/v1/core/settings/{probe}", headers=b_auth)
        check(
            "le site retombe sur la règle de l'entreprise",
            r.json().get("value") == "entreprise" and r.json().get("scope") == "company",
            r.text[:200],
        )

        r = await client.delete(
            f"/api/v1/core/settings/{probe}/override", headers=b_auth
        )
        check(
            "plus de surcharge à supprimer → 404",
            r.status_code == 404,
            str(r.status_code),
        )

        # ------------------------------------------------------------ #
        # 12. Consolidation multi-établissements (D-04)
        # ------------------------------------------------------------ #
        print("\n[12] Consolidation des rapports par établissement")

        r = await client.get("/api/v1/reporting/agencies", headers=auth)
        payload = r.json()
        check(
            "établissements proposés à la consolidation",
            r.status_code == 200 and len(payload.get("agencies", [])) == 2,
            r.text[:200],
        )
        check(
            "profil superadmin autorisé à agréger",
            payload.get("can_aggregate") is True,
            str(payload.get("can_aggregate")),
        )

        r = await client.get("/api/v1/reporting/agencies-summary", headers=auth)
        rows = r.json() if r.status_code == 200 else []
        check(
            "résumé par établissement → 2 lignes",
            r.status_code == 200 and len(rows) == 2,
            r.text[:200],
        )
        check(
            "les deux établissements sont nommés",
            {row.get("agency_id") for row in rows} == {hq_id, agency_b},
            str(rows),
        )

        r = await client.get(
            f"/api/v1/reporting/agencies-summary?agency_ids={agency_b}",
            headers=auth,
        )
        rows = r.json() if r.status_code == 200 else []
        check(
            "sélection restreinte à un site",
            len(rows) == 1 and rows[0].get("agency_id") == agency_b,
            r.text[:200],
        )

        r = await client.get(
            "/api/v1/reporting/kpis?include_all_agencies=1", headers=auth
        )
        check("KPI consolidés → 200", r.status_code == 200, r.text[:200])
        aggregated = r.json() if r.status_code == 200 else {}

        r = await client.get("/api/v1/reporting/kpis", headers=b_auth)
        site_kpis = r.json() if r.status_code == 200 else {}
        check(
            "l'agrégat couvre au moins le site actif",
            float(aggregated.get("total_expenses", 0))
            >= float(site_kpis.get("total_expenses", 0)),
            f"{aggregated.get('total_expenses')} / {site_kpis.get('total_expenses')}",
        )

    await engine.dispose()
    path = os.path.join(BACKEND, DB_NAME)
    if os.path.exists(path):
        os.remove(path)

    passed = sum(1 for _, ok in CHECKS if ok)
    total = len(CHECKS)
    print(f"\nRésultat : {passed}/{total} vérifications")
    if passed != total:
        failed = [label for label, ok in CHECKS if not ok]
        print("Échecs :", ", ".join(failed))
        return 1
    print(f"TOUTES LES VÉRIFICATIONS SONT PASSÉES ({total}/{total})")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

