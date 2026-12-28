"""
Dépendances d'authentification.

Fournit :
- ``get_current_user``      — valide le JWT et retourne l'utilisateur
- ``get_current_active_user`` — même chose + vérifie ``is_active``
- ``get_current_company``    — extrait l'entreprise du token
- ``get_current_superuser``  — vérifie le statut super-utilisateur
- ``TokenPayloadDep``        — payload JWT injecté
"""
from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, Request, status
from app.core.security import JWTError

from app.core.config import settings
from app.core.database import AsyncSession, get_session
from app.core.models.user import User, UserRole
from app.core.schemas.auth import TokenPayload


#: Routes accessibles tant que l'établissement n'a pas été choisi.
#: Toute autre route répond ``403 agency_required`` — un jeton « en attente de
#: choix » ne doit jamais donner accès aux données métier.
#:
#: ``change-password`` figure ici : la contrainte de mot de passe provisoire
#: prime sur celle de l'établissement, et elle doit rester **satisfiable**.
#: Sans cette ligne, un compte multi-établissements dont le mot de passe vient
#: d'être réinitialisé boucle entre les deux refus (il n'a le droit que de
#: changer son mot de passe, et ce seul droit lui est refusé).
PENDING_AGENCY_ALLOWED_SUFFIXES: tuple[str, ...] = (
    "/core/auth/agencies",
    "/core/auth/select-agency",
    "/core/auth/change-password",
    "/core/auth/me",
    "/core/auth/logout",
    "/core/auth/refresh",
)

#: Préfixes d'*administration du groupe*, également ouverts avant le choix.
#:
#: Ces routes ne portent aucune donnée métier : elles décrivent la structure du
#: groupe (établissements) et ses comptes. Elles sont déjà protégées par le RBAC
#: (`agency:*`, `user:*`), pas par l'établissement actif — un administrateur
#: doit donc pouvoir gérer le groupe depuis l'écran de sélection, notamment
#: créer le site qu'il s'apprête à rejoindre.
PENDING_AGENCY_ALLOWED_PREFIXES: tuple[str, ...] = (
    f"{settings.api_v1_prefix}/core/agencies",
    f"{settings.api_v1_prefix}/core/users",
)


#: Routes accessibles tant que le mot de passe initial n'a pas été changé.
#:
#: Le drapeau ``users.must_change_password`` ne doit pas être décoratif : c'est
#: une **contrainte serveur**. Tant qu'il est posé, tout le reste répond
#: ``403 password_change_required`` — y compris les listes et les lectures.
PASSWORD_CHANGE_ALLOWED_SUFFIXES: tuple[str, ...] = (
    "/core/auth/change-password",
    "/core/auth/me",
    "/core/auth/logout",
)


def _password_change_required() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "password_change_required",
            "message": "Changez votre mot de passe pour continuer",
        },
    )


def _agency_required() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "agency_required",
            "message": "Sélectionnez un établissement pour continuer",
        },
    )


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> User:
    """
    Extrait et valide le token JWT depuis l'en-tête Authorization.

    Lève ``HTTPException(401)`` si le token est absent, invalide ou expiré.
    Charge l'utilisateur depuis la base.
    """
    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token d'authentification requis",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = auth_header[7:]  # strip "Bearer "

    try:
        from app.core.security import decode_access_token
        payload = decode_access_token(token)
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token invalide : {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalide",
            headers={"WWW-Authenticate": "Bearer"},
        )

    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    result = await session.execute(
        select(User)
        .where(User.id == int(user_id))
        # Eager : les rôles doivent être chargés pour éviter les lazy-loads
        # async (MissingGreenlet) lors de l'accès à user_roles[].role.
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
    )
    user: User | None = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Utilisateur introuvable",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # D-10 — invalidation forcée : tout jeton émis avant une révocation (ou
    # avant la mise en service de cette version) est refusé.
    if int(payload.get("tv") or 0) != int(getattr(user, "token_version", 1) or 1):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expirée — reconnectez-vous",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Mot de passe initial non changé : **contrainte prioritaire**. Un compte
    # créé par un administrateur (ou dont le mot de passe a été réinitialisé)
    # n'accède à rien tant qu'il n'a pas choisi son propre mot de passe. La
    # vérification passe avant celle de l'établissement : il serait absurde de
    # demander de choisir un site à un compte encore sous mot de passe provisoire.
    path = request.url.path
    if getattr(user, "must_change_password", False) and not path.endswith(
        PASSWORD_CHANGE_ALLOWED_SUFFIXES
    ):
        raise _password_change_required()

    # Choix d'établissement en attente : seules les routes de sélection et
    # l'administration du groupe passent.
    if payload.get("pending_agency"):
        allowed = path.endswith(PENDING_AGENCY_ALLOWED_SUFFIXES) or path.startswith(
            PENDING_AGENCY_ALLOWED_PREFIXES
        )
        if not allowed:
            raise _agency_required()

    # Établissement actif : revalidé en base (affectation, activation) à chaque
    # requête — un droit retiré prend effet immédiatement.
    from app.core.services.auth_service import AgencyForbidden, AuthService
    from app.core.services.audit_service import user_label
    from app.core.tenant import (
        set_current_actor,
        set_current_agency,
        set_current_company,
    )

    agency_id: int | None = None
    try:
        agency_id = await AuthService(session).resolve_agency_id(
            user, payload.get("agency_id")
        )
    except AgencyForbidden as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "agency_forbidden", "message": str(exc)},
        ) from exc

    # Isolation multi-tenant : entreprise (source de vérité : la base) et
    # établissement (jeton revalidé).
    set_current_company(None if user.is_superuser else user.company_id)
    set_current_agency(agency_id)
    set_current_actor(user.id, user_label(user))

    # Expose le périmètre aux handlers et aux logs.
    request.state.company_id = payload.get("company_id")
    request.state.agency_id = agency_id
    request.state.pending_agency = bool(payload.get("pending_agency"))
    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Valide que l'utilisateur est actif."""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Utilisateur inactif",
        )
    return current_user


async def get_current_company_id(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> int:
    """Retourne l'ID de l'entreprise courante (du token ou du profil utilisateur)."""
    company_id = getattr(request.state, "company_id", None)
    if company_id is None:
        company_id = current_user.company_id
    return company_id


async def get_current_agency_id(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> int | None:
    """Établissement actif du contexte (``None`` = aucun filtrage).

    ``None`` est une valeur légitime : jetons antérieurs à la fonctionnalité,
    superadministrateur, entreprise sans établissement. Les routes qui exigent
    un établissement doivent le vérifier explicitement.
    """
    return getattr(request.state, "agency_id", None)


def get_current_superuser(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Vérifie que l'utilisateur est super-administrateur."""
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Privilèges administrateur requis",
        )
    return current_user


def get_token_payload(request: Request) -> TokenPayload:
    """Extrait le payload JWT de la requête (pour les logs)."""
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        try:
            from app.core.security import decode_access_token
            payload = decode_access_token(auth_header[7:])
            return TokenPayload(**payload)
        except JWTError:
            pass
    return TokenPayload(sub=None)


# Dépendances FastAPI réutilisables
CurrentUser = Any  # type: ignore[type-arg]
