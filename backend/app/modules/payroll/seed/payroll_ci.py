"""Structure de paie par défaut (règles) — Côte d'Ivoire.

Les règles ne contiennent aucune valeur métier : elles référencent les codes du
jeu de paramètres actif (SMIG, taux CNPS par branche, CMU, ITS, taxes). Le seed
ne fait que créer la structure et les règles ; les valeurs sont importées dans
``payroll_parameter_sets`` depuis ``resources/payroll/ci_2026.json``.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.payroll.models.contribution import ContributionRegister
from app.modules.payroll.models.structure import (
    PayrollRule,
    PayrollRuleCategory,
    PayrollStructure,
)

STRUCTURE_CODE = "PAIE_CI"
STRUCTURE_NAME = "Paie Côte d'Ivoire"

CATEGORIES: tuple[tuple[str, str, int], ...] = (
    ("BASE", "Salaire de base", 10),
    ("PRIME", "Primes et gains", 20),
    ("COTIS", "Cotisations sociales salariales", 30),
    ("IMPOT", "Impôt sur salaires (ITS)", 40),
    ("PATRONAL", "Charges patronales", 50),
    ("NET", "Net à payer (informatif)", 90),
)

#: Les taux et barèmes sont stockés en base (jeu actif) ; le seed ne fait que
#: créer la structure et les règles qui les référencent.
from app.modules.payroll.services.settings_service import (
    ITS_2026_BRACKETS,
    PayrollSettingsService,
)


def rule_specs(settings: dict) -> tuple[dict, ...]:
    """Règles de paie dérivées des paramètres actifs.

    Les formules ne contiennent **aucun taux** : elles référencent les codes du
    jeu de paramètres (``CNPS_RET_SAL_RATE``, ``CMU_RATE_PER_PERSON``…). Modifier
    une valeur ne demande donc aucun changement de code.
    """
    brackets = settings.get("its_brackets") or ITS_2026_BRACKETS
    accounts = settings.get("accounts") or {}

    def account(key: str) -> str | None:
        value = accounts.get(key) if isinstance(accounts, dict) else None
        return str(value) if value else None

    return (
        dict(code="SALAIRE_BASE", name="Salaire de base", category="BASE",
             sequence=10, amount_type="formula", formula="SALAIRE_BASE"),
        dict(code="PRIMES",
             name="Primes et indemnités imposables (éléments variables)",
             category="PRIME", sequence=20, amount_type="formula",
             formula="INPUTS_TOTAL"),
        dict(code="CNPS_SAL", name="CNPS salarié — retraite (plafonnée)",
             category="COTIS", sequence=30, amount_type="formula",
             formula=(
                 "min(max(BRUT_SOCIAL, CNPS_FLOOR), CNPS_RET_CEILING) "
                 "* CNPS_RET_SAL_RATE / 100"
             ),
             register="CNPS", credit_account=account("social_retirement")),
        dict(code="CMU_SAL", name="CMU — part salariale",
             category="COTIS", sequence=35, amount_type="formula",
             formula=(
                 "CMU_EMPLOYEE_SHARE * (CMU_ADULTES + min(CMU_ENFANTS, CMU_MAX_CHILDREN)) "
                 "+ CMU_RATE_PER_PERSON * max(0, CMU_ENFANTS - CMU_MAX_CHILDREN)"
             ),
             register="CMU", credit_account=account("cmu")),
        dict(code="ITS_BRUT", name="Impôt sur salaires (ITS) — barème",
             category="IMPOT", sequence=40, amount_type="scale",
             percentage_of="BRUT_IMPOSABLE", condition="BRUT_IMPOSABLE > 0",
             scale_brackets=brackets, credit_account=account("its")),
        dict(code="RICF", name="Réduction d'impôt pour charges de famille (RICF)",
             category="IMPOT", sequence=45, amount_type="formula",
             formula="-min(ITS_BRUT, max(0, PARTS - 1) * 2 * RICF_HALF)",
             condition="ITS_BRUT > 0", credit_account=account("its")),
        dict(code="CNPS_PAT", name="CNPS patronal — retraite",
             category="PATRONAL", sequence=50, amount_type="formula",
             formula=(
                 "min(max(BRUT_SOCIAL, CNPS_FLOOR), CNPS_RET_CEILING) "
                 "* CNPS_RET_PAT_RATE / 100"
             ),
             register="CNPS", credit_account=account("social_retirement")),
        dict(code="CNPS_PF_PAT", name="CNPS patronal — prestations familiales",
             category="PATRONAL", sequence=51, amount_type="formula",
             formula=(
                 "min(max(BRUT_SOCIAL, CNPS_FLOOR), CNPS_OTHER_CEILING) "
                 "* CNPS_PF_RATE / 100"
             ),
             register="CNPS", credit_account=account("social_family")),
        dict(code="CNPS_MAT_PAT", name="CNPS patronal — assurance maternité",
             category="PATRONAL", sequence=52, amount_type="formula",
             formula=(
                 "min(max(BRUT_SOCIAL, CNPS_FLOOR), CNPS_OTHER_CEILING) "
                 "* CNPS_MATERNITY_RATE / 100"
             ),
             register="CNPS", credit_account=account("social_maternity")),
        dict(code="CNPS_AT_PAT", name="CNPS patronal — accidents du travail",
             category="PATRONAL", sequence=53, amount_type="formula",
             formula=(
                 "min(max(BRUT_SOCIAL, CNPS_FLOOR), CNPS_OTHER_CEILING) "
                 "* CNPS_AT_RATE / 100"
             ),
             register="CNPS", credit_account=account("social_at")),
        dict(code="CMU_PAT", name="CMU — part employeur",
             category="PATRONAL", sequence=55, amount_type="formula",
             formula=(
                 "CMU_EMPLOYER_SHARE * (CMU_ADULTES + min(CMU_ENFANTS, CMU_MAX_CHILDREN))"
             ),
             register="CMU", credit_account=account("cmu")),
        dict(code="CN_PAT", name="Contribution nationale (1,2 %)",
             category="PATRONAL", sequence=60, amount_type="formula",
             formula="BRUT_IMPOSABLE * CN_RATE / 100",
             credit_account=account("contribution_nationale")),
        dict(code="TAP_PAT", name="Taxe d'apprentissage (0,4 %)",
             category="PATRONAL", sequence=61, amount_type="formula",
             formula="BRUT_IMPOSABLE * TAP_RATE / 100",
             credit_account=account("fdfp")),
        dict(code="TFP_PAT", name="Taxe formation professionnelle continue (1,2 %)",
             category="PATRONAL", sequence=62, amount_type="formula",
             formula="BRUT_IMPOSABLE * TFP_RATE / 100",
             credit_account=account("fdfp")),
        dict(code="CE_EXPAT_PAT", name="Contribution employeur — personnel expatrié",
             category="PATRONAL", sequence=65, amount_type="formula",
             formula="BRUT_IMPOSABLE * CE_EXPAT_RATE / 100",
             condition="IS_EXPATRIATE > 0",
             credit_account=account("ce_expatriate")),
    )


async def build_default_structure(
    session: AsyncSession, company_id: int, settings: dict | None = None
) -> dict[str, int]:
    """Crée/actualise structure, catégories, organisme et règles de paie.

    Idempotent : une règle existante (même ``code``) est **mise à jour** à
    partir des paramètres courants — c'est ce qui applique un nouveau barème
    d'ITS ou un nouveau taux CNPS sans recréer la structure.
    """
    settings = settings or await PayrollSettingsService(session).get(company_id)
    created = {"categories": 0, "registers": 0, "rules": 0, "rules_updated": 0}

    structure = (
        await session.execute(
            select(PayrollStructure).where(
                PayrollStructure.company_id == company_id,
                PayrollStructure.code == STRUCTURE_CODE,
            )
        )
    ).scalars().first()
    if structure is None:
        structure = PayrollStructure(
            name=STRUCTURE_NAME, code=STRUCTURE_CODE, country="CI",
            is_default=True, company_id=company_id,
        )
        session.add(structure)
        await session.flush()

    # Catégories
    cat_map: dict[str, PayrollRuleCategory] = {
        c.code: c
        for c in (
            await session.execute(
                select(PayrollRuleCategory).where(
                    PayrollRuleCategory.structure_id == structure.id
                )
            )
        ).scalars().all()
    }
    for code, name, sequence in CATEGORIES:
        if code in cat_map:
            continue
        category = PayrollRuleCategory(
            structure_id=structure.id, name=name, code=code,
            sequence=sequence, company_id=company_id,
        )
        session.add(category)
        await session.flush()
        cat_map[code] = category
        created["categories"] += 1

    # Organismes de cotisation
    reg_map: dict[str, ContributionRegister] = {
        r.code: r
        for r in (
            await session.execute(
                select(ContributionRegister).where(
                    ContributionRegister.company_id == company_id
                )
            )
        ).scalars().all()
    }
    if "CNPS" not in reg_map:
        account_code = (
            (settings.get("accounts") or {}).get("social_retirement")
            if isinstance(settings.get("accounts"), dict)
            else None
        )
        register = ContributionRegister(
            name="Caisse Nationale de Prévoyance Sociale",
            code="CNPS", account_code=account_code, company_id=company_id,
        )
        session.add(register)
        await session.flush()
        reg_map["CNPS"] = register
        created["registers"] += 1
    if "CMU" not in reg_map:
        account_code = (
            (settings.get("accounts") or {}).get("cmu")
            if isinstance(settings.get("accounts"), dict)
            else None
        )
        register = ContributionRegister(
            name="Couverture Maladie Universelle (CNAM)",
            code="CMU", account_code=account_code, company_id=company_id,
        )
        session.add(register)
        await session.flush()
        reg_map["CMU"] = register
        created["registers"] += 1

    # Règles — upsert (création ou mise à jour depuis les paramètres)
    existing_rules = {
        r.code: r
        for r in (
            await session.execute(
                select(PayrollRule).where(PayrollRule.structure_id == structure.id)
            )
        ).scalars().all()
    }
    for spec in rule_specs(settings):
        register = reg_map.get(spec.get("register")) if spec.get("register") else None
        values = dict(
            category_id=cat_map[spec["category"]].id,
            contribution_register_id=register.id if register else None,
            name=spec["name"],
            sequence=spec["sequence"],
            amount_type=spec["amount_type"],
            amount_fixed=spec.get("fixed", 0),
            percentage_of=spec.get("percentage_of"),
            percentage=spec.get("percentage", 0),
            formula=spec.get("formula"),
            scale_brackets=spec.get("scale_brackets"),
            condition=spec.get("condition"),
            account_credit=spec.get("credit_account"),
        )
        rule = existing_rules.get(spec["code"])
        if rule is None:
            session.add(
                PayrollRule(
                    structure_id=structure.id,
                    code=spec["code"],
                    is_active=True,
                    company_id=company_id,
                    **values,
                )
            )
            created["rules"] += 1
        else:
            for field, value in values.items():
                setattr(rule, field, value)
            created["rules_updated"] += 1

    await session.flush()
    return created


async def seed_payroll_ci(session: AsyncSession, company_id: int) -> dict[str, int]:
    """Peuplement initial (défauts) de la structure de paie d'une entreprise."""
    return await build_default_structure(session, company_id)
