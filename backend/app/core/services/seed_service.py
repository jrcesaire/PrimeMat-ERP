"""
Service de bootstrap — crée les données de démarrage au premier lancement.

Idempotent et sûr :
- Ne crée rien si les données existent déjà
- Ne réinitialise JAMAIS un mot de passe existant
- Log uniquement l'email du compte créé, jamais le mot de passe

Crée :
- les devises de référence (catalogue ISO 4217 complet, voir
  ``app.core.data.countries_currencies``)
- l'entreprise par défaut (+ agence principale)
- les permissions système
- les rôles système (admin, manager, vendeur, comptable, magasinier)
- le premier compte super-administrateur (config FIRST_ADMIN_*)
"""
from __future__ import annotations

import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.data.countries_currencies import CURRENCIES
from app.core.security import hash_password
from app.core.services.user_code_service import assign_user_code

logger = logging.getLogger(__name__)


def _default_short_code(company_code: str | None, agency_name: str) -> str:
    """Code de numérotation (3 caractères) du premier établissement (D-03).

    Reprend le code de l'entreprise (``GEA``) — c'est le siège — et bascule sur
    les premières lettres de son nom quand l'entreprise n'a pas de code
    exploitable. Complété par ``X`` pour garantir exactement 3 caractères.
    """
    company_letters = re.sub(r"[^A-Za-z]", "", (company_code or "")).upper()
    if len(company_letters) >= 3:
        return company_letters[:3]
    name_letters = re.sub(r"[^A-Za-z]", "", (agency_name or "")).upper()
    base = (company_letters + name_letters) or "HQX"
    return base[:3].ljust(3, "X")

# ------------------------------------------------------------------ #
# Référentiels
# ------------------------------------------------------------------ #
# Les devises de référence proviennent de ``app.core.data.countries_currencies``
# (généré depuis l'extrait officiel de la Banque de France, complété par CLDR).
# Elles ne sont donc plus listées ici : le catalogue complet — et non plus les
# quatre devises historiques — est ainsi disponible à la première installation.

