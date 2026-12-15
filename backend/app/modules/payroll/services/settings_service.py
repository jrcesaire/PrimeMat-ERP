"""Paramètres du module Paie — jeux de valeurs versionnés en base.

Aucun taux, plafond, barème ou seuil métier n'est codé dans ce service. Les
valeurs sont chargées depuis le jeu actif (``PayrollParameterSet``) et exposées
au moteur sous forme de dictionnaire. Le fichier ``ci_2026.json`` ne sert qu'à
amorcer un jeu ; le moteur ne le lit jamais en production.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.payroll.models.parameter import PayrollParameter, PayrollParameterSet

logger = logging.getLogger(__name__)

PAYROLL_SETTINGS_KEY = "payroll_settings"
SEED_CODE = "CI_2026"
SEED_NAME = "Paie Côte d'Ivoire 2026"
SEED_SOURCE = "CGI 2025 ; DGI (note n° 00026/2024) ; CNPS (communiqué 2023) ; CNAM/CMU"
SEED_PATH = (
    Path(__file__).resolve().parents[4] / "resources" / "payroll" / "ci_2026.json"
)


def load_seed_values() -> dict[str, Any]:
    """Charge le jeu de valeurs initial depuis le fichier de données."""
    try:
        with SEED_PATH.open(encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as exc:  # pragma: no cover — défensif
        logger.error("Jeu de paramètres de paie introuvable ou invalide : %s", exc)
        return {}


#: Valeurs initiales connues (2026). Elles ne sont **pas** utilisées comme
#: fallback de calcul : elles servent uniquement à créer le premier jeu en base.
DEFAULT_PAYROLL_SETTINGS: dict[str, Any] = load_seed_values()
ITS_2026_BRACKETS: list[dict] = list(
    DEFAULT_PAYROLL_SETTINGS.get("its_brackets") or []
)

_TAX_KEYS = {
    "contribution_nationale_rate",
    "apprenticeship_tax_rate",
    "training_tax_rate",
    "employer_contribution_expat_rate",
}


def _value_type(key: str, value: Any) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        if key.endswith(("_rate", "_percent", "rate")):
            return "percent"
        if key.endswith(("_day", "_month", "_children", "_parts", "_multiple")):
            return "integer"
        return "amount"
    if isinstance(value, (dict, list)):
        return "json"
    return "text"


def _category(key: str) -> str:
    if key.startswith("cnps"):
        return "cnps"
    if key.startswith("cmu"):
        return "cmu"
    if key.startswith("its") or key in {
        "ricf_per_half_part",
        "max_tax_parts",
        "transport_exempt",
    }:
        return "its"
    if key in _TAX_KEYS:
        return "tax"
    if key.startswith("declaration"):
        return "deadline"
    if key == "accounts":
        return "accounting"
    return "general"


def _label(key: str) -> str:
    return key.replace("_", " ").strip().capitalize()


def _parameter_values(key: str, value: Any) -> dict[str, Any]:
    value_type = _value_type(key, value)
    payload: dict[str, Any] = {
        "code": key,
        "label": _label(key),
        "category": _category(key),
        "value_type": value_type,
        "value_numeric": None,
        "value_text": None,
        "value_json": None,
        "unit": "%" if value_type == "percent" else None,
        "is_required": key
        in {
            "smig",
            "cnps_ret_sal_rate",
            "cnps_ret_pat_rate",
            "cnps_pf_rate",
            "cnps_maternity_rate",
            "cnps_at_rate",
            "cnps_retirement_ceiling",
            "cnps_other_ceiling",
            "cmu_rate_per_person",
            "cmu_employer_share",
            "cmu_employee_share",
            "ricf_per_half_part",
            "its_brackets",
        },
    }
    if value_type == "json":
        payload["value_json"] = value
    elif value_type == "text":
        payload["value_text"] = str(value)
    elif value_type == "boolean":
        payload["value_numeric"] = 1 if value else 0
    else:
        payload["value_numeric"] = float(value)
    return payload


def _parameter_value(parameter: PayrollParameter) -> Any:
    if parameter.value_type == "json":
        return parameter.value_json
    if parameter.value_type == "text":
        return parameter.value_text
    if parameter.value_type == "boolean":
        return bool(parameter.value_numeric)
    if parameter.value_type == "integer":
        return int(parameter.value_numeric or 0)
    return float(parameter.value_numeric or 0)


def _set_values(parameter_set: PayrollParameterSet) -> dict[str, Any]:
    return {p.code: _parameter_value(p) for p in parameter_set.parameters}


def _legacy_values(values: dict[str, Any], parameter_set: PayrollParameterSet) -> dict[str, Any]:
    """Ajoute les alias attendus par l'ancien frontend et les anciens tests."""
    result = dict(values)
    smig = float(result.get("smig") or 0)
    retirement_ceiling = float(result.get("cnps_retirement_ceiling") or 0)
    result["cnps_salary_rate"] = float(result.get("cnps_ret_sal_rate") or 0)
    result["cnps_employer_rate"] = sum(
        float(result.get(key) or 0)
        for key in (
            "cnps_ret_pat_rate",
            "cnps_pf_rate",
            "cnps_maternity_rate",
            "cnps_at_rate",
        )
    )
    result["cnps_ceiling_multiple"] = (
        retirement_ceiling / smig if smig else 0
    )
    result["_meta"] = {
        "id": parameter_set.id,
        "code": parameter_set.code,
        "name": parameter_set.name,
        "country": parameter_set.country,
        "version": parameter_set.version,
        "status": parameter_set.status,
        "effective_from": str(parameter_set.effective_from),
        "effective_to": (
            str(parameter_set.effective_to) if parameter_set.effective_to else None
        ),
        "source": parameter_set.source,
    }
    return result


