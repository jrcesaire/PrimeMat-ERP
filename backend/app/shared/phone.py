"""
Normalisation des numéros de téléphone — format E.164.

Utilisé par le canal WhatsApp : l'API Meta exige un numéro international sans
espace ni ponctuation (ex. ``+2250707070707``). Les saisies réelles sont très
hétérogènes en Côte d'Ivoire : ``07 07 07 07 07``, ``07.07.07.07.07``,
``+225 07 07 07 07 07``, ``00225 0707070707``…

Toute la logique est **pure** (aucune dépendance à la base ni au réseau) afin
d'être testable directement.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Caractères de mise en forme tolérés dans une saisie utilisateur.
_SEPARATORS = re.compile(r"[\s\u00a0\u202f().\-/]+")

# Longueur totale d'un numéro E.164, indicatif compris.
_MIN_DIGITS = 8
_MAX_DIGITS = 15


@dataclass(frozen=True)
class PhoneResult:
    """Résultat de normalisation.

    ``value`` vaut ``None`` en cas d'échec ; ``error`` explique alors pourquoi.
    """

    value: str | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.value is not None


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def normalize_phone(raw: str | None, default_country: str = "+225") -> PhoneResult:
    """Normalise un numéro au format E.164 (``+<indicatif><numéro>``).

    Règles appliquées, dans l'ordre :

    1. suppression des espaces et séparateurs usuels ;
    2. ``00`` initial → indicatif international (``00225…`` → ``+225…``) ;
    3. ``+`` initial → conservé tel quel ;
    4. numéro commençant par ``0`` → indicatif de l'entreprise, zéro retiré ;
    5. suite de chiffres déjà préfixée par l'indicatif → ``+`` ajouté ;
    6. sinon → indicatif par défaut concaténé.

    Le résultat est refusé si le nombre de chiffres sort de l'intervalle
    E.164 (8 à 15).
    """
    if raw is None:
        return PhoneResult(None, "Numéro absent")

    cleaned = _SEPARATORS.sub("", str(raw)).strip()
    if not cleaned:
        return PhoneResult(None, "Numéro absent")

    country = _digits(default_country)
    if not country:
        return PhoneResult(None, "Indicatif par défaut invalide")

    if cleaned.startswith("+"):
        digits = _digits(cleaned)
    elif cleaned.startswith("00"):
        digits = _digits(cleaned[2:])
    elif cleaned.startswith("0"):
        digits_only = _digits(cleaned)
        # La Côte d'Ivoire conserve le zéro initial en international
        # (+225 07 07 07 07 07) ; les autres plans nationaux utilisent un
        # préfixe de sélection qu'il faut retirer (+33 6 12 34 56 78).
        local = digits_only if country == "225" else digits_only.lstrip("0")
        digits = f"{country}{local}"
    elif cleaned.isdigit() and cleaned.startswith(country) and len(cleaned) > 9:
        digits = cleaned
    else:
        digits = f"{country}{_digits(cleaned)}"

    if not digits.isdigit():
        return PhoneResult(None, "Numéro invalide")

    if not (_MIN_DIGITS <= len(digits) <= _MAX_DIGITS):
        return PhoneResult(None, f"Numéro invalide : {len(digits)} chiffres")

    return PhoneResult(f"+{digits}")


def format_phone_display(e164: str | None) -> str:
    """Met en forme un numéro E.164 pour l'affichage (``+225 07 07 07 07 07``).

    Les numéros ivoiriens (indicatif 225, 10 chiffres locaux) sont regroupés en
    ``2 + 2 + 2 + 2 + 2`` ; les autres sont renvoyés tels quels, espacés par
    groupes de deux à partir de l'indicatif.
    """
    if not e164:
        return ""
    digits = _digits(e164)
    if digits.startswith("225") and len(digits) == 13:
        local = digits[3:]
        groups = [local[i : i + 2] for i in range(0, len(local), 2)]
        return "+225 " + " ".join(groups)
    return "+" + digits