# Ressources → actions ouvertes aux rôles métier
SYSTEM_PERMISSIONS: dict[str, list[str]] = {
    "company": ["view", "create", "edit"],
    # ``view_all`` / ``admin_all`` : portée inter-établissements (D-01, D-02, D-09).
    # - view_all  → consulter tous les établissements (auditeur groupe) ;
    # - admin_all → administrer tous les établissements (administrateur groupe).
    "agency": ["view", "view_all", "create", "edit", "admin_all"],
    "user": ["view", "create", "edit", "delete"],
    "role": ["view", "create", "edit", "delete"],
    "permission": ["view"],
    # --- Console d'administration (backoffice séparé) ------------------ #
    # ``admin:view`` est l'unique clé d'entrée du backoffice : elle n'ouvre
    # aucun écran métier par elle-même (les actions restent gardées par
    # ``user:*``, ``role:*``, ``agency:*``, ``product:*``…).
    "admin": ["view"],
    # Identité de la console (logo, libellé) : réglable sans redéploiement.
    "branding": ["view", "edit"],
    "setting": ["view", "edit"],
    "module": ["view", "install", "activate", "deactivate"],
    "currency": ["view", "edit"],
    "tax": ["view", "create", "edit"],
    "sequence": ["view", "edit"],
    "audit_log": ["view"],
    "product": ["view", "create", "edit", "delete"],
    "category": ["view", "create", "edit", "delete"],
    "unit": ["view", "create", "edit"],
    "partner": ["view", "create", "edit", "delete"],
    "site": ["view", "create", "edit"],
    "quote": ["view", "create", "edit", "confirm", "delete", "send"],
    # ``credit_override`` : laisser livrer une vente non soldée.
    "order": ["view", "create", "edit", "confirm", "delete", "credit_override"],
    "warehouse": ["view", "create", "edit"],
    "stock_level": ["view", "edit"],
    "stock_movement": ["view", "create"],
    "invoice": ["view", "create", "edit", "cancel", "delete", "send"],
    "payment": ["view", "create", "edit", "cancel", "delete"],
    "purchase": ["view", "create", "edit", "delete", "confirm"],
    "purchase_request": ["view", "edit", "approve", "delete"],
    "purchase_order": ["view", "edit", "confirm", "cancel"],
    "purchase_reception": ["view", "create", "validate"],
    "purchase_invoice": ["view", "edit", "post", "pay"],
    "delivery": ["view", "create", "edit", "confirm", "delete"],
    # ``approve`` : donner son accord aux dépenses dépassant le seuil réglé.
    "expense": ["view", "create", "edit", "delete", "approve"],
    "treasury": ["view", "create", "edit", "delete"],
    "report": ["view"],
    "pos": ["view", "create", "edit", "close"],
    "account": ["view", "create", "edit"],
    "journal_entry": ["view", "create", "edit", "post"],
    "fiscal_year": ["view", "create", "edit", "close"],
    "employee": ["view", "create", "edit", "delete", "archive", "approve_delete"],
    "contract": ["view", "create", "edit", "delete"],
    "payroll_structure": ["view", "edit"],
    "payroll_period": ["view", "create", "edit", "close"],
    "payslip": ["view", "create", "edit", "validate", "cancel", "pay"],
}
ROLES: list[dict] = [
    {
        "code": "admin",
        "name": "Administrateur",
        "description": "Accès total au système.",
        "is_system": True,
        "is_global": True,
        "permissions": None,  # toutes
    },
    {
        # D-01 / D-02 : administre **tous** les établissements de l'entreprise.
        # Le droit est porté par la permission ``agency:admin_all`` (RBAC), plus
        # par un booléen sur l'utilisateur : il est traçable et révocable.
        "code": "group_admin",
        "name": "Administrateur groupe",
        "description": "Administre tous les établissements de l'entreprise.",
        "is_system": True,
        "is_global": True,
        "permissions": {
            "agency": ["view", "view_all", "create", "edit", "admin_all"],
            "user": ["view", "create", "edit"],
            "role": ["view"],
            "setting": ["view"],
            "report": ["view"],
        },
    },
    {
        # D-09 : contrôle croisé en **lecture seule** sur tous les établissements.
        "code": "group_auditor",
        "name": "Auditeur groupe",
        "description": (
            "Consulte tous les établissements en lecture seule (contrôle, "
            "consolidation)."
        ),
        "is_system": True,
        "is_global": True,
        "permissions": {
            "agency": ["view", "view_all"],
            "report": ["view"],
            "invoice": ["view"],
            "payment": ["view"],
            "expense": ["view"],
            "treasury": ["view"],
            "journal_entry": ["view"],
            "account": ["view"],
            "fiscal_year": ["view"],
            "purchase_invoice": ["view"],
            "delivery": ["view"],
            "partner": ["view"],
            "product": ["view"],
            "stock_level": ["view"],
        },
    },
    {
        # Administrateur de la console d'administration (backoffice).
        #
        # Il n'est **pas** superutilisateur : il reste soumis aux filtres
        # d'entreprise et d'établissement. Son périmètre est celui de
        # l'administration des accès, pas celui de l'exploitation (aucun droit
        # sur les ventes, la comptabilité ou la trésorerie).
        "code": "platform_admin",
        "name": "Administrateur plateforme",
        "description": (
            "Administre la console : comptes, rôles, établissements et "
            "disponibilité du catalogue."
        ),
        "is_system": True,
        "is_global": True,
        "permissions": {
            "admin": ["view"],
            "user": ["view", "create", "edit", "delete"],
            "role": ["view", "create", "edit", "delete"],
            "permission": ["view"],
            "agency": ["view", "view_all", "create", "edit", "admin_all"],
            "product": ["view", "edit"],
            "category": ["view"],
            "audit_log": ["view"],
            "setting": ["view"],
        },
    },
    {
        "code": "manager",
        "name": "Manager",
        "description": "Gère l'activité courante : ventes, stock, clients, rapports.",
        "is_system": True,
        "is_global": False,
        "permissions": {
            "product": ["view", "create", "edit"],
            "partner": ["view", "create", "edit"],
            "quote": ["view", "create", "edit", "confirm", "delete", "send"],
            "order": ["view", "create", "edit", "confirm", "credit_override"],
            "stock_level": ["view"],
            "stock_movement": ["view", "create"],
            "invoice": ["view", "create", "delete", "send"],
            "payment": ["view", "create", "delete"],
            "purchase": ["view", "create", "edit", "delete"],
            "purchase_request": ["view", "edit", "approve", "delete"],
            "purchase_order": ["view", "edit", "confirm", "cancel"],
            "purchase_reception": ["view", "create", "validate"],
            "purchase_invoice": ["view", "edit", "post", "pay"],
            "delivery": ["view", "create", "confirm", "delete"],
            "expense": ["view", "create", "edit", "approve"],
            # Trésorerie : comptes, relevés bancaires et rapprochement
            "treasury": ["view", "create", "edit"],
            # Comptabilité : états, écritures et clôture d'exercice
            "account": ["view", "create", "edit"],
            "journal_entry": ["view", "create", "edit", "post"],
            "fiscal_year": ["view", "create", "edit", "close"],
            "report": ["view"],
            "pos": ["view", "create", "edit", "close"],
            # RH : consultation et validation du niveau Manager de la
            # suppression d'un salarié (Admin → Manager → SuperAdmin).
            "employee": ["view", "edit", "archive", "approve_delete"],
        },
    },
    {
        "code": "sales",
        "name": "Vendeur",
        "description": "Création de devis et commandes, consultation du catalogue.",
        "is_system": True,
        "is_global": False,
        "permissions": {
            "product": ["view"],
            "partner": ["view", "create"],
            "quote": ["view", "create", "edit", "send"],
            "order": ["view", "create"],
            "stock_level": ["view"],
            "payment": ["view", "create"],
            "site": ["view", "create"],
            "pos": ["view", "create"],
        },
    },
    {
        "code": "accountant",
        "name": "Comptable",
        "description": "Facturation, paiements, suivi financier.",
        "is_system": True,
        "is_global": False,
        "permissions": {
            "partner": ["view"],
            "quote": ["view"],
            "order": ["view"],
            "invoice": ["view", "create", "edit", "cancel", "send"],
            "payment": ["view", "create", "edit"],
            "purchase": ["view"],
            "purchase_invoice": ["view", "edit", "post", "pay"],
            "expense": ["view", "create", "edit"],
            # Trésorerie : comptes, relevés bancaires et rapprochement
            "treasury": ["view", "create", "edit"],
            # Comptabilité : états, écritures et clôture d'exercice
            "account": ["view", "create", "edit"],
            "journal_entry": ["view", "create", "edit", "post"],
            "fiscal_year": ["view", "create", "edit", "close"],
            # Journal d'audit comptable (lecture seule)
            "audit_log": ["view"],
            "tax": ["view"],
            "currency": ["view"],
            "report": ["view"],
        },
    },
    {
        "code": "warehouse",
        "name": "Magasinier",
        "description": "Gestion des entrepôts et mouvements de stock.",
        "is_system": True,
        "is_global": False,
        "permissions": {
            "product": ["view"],
            "warehouse": ["view", "create", "edit"],
            "stock_level": ["view", "edit"],
            "stock_movement": ["view", "create"],
            "delivery": ["view", "create", "confirm"],
            "purchase": ["view"],
            "purchase_order": ["view"],
            "purchase_reception": ["view", "create", "validate"],
        },
    },
    {
        "code": "hr",
        "name": "Ressources humaines",
        "description": "Gestion du personnel, contrats et bulletins de paie.",
        "is_system": True,
        "is_global": False,
        "permissions": {
            "employee": ["view", "create", "edit", "delete", "archive"],
            "contract": ["view", "create", "edit", "delete"],
            "payroll_structure": ["view"],
            "payroll_period": ["view", "create"],
            "payslip": ["view", "create", "edit", "validate"],
            "report": ["view"],
        },
    },
]
# ------------------------------------------------------------------ #
# Données de référence
# ------------------------------------------------------------------ #
async def seed_base_currencies(session: AsyncSession) -> list[str]:
    """Insère les devises de référence manquantes. Retourne les codes créés.

    Les devises sont des **données de référence**, communes à toutes les
    entreprises : elles doivent exister même quand le bootstrap automatique est
    désactivé (``BOOTSTRAP_ON_STARTUP=false``), sans quoi le parcours de
    première installation refuse la devise choisie — ``/setup/admin`` valide la
    devise **avant** de peupler quoi que ce soit.

    Opération idempotente : une seule lecture des codes existants, puis les
    seules insertions manquantes.
    """
    from app.core.models.currency import Currency

    existing = set(
        (await session.execute(select(Currency.code))).scalars().all()
    )
    created: list[str] = []
    for code, (name, symbol, decimals) in CURRENCIES.items():
        if code in existing:
            continue
        session.add(Currency(
            code=code, name=name, symbol=symbol,
            decimal_places=decimals, is_active=True,
        ))
        created.append(code)
    if created:
        await session.flush()
    return created