def _validate_values(values: dict[str, Any]) -> None:
    required = [
        "smig",
        "cnps_ret_sal_rate",
        "cnps_ret_pat_rate",
        "cnps_pf_rate",
        "cnps_maternity_rate",
        "cnps_at_rate",
        "cnps_retirement_ceiling",
        "cnps_other_ceiling",
        "cmu_rate_per_person",
        "cmu_employer_share",
        "cmu_employee_share",
        "ricf_per_half_part",
        "its_brackets",
    ]
    missing = [key for key in required if values.get(key) in (None, "")]
    if missing:
        raise ValueError(
            f"Paramètres de paie obligatoires manquants : {', '.join(missing)}"
        )

    for key, value in values.items():
        if key.endswith(("_rate", "_percent")) and isinstance(value, (int, float)):
            if value < 0 or value > 100:
                raise ValueError(f"Le taux {key} doit être compris entre 0 et 100.")

    smig = float(values["smig"])
    floor = float(values.get("cnps_floor") or smig)
    if floor < smig:
        raise ValueError("Le plancher CNPS ne peut pas être inférieur au SMIG.")
    if float(values["cnps_retirement_ceiling"]) < floor:
        raise ValueError(
            "Le plafond retraite doit être supérieur ou égal au plancher CNPS."
        )
    if float(values["cnps_other_ceiling"]) < floor:
        raise ValueError(
            "Le plafond PF/AM/AT doit être supérieur ou égal au plancher CNPS."
        )

    brackets = values["its_brackets"]
    if not isinstance(brackets, list) or not brackets:
        raise ValueError("Le barème ITS doit être une liste non vide.")
    previous = 0.0
    saw_open = False
    for bracket in brackets:
        if not isinstance(bracket, dict):
            raise ValueError("Chaque tranche ITS doit être un objet.")
        rate = float(bracket.get("rate", 0))
        if rate < 0 or rate > 100:
            raise ValueError("Chaque taux ITS doit être compris entre 0 et 100.")
        up_to = bracket.get("up_to")
        if up_to is None:
            saw_open = True
            continue
        if saw_open:
            raise ValueError("La tranche ouverte doit être la dernière du barème.")
        upper = float(up_to)
        if upper <= previous:
            raise ValueError(
                "Les tranches ITS doivent être croissantes et sans chevauchement."
            )
        previous = upper
    if not saw_open:
        raise ValueError("La dernière tranche ITS doit avoir up_to = null.")



