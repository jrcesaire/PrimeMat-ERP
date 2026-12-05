"""
Utilitaires de sécurité : hachage de mots de passe, JWT, tokens.
"""
from __future__ import annotations

import bcrypt
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt  # PyJWT

from app.core.config import settings

# Compatibilité : les appelants attrapent ``JWTError`` (nom historique de
# python-jose). PyJWT expose la même hiérarchie sous ``PyJWTError``
# (DecodeError, ExpiredSignatureError... en dérivent tous).
JWTError = jwt.PyJWTError

#: Alphabet des mots de passe générés. Sans caractères ambigus (0/O, 1/l/I) :
#: le mot de passe est lu à l'écran puis saisi à la main, parfois sur un autre
#: poste. Il contient toujours minuscule, majuscule, chiffre et symbole.
PASSWORD_ALPHABET = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!@#$%&*"


def generate_password(length: int = 14) -> str:
    """
    Génère un mot de passe initial (Q-14).

    Il est affiché **une seule fois** à la création du compte, puis le
    changement est imposé à la première connexion : l'administrateur ne conserve
    donc pas de secret durable.
    """
    if length < 8:
        raise ValueError("Un mot de passe doit contenir au moins 8 caractères")
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))


def hash_password(password: str) -> str:
    """Hache un mot de passe avec bcrypt (API native, compatible bcrypt >= 4)."""
    if len(password.encode("utf-8")) > 72:
        password = password[:72]
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Vérifie un mot de passe contre son hash bcrypt."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(
    subject: str | Any,
    expires_delta: timedelta | None = None,
    *,
    company_id: int | None = None,
    agency_id: int | None = None,
    pending_agency: bool = False,
    token_version: int | None = None,
    scopes: list[str] | None = None,
) -> str:
    """
    Crée un token d'accès JWT.

    Le token contient :
    - ``sub`` : identifiant de l'utilisateur
    - ``company_id`` : entreprise courante
    - ``agency_id`` : établissement actif (``None`` si choix en attente)
    - ``pending_agency`` : ``True`` tant que l'établissement n'a pas été choisi
    - ``scopes`` : permissions accordées
    - ``exp`` / ``iat`` : date d'expiration / d'émission

    L'établissement est porté par le jeton — jamais par un en-tête HTTP — afin
    qu'un client ne puisse pas changer de périmètre sans nouvelle authentification.
    """
    expire = datetime.now(tz=timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode: dict[str, Any] = {
        "sub": str(subject),
        "exp": expire,
        "iat": datetime.now(tz=timezone.utc),
        "iss": settings.jwt_issuer,
        "type": "access",
    }
    if company_id is not None:
        to_encode["company_id"] = company_id
    if agency_id is not None:
        to_encode["agency_id"] = agency_id
    if pending_agency:
        to_encode["pending_agency"] = True
    if token_version is not None:
        to_encode["tv"] = token_version
    if scopes:
        to_encode["scopes"] = scopes
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(
    subject: str | Any,
    expires_delta: timedelta | None = None,
    *,
    agency_id: int | None = None,
    pending_agency: bool = False,
    token_version: int | None = None,
) -> str:
    """
    Crée un token de rafraîchissement JWT.

    Le rafraîchissement conserve le périmètre (établissement actif ou choix en
    attente) : il ne peut donc jamais l'élargir.
    """
    expire = datetime.now(tz=timezone.utc) + (
        expires_delta
        or timedelta(days=settings.refresh_token_expire_days)
    )
    to_encode: dict[str, Any] = {
        "sub": str(subject),
        "exp": expire,
        "iat": datetime.now(tz=timezone.utc),
        "iss": settings.jwt_issuer,
        "type": "refresh",
    }
    if agency_id is not None:
        to_encode["agency_id"] = agency_id
    if pending_agency:
        to_encode["pending_agency"] = True
    if token_version is not None:
        to_encode["tv"] = token_version
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.jwt_algorithm)



def decode_token(token: str) -> dict[str, Any]:
    """Décode un token JWT — lève JWTError si invalide."""
    return jwt.decode(
        token,
        settings.secret_key,
        algorithms=[settings.jwt_algorithm],
        issuer=settings.jwt_issuer,
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Décode un access token — lève JWTError si invalide ou si mauvais type."""
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise JWTError("Invalid token type")
    return payload


def decode_refresh_token(token: str) -> dict[str, Any]:
    """Décode un refresh token."""
    payload = decode_token(token)
    if payload.get("type") != "refresh":
        raise JWTError("Invalid token type")
    return payload