async def seed_reference_data() -> list[str]:
    """Peuple les données de référence au démarrage, inconditionnellement.

    Appelée par le lifespan de l'application : le parcours de première
    installation doit pouvoir valider la devise choisie même lorsque le
    bootstrap automatique est désactivé — c'est la configuration attendue en
    production.
    """
    if settings.relay_mode:
        return []  # Un poste relais reçoit tout du serveur.

    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        created = await seed_base_currencies(session)
        await session.commit()
        return created


# ------------------------------------------------------------------ #
# Bootstrap
# ------------------------------------------------------------------ #
async def bootstrap_defaults(
    session: AsyncSession,
    *,
    company_name: str | None = None,
    company_code: str | None = None,
    company_currency: str | None = None,
    agency_name: str | None = None,
    agency_code: str | None = None,
    admin_email: str | None = None,
    admin_password: str | None = None,
    admin_first_name: str | None = None,
    admin_last_name: str | None = None,
) -> dict[str, list[str]]:
    """Crée les données de démarrage si nécessaire. Retourne les créations.

    Les valeurs par défaut viennent des variables d'environnement
    ``FIRST_COMPANY_*`` / ``FIRST_ADMIN_*``. Le wizard de premier
    lancement (``/setup``) peut passer des valeurs explicites issues
    du formulaire de configuration initiale.
    """
    from app.core.models.company import Agency, Company, company_currencies
    from app.core.models.currency import Currency
    from app.core.models.role import Permission, Role, RolePermission
    from app.core.models.user import User, UserRole

    # Résolution des paramètres (overrides > variables d'environnement)
    company_name = company_name or settings.first_company_name
    company_code = company_code or settings.first_company_code
    company_currency = company_currency or settings.first_company_currency
    agency_name = agency_name or settings.first_agency_name
    agency_code = agency_code or settings.first_agency_code
    admin_email = (admin_email or settings.first_admin_email).lower()
    admin_password = admin_password or settings.first_admin_password
    admin_first_name = admin_first_name or settings.first_admin_first_name
    admin_last_name = admin_last_name or settings.first_admin_last_name

    created: dict[str, list[str]] = {
        "currencies": [], "companies": [], "agencies": [],
        "perms": [], "roles": [], "users": [], "categories": [],
    }

    # 1. Devises — données de référence, voir `seed_base_currencies`
    created["currencies"] = await seed_base_currencies(session)

    # 2. Entreprise par défaut
    company = (await session.execute(
        select(Company).where(Company.code == company_code)
    )).scalar_one_or_none()
    if company is None:
        company = Company(
            name=company_name,
            code=company_code,
            currency_code=company_currency,
            tax_country="CI",
            is_active=True,
        )
        session.add(company)
        await session.flush()
        created["companies"].append(company.name)
        # + devise autorisée
        await session.execute(
            company_currencies.insert().values(
                company_id=company.id, currency_code=company_currency
            )
        )

    # 3. Agence principale
    agency = (await session.execute(
        select(Agency).where(Agency.company_id == company.id).limit(1)
    )).scalar_one_or_none()
    if agency is None:
        agency = Agency(
            company_id=company.id,
            name=agency_name,
            code=agency_code,
            #: Code de numérotation (D-03) : sans lui, le siège émettrait des
            #: numéros sans segment d'établissement — impossible à distinguer
            #: de ceux d'un site. Dérivé du code entreprise, à défaut du nom.
            short_code=_default_short_code(company.code, agency_name),
            is_active=True,
            #: Premier établissement de l'entreprise = siège (reçoit les
            #: données historiques et sert de défaut aux utilisateurs).
            is_headquarters=True,
        )
        session.add(agency)
        await session.flush()
        created["agencies"].append(agency.name)
