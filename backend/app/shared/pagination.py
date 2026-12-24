"""Helpers de pagination partagés par les routeurs.

Objectif : exposer un **total** exploitable par le frontend sans changer la
forme des réponses existantes. Le total est transmis dans l'en-tête
`X-Total-Count` (exposé par le CORS), le corps restant un tableau JSON.

Cela permet de migrer les listes vers une pagination serveur page par page,
sans casser les hooks déjà en place qui attendent un tableau.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Query, Response

#: Taille de page maximale acceptée (protège la base et le réseau).
MAX_LIMIT = 200

#: Plafond de sécurité des listes : au-delà, le client demande la page suivante.
HARD_LIMIT = 1000

#: Paramètres ``skip`` et ``limit`` bornés, à employer dans toutes les listes.
Skip = Annotated[int, Query(ge=0, description="Nombre de lignes à ignorer")]
Limit = Annotated[
    int, Query(ge=1, le=HARD_LIMIT, description="Taille de page (max 1000)")
]


def pagination_params(
    skip: int = Query(0, ge=0, description="Nombre de lignes à ignorer"),
    limit: int = Query(
        100, ge=1, le=MAX_LIMIT, description="Taille de page (max 200)"
    ),
) -> tuple[int, int]:
    """Dépendance de pagination : borne les paramètres d'entrée."""
    return skip, limit


def set_total_count(response: Response, total: int) -> None:
    """Publie le total dans l'en-tête `X-Total-Count`."""
    response.headers["X-Total-Count"] = str(int(total))
