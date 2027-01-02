"""Codes utilisateur : deux caractères, uniques par entreprise, jamais réutilisés.

Ils identifient l'auteur d'un devis établi sans internet
(``DEV-AZG-000003-1226JK``).
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from string import ascii_uppercase

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.user import User
from app.core.models.user_code import UserCode
from app.core.tenant import INCLUDE_ALL_TENANTS

_VALID = re.compile(r"[A-Z][A-Z0-9]")


def _first_letter(text: str | None) -> str:
    plain = unicodedata.normalize("NFKD", text or "").upper()
    return next((char for char in plain if char in ascii_uppercase), "")


def candidate_codes(first_name: str | None, last_name: str | None) -> Iterator[str]:
    """Codes possibles, du plus parlant au plus arbitraire : JK, J2, J3…

    Le premier caractère est toujours une lettre : collé à une date (``1226JK``),
    le code reste lisible.
    """
    first = _first_letter(first_name) or _first_letter(last_name) or "U"
    second = _first_letter(last_name)
    if second:
        yield first + second
    others = [letter for letter in ascii_uppercase if letter != first]
    for head in [first, *others]:
        for tail in f"23456789{ascii_uppercase}01":
            yield head + tail


async def assign_user_code(
    session: AsyncSession, user: User, wanted: str | None = None
) -> str:
    """Donne un code au compte (``wanted`` : code choisi). Ne commit pas.

    Sans ``wanted``, un compte qui a déjà son code le garde. Lève ``ValueError``
    si le code demandé est mal formé ou a déjà appartenu à quelqu'un d'autre.
    """
    if wanted is None and user.short_code:
        return user.short_code
    rows = (
        await session.execute(
            select(UserCode.code, UserCode.user_id)
            .where(UserCode.company_id == user.company_id)
            .execution_options(**{INCLUDE_ALL_TENANTS: True})
        )
    ).all()
    taken = {code: owner for code, owner in rows}

    if wanted is not None:
        code = wanted.strip().upper()
        if not _VALID.fullmatch(code):
            raise ValueError(
                "Le code utilisateur compte deux caractères : une lettre, puis "
                "une lettre ou un chiffre."
            )
        if code in taken and taken[code] != user.id:
            raise ValueError(
                f"Le code {code} a déjà été attribué. Un code n'est jamais "
                "réutilisé : choisissez-en un autre."
            )
    else:
        code = next(
            (c for c in candidate_codes(user.first_name, user.last_name) if c not in taken),
            "",
        )
        if not code:
            raise ValueError("Tous les codes utilisateur de l'entreprise sont attribués.")

    if code not in taken:
        session.add(UserCode(company_id=user.company_id, code=code, user_id=user.id))
    user.short_code = code
    await session.flush()
    return code