# 4. Permissions système
    perm_map: dict[str, Permission] = {}
    for resource, actions in SYSTEM_PERMISSIONS.items():
        for action in actions:
            perm = (await session.execute(
                select(Permission).where(
                    Permission.resource == resource,
                    Permission.action == action,
                    Permission.company_id == company.id,
                )
            )).scalar_one_or_none()
            if perm is None:
                perm = Permission(
                    resource=resource,
                    action=action,
                    description=f"{action} {resource}",
                    company_id=company.id,
                )
                session.add(perm)
                await session.flush()
                created["perms"].append(f"{resource}:{action}")
            perm_map[f"{resource}:{action}"] = perm

    # 5. Rôles système
    role_map: dict[str, Role] = {}
    for role_def in ROLES:
        role = (await session.execute(
            select(Role).where(
                Role.code == role_def["code"], Role.company_id == company.id
            )
        )).scalar_one_or_none()
        if role is None:
            role = Role(
                name=role_def["name"],
                code=role_def["code"],
                description=role_def["description"],
                is_system=role_def["is_system"],
                is_global=role_def["is_global"],
                company_id=company.id,
            )
            session.add(role)
            await session.flush()

            # Permissions du rôle
            if role_def["permissions"] is None:
                # Admin → toutes les permissions
                for key, perm in perm_map.items():
                    session.add(RolePermission(role_id=role.id, permission_id=perm.id))
            else:
                for res, actions in role_def["permissions"].items():
                    for action in actions:
                        perm = perm_map.get(f"{res}:{action}")
                        if perm:
                            session.add(RolePermission(role_id=role.id, permission_id=perm.id))
            await session.flush()
            created["roles"].append(role_def["code"])
        role_map[role_def["code"]] = role