class PayrollSettingsService:
    """Lecture / écriture des jeux de paramètres de paie d'une entreprise."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _legacy_values_for_company(self, company_id: int) -> dict[str, Any]:
        """Reprend l'ancien réglage JSON ``payroll_settings`` s'il existe.

        Les taux agrégés de l'ancien format sont convertis vers le nouveau jeu :
        le taux patronal global est décomposé en retraite/PF/maternité/AT.
        """
        try:
            from app.core.models.setting import Setting

            row = (
                await self.session.execute(
                    select(Setting)
                    .where(
                        Setting.key == PAYROLL_SETTINGS_KEY,
                        Setting.company_id == company_id,
                    )
                    .execution_options(include_all_tenants=True)
                )
            ).scalars().first()
            if row is None or not row.value:
                return {}
            data = row.value
            if isinstance(data, str):
                data = json.loads(data)
            if not isinstance(data, dict):
                return {}
        except (OSError, ValueError, TypeError):  # pragma: no cover — défensif
            return {}

        result: dict[str, Any] = {}
        for key in (
            "smig",
            "ricf_per_half_part",
            "transport_exempt",
            "its_brackets",
        ):
            if data.get(key) is not None:
                result[key] = data[key]
        if data.get("cnps_salary_rate") is not None:
            result["cnps_ret_sal_rate"] = data["cnps_salary_rate"]
        if data.get("cnps_ceiling_multiple") is not None and data.get("smig"):
            result["cnps_retirement_ceiling"] = (
                float(data["smig"]) * float(data["cnps_ceiling_multiple"])
            )
        if data.get("cnps_employer_rate") is not None:
            # Ancien total 15,45 % = 7,7 + 5 + 0,75 + AT.
            at_rate = float(data["cnps_employer_rate"]) - 7.7 - 5.0 - 0.75
            if 0 <= at_rate <= 5:
                result["cnps_at_rate"] = at_rate
        return result

    async def _next_version(self, company_id: int, code: str) -> int:
        result = await self.session.execute(
            select(func.max(PayrollParameterSet.version)).where(
                PayrollParameterSet.company_id == company_id,
                PayrollParameterSet.code == code,
            )
        )
        return int(result.scalar() or 0) + 1

    async def _create_set(
        self,
        company_id: int,
        values: dict[str, Any],
        *,
        version: int,
        status: str,
        effective_from: date,
        code: str = SEED_CODE,
        name: str = SEED_NAME,
        source: str | None = SEED_SOURCE,
        notes: str | None = None,
    ) -> PayrollParameterSet:
        _validate_values(values)
        if status == "active":
            from sqlalchemy import update

            await self.session.execute(
                update(PayrollParameterSet)
                .where(
                    PayrollParameterSet.company_id == company_id,
                    PayrollParameterSet.status == "active",
                )
                .values(status="archived", effective_to=effective_from - timedelta(days=1))
            )
        parameter_set = PayrollParameterSet(
            company_id=company_id,
            name=name,
            code=code,
            country="CI",
            version=version,
            status=status,
            effective_from=effective_from,
            source=source,
            notes=notes,
            is_default=(status == "active"),
            activated_at=datetime.utcnow() if status == "active" else None,
        )
        self.session.add(parameter_set)
        await self.session.flush()

        parameters: list[PayrollParameter] = []
        for order, (key, value) in enumerate(values.items()):
            payload = _parameter_values(key, value)
            parameter = PayrollParameter(
                company_id=company_id,
                parameter_set_id=parameter_set.id,
                sort_order=order,
                **payload,
            )
            self.session.add(parameter)
            parameters.append(parameter)
        # Alimente la relation en mémoire sans déclencher de lazy load async.
        from sqlalchemy.orm.attributes import set_committed_value

        set_committed_value(parameter_set, "parameters", parameters)
        await self.session.flush()
        return parameter_set

    async def get_active_set(
        self,
        company_id: int,
        as_of: date | None = None,
        *,
        create: bool = True,
    ) -> PayrollParameterSet | None:
        as_of = as_of or date.today()
        stmt = (
            select(PayrollParameterSet)
            .where(
                PayrollParameterSet.company_id == company_id,
                PayrollParameterSet.status == "active",
                PayrollParameterSet.effective_from <= as_of,
                or_(
                    PayrollParameterSet.effective_to.is_(None),
                    PayrollParameterSet.effective_to >= as_of,
                ),
            )
            .order_by(
                PayrollParameterSet.effective_from.desc(),
                PayrollParameterSet.id.desc(),
            )
        )
        result = await self.session.execute(stmt)
        active = result.scalars().first()
        if active is not None:
            return active
        if not create:
            return None

        latest = (
            await self.session.execute(
                select(PayrollParameterSet)
                .where(PayrollParameterSet.company_id == company_id)
                .order_by(PayrollParameterSet.version.desc(), PayrollParameterSet.id.desc())
            )
        ).scalars().first()
        if latest is not None:
            return await self._create_set(
                company_id,
                _set_values(latest),
                version=await self._next_version(company_id, latest.code),
                status="active",
                effective_from=as_of,
                code=latest.code,
                name=latest.name,
                source=latest.source,
                notes=latest.notes,
            )

        if not DEFAULT_PAYROLL_SETTINGS:
            raise ValueError(
                "Aucun jeu de paramètres de paie n'est configuré. "
                "Importez le jeu initial avant de calculer la paie."
            )
        seed_values = dict(DEFAULT_PAYROLL_SETTINGS)
        seed_values.update(await self._legacy_values_for_company(company_id))
        return await self._create_set(
            company_id,
            seed_values,
            version=1,
            status="active",
            effective_from=date(2026, 1, 1),
        )

    async def get_by_id(
        self, parameter_set_id: int, company_id: int | None = None
    ) -> dict[str, Any]:
        parameter_set = await self.session.get(PayrollParameterSet, parameter_set_id)
        if parameter_set is None or (
            company_id is not None and parameter_set.company_id != company_id
        ):
            raise ValueError(f"Jeu de paramètres {parameter_set_id} introuvable")
        return _legacy_values(_set_values(parameter_set), parameter_set)

    async def get(
        self, company_id: int | None = None, as_of: date | None = None
    ) -> dict[str, Any]:
        """Paramètres effectifs du jeu actif à la date demandée."""
        if company_id is None:
            raise ValueError("company_id est obligatoire pour les paramètres de paie")
        parameter_set = await self.get_active_set(company_id, as_of)
        if parameter_set is None:  # pragma: no cover — create=True par défaut
            raise ValueError("Aucun jeu de paramètres de paie actif")
        return _legacy_values(_set_values(parameter_set), parameter_set)


    async def update(
        self,
        values: dict[str, Any],
        company_id: int | None = None,
        *,
        effective_from: date | None = None,
        commit: bool = True,
    ) -> dict[str, Any]:
        """Crée une nouvelle version active à partir des valeurs fournies.

        Les anciennes versions sont archivées, jamais écrasées. Les bulletins
        déjà calculés conservent leur ``parameter_set_id`` d'origine.
        """
        if company_id is None:
            raise ValueError("company_id est obligatoire pour les paramètres de paie")
        current = await self.get_active_set(company_id)
        if current is None:  # pragma: no cover — create=True par défaut
            raise ValueError("Aucun jeu de paramètres de paie actif")

        merged = _set_values(current)
        clean = {k: v for k, v in values.items() if k != "_meta"}
        # Compatibilité avec l'ancien frontend et les anciens tests.
        if "cnps_salary_rate" in clean:
            merged["cnps_ret_sal_rate"] = clean.pop("cnps_salary_rate")
        if "cnps_ceiling_multiple" in clean:
            multiple = float(clean.pop("cnps_ceiling_multiple") or 0)
            merged["cnps_retirement_ceiling"] = float(merged["smig"]) * multiple
        if "cnps_employer_rate" in clean:
            # Ancien champ agrégé : conservé comme paramètre informatif, mais
            # les règles utilisent les quatre taux séparés.
            merged["cnps_employer_rate"] = clean.pop("cnps_employer_rate")

        old_smig = float(merged.get("smig") or 0)
        if "smig" in clean:
            new_smig = float(clean["smig"])
            if "cnps_floor" not in clean:
                merged["cnps_floor"] = new_smig
            if "cnps_other_ceiling" not in clean and old_smig:
                if float(merged.get("cnps_other_ceiling") or 0) == old_smig:
                    merged["cnps_other_ceiling"] = new_smig
            if (
                "cnps_retirement_ceiling" not in clean
                and "cnps_ceiling_multiple" not in clean
                and old_smig
            ):
                merged["cnps_retirement_ceiling"] = (
                    float(merged["cnps_retirement_ceiling"]) / old_smig * new_smig
                )

        merged.update(clean)

        _validate_values(merged)
        new_effective = effective_from or date.today()
        new_set = await self._create_set(
            company_id,
            merged,
            version=await self._next_version(company_id, current.code),
            status="active",
            effective_from=new_effective,
            code=current.code,
            name=current.name,
            source=current.source,
            notes=current.notes,
        )
        current.status = "archived"
        current.effective_to = new_effective - timedelta(days=1)
        if commit:
            await self.session.commit()
        else:
            await self.session.flush()
        return await self.get(company_id, new_effective)

    async def history(self, company_id: int) -> list[dict[str, Any]]:
        result = await self.session.execute(
            select(PayrollParameterSet)
            .where(PayrollParameterSet.company_id == company_id)
            .order_by(PayrollParameterSet.version.desc(), PayrollParameterSet.id.desc())
        )
        return [
            {
                "id": item.id,
                "code": item.code,
                "name": item.name,
                "version": item.version,
                "status": item.status,
                "effective_from": str(item.effective_from),
                "effective_to": str(item.effective_to) if item.effective_to else None,
                "source": item.source,
                "activated_at": (
                    item.activated_at.isoformat() if item.activated_at else None
                ),
            }
            for item in result.scalars().all()
        ]

    @staticmethod
    def context_params(settings: dict[str, Any]) -> dict[str, float]:
        """Variables numériques injectées dans le moteur de calcul."""

        def number(key: str) -> float:
            try:
                value = settings.get(key)
                return float(value) if value is not None else 0.0
            except (TypeError, ValueError):
                return 0.0

        smig = number("smig")
        ret_ceiling = number("cnps_retirement_ceiling") or (
            smig * number("cnps_ceiling_multiple")
        )
        other_ceiling = number("cnps_other_ceiling")
        return {
            # Général
            "SMIG": smig,
            "RICF_HALF": number("ricf_per_half_part"),
            "PARTS_MAX": number("max_tax_parts"),
            "TRANSPORT_EXEMPT": number("transport_exempt"),
            # CNPS — valeurs séparées
            "CNPS_FLOOR": number("cnps_floor") or smig,
            "CNPS_RET_CEILING": ret_ceiling,
            "CNPS_OTHER_CEILING": other_ceiling,
            "CNPS_RET_SAL_RATE": number("cnps_ret_sal_rate"),
            "CNPS_RET_PAT_RATE": number("cnps_ret_pat_rate"),
            "CNPS_PF_RATE": number("cnps_pf_rate"),
            "CNPS_MATERNITY_RATE": number("cnps_maternity_rate"),
            "CNPS_AT_RATE": number("cnps_at_rate"),
            # Alias historiques (anciennes règles / anciens tests)
            "CNPS_CEILING": ret_ceiling,
            "CNPS_SAL_RATE": number("cnps_ret_sal_rate"),
            "CNPS_PAT_RATE": (
                number("cnps_ret_pat_rate")
                + number("cnps_pf_rate")
                + number("cnps_maternity_rate")
                + number("cnps_at_rate")
            ),
            # CMU
            "CMU_RATE_PER_PERSON": number("cmu_rate_per_person"),
            "CMU_EMPLOYER_SHARE": number("cmu_employer_share"),
            "CMU_EMPLOYEE_SHARE": number("cmu_employee_share"),
            "CMU_MAX_CHILDREN": number("cmu_max_children"),
            # Taxes employeur
            "CN_RATE": number("contribution_nationale_rate"),
            "TAP_RATE": number("apprenticeship_tax_rate"),
            "TFP_RATE": number("training_tax_rate"),
            "CE_EXPAT_RATE": number("employer_contribution_expat_rate"),
        }

    @staticmethod
    def _decode(value: str) -> dict[str, Any]:
        try:
            data = json.loads(value or "{}")
            return data if isinstance(data, dict) else {}
        except (ValueError, TypeError):
            return {}
