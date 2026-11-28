"""Règles de relance des impayés (lot L5).

Ce module ne connaît **ni la base ni le réseau** : il traduit une date
d'échéance en palier de relance, en tranche d'ancienneté et en décision
« faut-il relancer ? ». C'est volontaire — la stratégie de relance est la
partie qui doit être testée exhaustivement, sans monter une base de données.

Vocabulaire :

- **palier** (*level*) : jour de relance configuré, en jours après l'échéance
  (par défaut 3, 7 et 15). Ce sont les *étapes*, pas les niveaux de sévérité.
- **tranche** (*bucket*) : segmentation d'ancienneté pour l'écran Impayés
  (0-30, 31-60, 61-90, 90+).
"""
from __future__ import annotations

import json
from datetime import date
from typing import Any, Iterable

#: Paliers par défaut (jours après échéance).
DEFAULT_LEVELS: tuple[int, ...] = (3, 7, 15)

#: Bornes des tranches d'ancienneté (en jours), dans l'ordre croissant.
AGING_BOUNDS: tuple[tuple[int, str], ...] = (
    (30, "0-30"),
    (60, "31-60"),
    (90, "61-90"),
)
#: Libellé de la tranche au-delà de la dernière borne.
AGING_LAST = "90+"


def normalize_levels(raw: Any) -> tuple[int, ...]:
    """Normalise les paliers configurés.

    Accepte une liste, une chaîne JSON (`[3, 7, 15]`), ou une liste séparée
    par des virgules (`"3,7,15"`). Les valeurs non numériques ou négatives
    sont écartées ; un doublon est fusionné ; le résultat est trié.

    Retombe sur :data:`DEFAULT_LEVELS` si rien d'exploitable n'est fourni —
    une configuration cassée ne doit pas désactiver silencieusement les
    relances.
    """
    values: Iterable[Any]
    if raw is None or raw == "":
        return DEFAULT_LEVELS
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return DEFAULT_LEVELS
        if text.startswith("["):
            try:
                parsed = json.loads(text)
            except (ValueError, TypeError):
                return DEFAULT_LEVELS
            values = parsed if isinstance(parsed, (list, tuple)) else [parsed]
        else:
            values = text.split(",")
    elif isinstance(raw, (list, tuple, set)):
        values = raw
    else:
        values = [raw]

    cleaned: set[int] = set()
    for value in values:
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError):
            continue
        if number > 0:
            cleaned.add(number)

    return tuple(sorted(cleaned)) if cleaned else DEFAULT_LEVELS


def days_overdue(due_date: date | None, today: date | None = None) -> int:
    """Nombre de jours de retard (négatif si l'échéance est future)."""
    if due_date is None:
        return 0
    reference = today or date.today()
    return (reference - due_date).days


def level_for(days: int, levels: Iterable[int] = DEFAULT_LEVELS) -> int | None:
    """Palier applicable pour un retard donné.

    On retient le **palier le plus élevé déjà atteint**. Une facture en retard
    de 10 jours avec des paliers (3, 7, 15) doit donc être relancée pour le
    palier 7 — pas trois fois de suite pour rattraper 3 puis 7.

    ``None`` si aucun palier n'est atteint (facture non échue, ou paliers
    tous supérieurs au retard).
    """
    reached = [level for level in levels if level <= days]
    return max(reached) if reached else None


def aging_bucket(days: int) -> str:
    """Tranche d'ancienneté affichée sur l'écran Impayés."""
    if days <= 0:
        return "non échu"
    for bound, label in AGING_BOUNDS:
        if days <= bound:
            return label
    return AGING_LAST


def should_remind(
    days: int,
    levels: Iterable[int] = DEFAULT_LEVELS,
    sent_levels: Iterable[int] = (),
) -> bool:
    """Faut-il relancer maintenant ?

    Vrai si le palier courant a atteint un cran **non encore notifié**.
    Comparer au palier maximal déjà envoyé suffit : relancer pour le palier 3
    une facture déjà relancée au palier 7 serait une régression.
    """
    current = level_for(days, levels)
    if current is None:
        return False
    already_sent = list(sent_levels)
    if not already_sent:
        return True
    return current > max(already_sent)