# 6. Compte super-administrateur initial
    admin_user = (await session.execute(
        select(User).where(User.email == admin_email)
    )).scalar_one_or_none()

    if admin_user is None:
        admin_user = User(
            email=admin_email,
            first_name=admin_first_name,
            last_name=admin_last_name,
            password_hash=hash_password(admin_password),
            company_id=company.id,
            agency_id=agency.id,
            is_active=True,
            is_verified=True,
            is_superuser=True,
        )
        session.add(admin_user)
        await session.flush()
        await assign_user_code(session, admin_user)
        # Attache le rôle admin
        if "admin" in role_map:
            session.add(UserRole(user_id=admin_user.id, role_id=role_map["admin"].id))
        created["users"].append(admin_user.email)

    # 7. Arborescence standard des catégories de produits
    from app.modules.catalogue.services.category_seed import seed_categories

    cat_created = await seed_categories(session, company.id)
    if cat_created:
        created["categories"] = cat_created

    # 7 bis. Unités de mesure usuelles — sans elles, le sélecteur « Unité » du
    # formulaire produit serait vide à l'installation.
    from app.modules.catalogue.services.unit_seed import seed_units

    unit_created = await seed_units(session, company.id)
    if unit_created:
        created["units"] = unit_created

    # 8. Plan comptable OHADA + journaux standards
    from app.modules.accounting.services.account_service import AccountService

    acct_service = AccountService(session)
    accounts_created = await acct_service.seed_ohada_chart(
        company.id, company.chart_of_accounts
    )
    journals_created = await acct_service.seed_default_journals(company.id)
    if accounts_created or journals_created:
        created["accounts"] = accounts_created
        created["journals"] = journals_created

    # Le socle (entreprise, rôles, permissions, compte, plan comptable) est
    # validé **avant** l'étape Paie : celle-ci est indépendante et best-effort,
    # pour qu'un schéma Paie absent (migrations partielles, suite de tests qui
    # n'importe pas tous les modèles) ne fasse jamais échouer le bootstrap.
    await session.commit()

    # 9. Paramétrage de paie (structure + règles Côte d'Ivoire)
    try:
        from app.modules.payroll.seed.payroll_ci import seed_payroll_ci

        payroll_created = await seed_payroll_ci(session, company.id)
        await session.commit()
        if any(payroll_created.values()):
            created["payroll"] = payroll_created
    except Exception:  # noqa: BLE001 — best effort (schéma Paie absent)
        await session.rollback()
        logger.exception("Peuplement du paramétrage de paie impossible")

    return created


async def _sync_system_permissions(session: AsyncSession) -> list[str]:
    """Synchronisation *add-only* des permissions et rôles système.

    Le bootstrap ne tourne que sur une base vide : toute permission ajoutée
    ultérieurement à ``SYSTEM_PERMISSIONS`` (ex. les actions ``delete`` de la
    cascade de suppression) n'existerait jamais sur une base existante.
    Idempotent — ne crée ni ne supprime rien d'autre :

    - crée les lignes ``Permission`` manquantes (par entreprise) ;
    - complète les grants ``RolePermission`` des rôles système existants
      d'après les définitions de ``ROLES`` (admin → toutes).

    Retourne la liste des ajouts (``["invoice:delete", "manager+=quote:delete", …]``).
    """
    from app.core.models.company import Company
    from app.core.models.role import Permission, Role, RolePermission

    added: list[str] = []
    companies = (await session.execute(select(Company))).scalars().all()

    for company in companies:
        # 1. Permissions manquantes pour cette entreprise
        existing = (await session.execute(
            select(Permission).where(Permission.company_id == company.id)
        )).scalars().all()
        perm_map: dict[str, Permission] = {
            f"{p.resource}:{p.action}": p for p in existing
        }
        for resource, actions in SYSTEM_PERMISSIONS.items():
            for action in actions:
                code = f"{resource}:{action}"
                if code in perm_map:
                    continue
                perm = Permission(
                    resource=resource,
                    action=action,
                    description=f"{action} {resource}",
                    company_id=company.id,
                )
                session.add(perm)
                await session.flush()
                perm_map[code] = perm
                added.append(code)

        # 1 bis. Rôles système manquants (ex. group_admin / group_auditor
        # ajoutés après la première installation). Add-only : un rôle existant
        # n'est jamais renommé ni supprimé.
        known_roles = {
            role.code: role
            for role in (
                await session.execute(
                    select(Role).where(
                        Role.company_id == company.id, Role.is_system.is_(True)
                    )
                )
            ).scalars().all()
        }
        for role_def in ROLES:
            if role_def["code"] in known_roles:
                continue
            role = Role(
                company_id=company.id,
                code=role_def["code"],
                name=role_def["name"],
                description=role_def.get("description"),
                is_system=True,
                is_global=bool(role_def.get("is_global", False)),
                is_active=True,
            )
            session.add(role)
            await session.flush()
            known_roles[role.code] = role
            added.append(f"role:{role.code}")

        # 2. Grants des rôles système existants (add-only)
        role_defs = {r["code"]: r for r in ROLES}
        roles = (await session.execute(
            select(Role).where(Role.company_id == company.id, Role.is_system.is_(True))
        )).scalars().all()
        for role in roles:
            role_def = role_defs.get(role.code)
            if role_def is None:
                continue
            granted = set((await session.execute(
                select(RolePermission.permission_id).where(
                    RolePermission.role_id == role.id
                )
            )).scalars().all())
            if role_def["permissions"] is None:
                wanted = list(perm_map.keys())
            else:
                wanted = [
                    f"{res}:{act}"
                    for res, acts in role_def["permissions"].items()
                    for act in acts
                ]
            for code in wanted:
                perm = perm_map.get(code)
                if perm is None or perm.id in granted:
                    continue
                session.add(RolePermission(role_id=role.id, permission_id=perm.id))
                granted.add(perm.id)
                added.append(f"{role.code}+={code}")

    await session.commit()
    if added:
        logger.info("Permissions système synchronisées : %s", ", ".join(added))
    return added


async def sync_system_permissions() -> list[str]:
    """Point d'entrée — ouvre sa session puis délègue à la synchro add-only."""
    if settings.relay_mode:
        return []  # Un poste relais reçoit tout du serveur.

    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        return await _sync_system_permissions(session)


async def sync_payroll_defaults() -> int:
    """Garantit la structure de paie par défaut pour chaque entreprise.

    Le socle Paie (structure + catégories + règles + organisme) n'est semé que
    par le **bootstrap**, qui ne s'exécute que sur une base vide : sur une base
    existante où le module Paie est activé plus tard, la table serait vide et
    la **liste déroulante « Structure de paie » du salarié sans option**.
    Idempotent — même esprit que ``sync_system_permissions``.

    Retourne le nombre d'entreprises dotées d'une structure à cette exécution.
    """
    if settings.relay_mode:
        return 0  # Un poste relais reçoit tout du serveur.

    from app.core.database import AsyncSessionLocal
    from app.core.models.company import Company
    from app.modules.payroll.models.structure import PayrollStructure
    from app.modules.payroll.seed.payroll_ci import build_default_structure
    from app.modules.payroll.services.settings_service import (
        PayrollSettingsService,
    )

    created = 0
    async with AsyncSessionLocal() as session:
        companies = (
            await session.execute(
                select(Company).execution_options(include_all_tenants=True)
            )
        ).scalars().all()
        for company in companies:
            try:
                existing = (
                    await session.execute(
                        select(PayrollStructure)
                        .where(PayrollStructure.company_id == company.id)
                        .execution_options(include_all_tenants=True)
                    )
                ).scalars().first()
                if existing is not None:
                    continue
                settings_values = await PayrollSettingsService(session).get(company.id)
                await build_default_structure(session, company.id, settings_values)
                created += 1
            except Exception:  # noqa: BLE001 — best effort (schéma Paie absent)
                await session.rollback()
                logger.exception(
                    "Structure de paie non créée pour l'entreprise %s", company.id
                )
        if created:
            await session.commit()
            logger.info("Structures de paie créées pour %d entreprise(s)", created)
    return created


async def sync_catalogue_defaults() -> int:
    """Garantit les unités de mesure par défaut pour chaque entreprise.

    Le socle catalogue n'est semé qu'au **bootstrap** (base vide). Sur une base
    existante, le sélecteur « Unité » du formulaire produit serait sans option :
    cette synchronisation idempotente comble le manque, sans écraser une unité
    renommée par l'utilisateur.

    Retourne le nombre d'entreprises ayant reçu au moins une unité.
    """
    if settings.relay_mode:
        return 0  # Un poste relais reçoit tout du serveur.

    from app.core.database import AsyncSessionLocal
    from app.core.models.company import Company
    from app.modules.catalogue.services.unit_seed import seed_units

    created = 0
    async with AsyncSessionLocal() as session:
        companies = (
            await session.execute(
                select(Company).execution_options(include_all_tenants=True)
            )
        ).scalars().all()
        for company in companies:
            try:
                units = await seed_units(session, company.id)
                if units:
                    created += 1
            except Exception:  # noqa: BLE001 — best effort (schéma Catalogue absent)
                await session.rollback()
                logger.exception(
                    "Unités de mesure non créées pour l'entreprise %s", company.id
                )
        if created:
            await session.commit()
            logger.info(
                "Unités de mesure créées pour %d entreprise(s)", created
            )
    return created


async def run_bootstrap_if_needed() -> dict[str, list[str]] | None:
    """Exécute le bootstrap au démarrage (dev uniquement) si la base est vide."""
    if settings.relay_mode:
        return None  # Un poste relais reçoit tout du serveur.

    if not settings.bootstrap_on_startup:
        return None

    from app.core.database import AsyncSessionLocal
    from app.core.models.user import User

    async with AsyncSessionLocal() as session:
        count = (await session.execute(
            select(User.id)
        )).scalars().first()
        if count is not None:
            logger.info("Bootstrap ignoré : des utilisateurs existent déjà.")
            return None

        created = await bootstrap_defaults(session)
        if created["users"]:
            logger.info(
                "🚀 Premier démarrage — comptes créés : "
                "entreprise=%s, admin=%s",
                created["companies"], created["users"],
            )
        return created