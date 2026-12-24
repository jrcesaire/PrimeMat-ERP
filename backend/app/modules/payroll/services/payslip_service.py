"""Service de paie — bulletins, lots, moteur de calcul et workflow.

Le calcul (``compute_sheet``) reprend la logique d'``hr.payslip.compute_sheet``
d'OCA/payroll : les règles de la structure sont évaluées séquentiellement par
``sequence``, chaque résultat alimentant les variables des règles suivantes.
La comptabilisation est déléguée à ``PostingService.post_payslip`` (module
comptabilité), de façon **idempotente** (``source_type="payslip"``).
"""
from __future__ import annotations

import logging
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload, selectinload

from app.core.services.sequence_service import SequenceService
from app.modules.payroll.models.contract import PayrollContract
from app.modules.payroll.models.employee import Employee
from app.modules.payroll.models.period import PayrollPeriod, PayrollRun
from app.modules.payroll.models.payslip import (
    Payslip,
    PayslipInput,
    PayslipLine,
    PayslipWorkedDay,
)
from app.modules.payroll.models.structure import PayrollRule
from app.modules.payroll.services.rule_engine import (
    build_context,
    compute_amount,
    rule_applies,
)
from app.modules.payroll.services.settings_service import PayrollSettingsService
from app.shared.enums import ContractState, PayrollRunState, PayslipState
from app.shared.query import apply_sort, count_query

logger = logging.getLogger(__name__)

#: Codes de catégories qui composent le BRUT (gains).
EARNING_CODES = frozenset({"BASE", "PRIME", "GAIN", "GAINS"})
#: Codes de catégories de retenues sur le net (cotisations, impôts).
DEDUCTION_CODES = frozenset({"COTIS", "IMPOT"})
#: Codes de catégories de charges patronales (ajoutées au coût employeur).
PATRONAL_CODES = frozenset({"PATRONAL", "PATRON"})


class PayslipService:
    """Orchestration du traitement de paie."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.sequences = SequenceService(session)

    # ------------------------------------------------------------------ #
    # Consultation
    # ------------------------------------------------------------------ #
    async def employee_names(self, employee_ids: set[int]) -> dict[int, str]:
        """Noms des salariés, en une requête, pour les listes de bulletins."""
        if not employee_ids:
            return {}
        result = await self.session.execute(
            select(Employee.id, Employee.first_name, Employee.last_name).where(
                Employee.id.in_(employee_ids)
            )
        )
        return {
            employee_id: f"{first_name} {last_name}".strip()
            for employee_id, first_name, last_name in result.all()
        }

    async def list_payslips(
        self,
        skip: int = 0,
        limit: int = 100,
        run_id: int | None = None,
        employee_id: int | None = None,
        with_relations: bool = False,
        sort: str | None = None,
        order: str = "desc",
    ) -> list[Payslip]:
        """Bulletins (plus récents d'abord).

        ``with_relations=False`` (défaut) évite de charger lignes, éléments
        variables, jours et tiers : inutile pour une liste (schéma de lecture),
        coûteux sur un lot de plusieurs centaines de bulletins.
        """
        relations = (
            Payslip.lines, Payslip.inputs, Payslip.worked_days,
            Payslip.contract, Payslip.employee, Payslip.structure,
        )
        stmt = select(Payslip).options(
            *(selectinload(r) for r in relations)
            if with_relations
            else (*(noload(r) for r in relations),)
        )
        if with_relations:
            # Une génération de lot dans la même transaction peut avoir laissé
            # une collection ``lines`` chargée avant l'ajout des lignes : on
            # force le rafraîchissement pour l'impression / l'export CSV.
            stmt = stmt.execution_options(populate_existing=True)
        if run_id is not None:
            stmt = stmt.where(Payslip.run_id == run_id)
        if employee_id is not None:
            stmt = stmt.where(Payslip.employee_id == employee_id)
        if sort:
            stmt = apply_sort(
                stmt,
                {
                    "number": Payslip.number,
                    "date_from": Payslip.date_from,
                    "gross": Payslip.gross,
                    "net_wage": Payslip.net_wage,
                    "state": Payslip.state,
                },
                sort,
                order,
            )
        else:
            # Sans tri explicite, on garde « les plus récents d'abord ».
            stmt = stmt.order_by(Payslip.id.desc())
        result = await self.session.execute(stmt.offset(skip).limit(limit))
        return list(result.scalars().all())

    async def count_payslips(
        self, run_id: int | None = None, employee_id: int | None = None
    ) -> int:
        """Nombre total de bulletins (mêmes filtres que `list_payslips`)."""
        stmt = select(Payslip.id)
        if run_id is not None:
            stmt = stmt.where(Payslip.run_id == run_id)
        if employee_id is not None:
            stmt = stmt.where(Payslip.employee_id == employee_id)
        return int(await self.session.scalar(count_query(stmt)) or 0)

    async def get(self, payslip_id: int) -> Payslip | None:
        return await self.session.get(Payslip, payslip_id)

    async def _load_rich(self, payslip_id: int) -> Payslip | None:
        """Charge un bulletin **avec ses relations**.

        Indispensable en async : ``session.get`` ne rejoue pas les chargeurs
        ``selectin`` lorsque l'objet est déjà dans la session (cas d'un bulletin
        tout juste créé) — y accéder ensuite lèverait ``MissingGreenlet``.
        """
        result = await self.session.execute(
            select(Payslip)
            .options(
                selectinload(Payslip.lines),
                selectinload(Payslip.inputs),
                selectinload(Payslip.worked_days),
                selectinload(Payslip.contract),
                selectinload(Payslip.employee),
                selectinload(Payslip.structure),
            )
            .where(Payslip.id == payslip_id)
            # ``populate_existing`` force le rafraîchissement des collections
            # déjà chargées : sans lui, un élément variable ajouté puis un
            # recalcul dans la même session ne seraient pas repris (la
            # collection ``inputs`` resterait celle chargée avant l'ajout).
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------ #
    # Création d'un bulletin / d'un lot
    # ------------------------------------------------------------------ #
    async def create_payslip(
        self,
        contract_id: int,
        date_from: date,
        date_to: date,
        run_id: int | None = None,
        period_id: int | None = None,
        payment_date: date | None = None,
    ) -> Payslip:
        contract = await self.session.get(PayrollContract, contract_id)
        if contract is None:
            raise ValueError(f"Contrat {contract_id} introuvable")
        if contract.state == ContractState.CANCELLED.value:
            raise ValueError("Impossible de payer un contrat annulé")

        number = await self.sequences.next_value(
            "payslip", "PAIE", company_id=contract.company_id
        )
        parameter_set = await PayrollSettingsService(self.session).get_active_set(
            contract.company_id, date_to
        )
        payslip = Payslip(
            run_id=run_id,
            period_id=period_id,
            number=number,
            employee_id=contract.employee_id,
            contract_id=contract.id,
            structure_id=contract.structure_id,
            parameter_set_id=parameter_set.id if parameter_set else None,
            date_from=date_from,
            date_to=date_to,
            payment_date=payment_date,
            state=PayslipState.DRAFT.value,
            company_id=contract.company_id,
        )
        self.session.add(payslip)
        await self.session.flush()
        return payslip

    async def generate_run(self, period_id: int) -> PayrollRun:
        """Génère un lot : un bulletin par contrat actif sur la période.

        Un seul lot est autorisé par période et par entreprise (P-01) : une
        seconde génération créerait des bulletins et des écritures en double.
        """
        from sqlalchemy.exc import IntegrityError

        period = await self.session.get(PayrollPeriod, period_id)
        if period is None:
            raise ValueError(f"Période {period_id} introuvable")

        existing = (
            await self.session.execute(
                select(PayrollRun).where(
                    PayrollRun.period_id == period_id,
                    PayrollRun.state != PayrollRunState.CANCELLED.value,
                )
            )
        ).scalars().first()
        if existing is not None:
            raise ValueError(
                "Un lot de paie existe déjà pour cette période "
                f"({existing.reference}). Supprimez-le ou annulez-le avant de "
                "régénérer."
            )

        reference = await self.sequences.next_value(
            "payroll_run", "LPAIE", company_id=period.company_id
        )
        run = PayrollRun(
            period_id=period_id,
            reference=reference,
            state=PayrollRunState.DRAFT.value,
            company_id=period.company_id,
        )
        self.session.add(run)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            # Course entre deux générations simultanées : la contrainte
            # d'unicité (company_id, period_id) tranche.
            await self.session.rollback()
            raise ValueError(
                "Un lot de paie existe déjà pour cette période."
            ) from exc

        result = await self.session.execute(
            select(PayrollContract).where(
                PayrollContract.company_id == period.company_id,
                PayrollContract.state == ContractState.OPEN.value,
                PayrollContract.date_start <= period.date_end,
                (PayrollContract.date_end.is_(None))
                | (PayrollContract.date_end >= period.date_start),
            )
        )
        contracts = list(result.scalars().all())
        for contract in contracts:
            payslip = await self.create_payslip(
                contract_id=contract.id,
                date_from=period.date_start,
                date_to=period.date_end,
                run_id=run.id,
                period_id=period.id,
                payment_date=period.payment_date,
            )
            await self.compute_sheet(payslip.id, commit=False)

        await self.session.commit()
        await self.session.refresh(run)
        logger.info("Lot %s généré : %d bulletin(s)", run.reference, len(contracts))
        return run

    # ------------------------------------------------------------------ #
    # Éléments variables / jours travaillés
    # ------------------------------------------------------------------ #
    async def add_input(
        self, payslip_id: int, input_code: str, name: str,
        amount: float, quantity: float = 1,
    ) -> PayslipInput:
        payslip = await self.get(payslip_id)
        if payslip is None:
            raise ValueError(f"Bulletin {payslip_id} introuvable")
        if payslip.state not in (PayslipState.DRAFT.value, PayslipState.VERIFY.value):
            raise ValueError("Bulletin non modifiable dans cet état")
        line = PayslipInput(
            payslip_id=payslip_id, input_code=input_code, name=name,
            quantity=quantity, amount=amount, company_id=payslip.company_id,
        )
        self.session.add(line)
        await self.session.commit()
        await self.session.refresh(line)
        return line

    async def add_worked_day(
        self, payslip_id: int, work_entry_type: str, number_of_days: float,
        number_of_hours: float = 0, name: str | None = None,
    ) -> PayslipWorkedDay:
        payslip = await self.get(payslip_id)
        if payslip is None:
            raise ValueError(f"Bulletin {payslip_id} introuvable")
        day = PayslipWorkedDay(
            payslip_id=payslip_id, work_entry_type=work_entry_type, name=name,
            number_of_days=number_of_days, number_of_hours=number_of_hours,
            company_id=payslip.company_id,
        )
        self.session.add(day)
        await self.session.commit()
        await self.session.refresh(day)
        return day


    # ------------------------------------------------------------------ #
    # Moteur de calcul
    # ------------------------------------------------------------------ #
    async def compute_sheet(
        self, payslip_id: int, *, commit: bool = True
    ) -> Payslip:
        """Calcule les lignes du bulletin à partir des règles de la structure.

        ``commit=False`` laisse la transaction ouverte : la génération et la
        validation d'un lot peuvent ainsi être atomiques.
        """
        payslip = await self._load_rich(payslip_id)
        if payslip is None:
            raise ValueError(f"Bulletin {payslip_id} introuvable")
        if payslip.state in (PayslipState.DONE.value, PayslipState.PAID.value):
            raise ValueError("Bulletin validé : recalcul impossible")

        structure_id = payslip.structure_id or getattr(
            payslip.contract, "structure_id", None
        )
        if not structure_id:
            raise ValueError("Aucune structure de paie associée au bulletin")

        # Recalcul -> purge des lignes précédentes
        await self.session.execute(
            delete(PayslipLine).where(PayslipLine.payslip_id == payslip_id)
        )

        rules = list(
            (
                await self.session.execute(
                    select(PayrollRule)
                    .where(
                        PayrollRule.structure_id == structure_id,
                        PayrollRule.is_active.is_(True),
                    )
                    .order_by(PayrollRule.sequence, PayrollRule.id)
                )
            ).scalars().all()
        )

        settings_service = PayrollSettingsService(self.session)
        if payslip.parameter_set_id:
            settings = await settings_service.get_by_id(
                payslip.parameter_set_id, payslip.company_id
            )
        else:
            settings = await settings_service.get(payslip.company_id, payslip.date_to)
        ctx = build_context(
            payslip,
            params=PayrollSettingsService.context_params(settings),
        )
        ctx["BRUT"] = 0.0
        totals = {"earn": 0.0, "deduct": 0.0, "patronal": 0.0}

        for rule in rules:
            if not rule_applies(rule, ctx):
                continue
            amount = compute_amount(rule, ctx)
            code = rule.code
            cat_code = rule.category.code if rule.category else None

            ctx["lines"][code] = amount
            # La ligne est aussi exposée comme variable (ex. ``ITS_BRUT``),
            # pour être lue par les conditions/formules des règles suivantes.
            ctx[code] = amount
            if cat_code:
                ctx["categories"][cat_code] = (
                    ctx["categories"].get(cat_code, 0.0) + amount
                )
            if cat_code in EARNING_CODES:
                ctx["BRUT"] = ctx["BRUT"] + amount
                # Assiettes séparées : pour l'instant identiques au brut tant
                # que les drapeaux fiscaux/sociaux des lignes ne sont pas saisis.
                ctx["BRUT_PAYE"] = ctx["BRUT"]
                ctx["BRUT_IMPOSABLE"] = ctx["BRUT"]
                ctx["BRUT_SOCIAL"] = ctx["BRUT"]
                totals["earn"] += amount
            elif cat_code in DEDUCTION_CODES:
                totals["deduct"] += amount
            elif cat_code in PATRONAL_CODES:
                totals["patronal"] += amount

            self.session.add(
                PayslipLine(
                    payslip_id=payslip.id,
                    rule_id=rule.id,
                    category_id=rule.category_id,
                    code=code,
                    name=rule.name,
                    category_code=cat_code,
                    sequence=rule.sequence,
                    quantity=1,
                    rate=amount,
                    amount=amount,
                    total=amount,
                    account_debit=rule.account_debit,
                    account_credit=rule.account_credit,
                    company_id=payslip.company_id,
                )
            )

        payslip.gross = round(totals["earn"], 2)
        payslip.total_deductions = round(totals["deduct"], 2)
        payslip.net_wage = round(totals["earn"] - totals["deduct"], 2)
        payslip.employer_cost = round(totals["earn"] + totals["patronal"], 2)
        payslip.state = PayslipState.VERIFY.value

        if commit:
            await self.session.commit()
            await self.session.refresh(payslip)
        else:
            await self.session.flush()
        logger.info(
            "Bulletin %s calculé : brut=%.2f net=%.2f",
            payslip.number, float(payslip.gross), float(payslip.net_wage),
        )
        return payslip


    # ------------------------------------------------------------------ #
    # Workflow
    # ------------------------------------------------------------------ #
    async def validate(
        self,
        payslip_id: int,
        user_id: int | None = None,
        *,
        commit: bool = True,
    ) -> Payslip:
        """Valide un bulletin (verify → done) et le comptabilise.

        ``commit=False`` est utilisé par ``validate_run`` : les écritures et
        les audits de tous les bulletins sont alors validés dans une seule
        transaction.
        """
        payslip = await self._load_rich(payslip_id)
        if payslip is None:
            raise ValueError(f"Bulletin {payslip_id} introuvable")
        if payslip.state not in (PayslipState.DRAFT.value, PayslipState.VERIFY.value):
            raise ValueError(f"Bulletin non validable (état : {payslip.state})")

        if not payslip.lines:
            await self.compute_sheet(payslip_id, commit=False)
            payslip = await self._load_rich(payslip_id)
            if payslip is None:  # pragma: no cover — défensif
                raise ValueError(f"Bulletin {payslip_id} introuvable après calcul")

        payslip.state = PayslipState.DONE.value
        await self.session.flush()

        # Comptabilisation dans la même transaction : un échec laisse le
        # bulletin en « verify », visible et rejouable (C-05).
        from app.modules.accounting.services.posting_service import PostingService

        try:
            entry, created = await PostingService(self.session).post_payslip(payslip)
        except Exception:
            await self.session.rollback()
            raise
        if created and entry is not None:
            payslip.entry_id = entry.id

        from app.core.services.audit_service import AuditService

        await AuditService(self.session).log(
            "payslip.validated", "payslip", payslip.id,
            company_id=payslip.company_id, user_id=user_id,
            new_values={"state": payslip.state, "net_wage": float(payslip.net_wage)},
        )

        if commit:
            await self.session.commit()
            await self.session.refresh(payslip)
        else:
            await self.session.flush()
        return payslip

    async def validate_run(
        self, run_id: int, user_id: int | None = None
    ) -> PayrollRun:
        """Valide tous les bulletins d'un lot dans **une seule transaction**.

        Aucune écriture n'est visible si un bulletin échoue : le lot reste
        rejouable et les bulletins restent en ``verify``/``draft``.
        """
        run = await self.session.get(PayrollRun, run_id)
        if run is None:
            raise ValueError(f"Lot {run_id} introuvable")
        if run.state in (
            PayrollRunState.PAID.value,
            PayrollRunState.CANCELLED.value,
        ):
            raise ValueError(
                "Un lot payé ou annulé ne peut pas être revalidé "
                f"(état actuel : {run.state})."
            )
        payslips = await self.list_payslips(run_id=run_id, limit=10_000)
        try:
            for payslip in payslips:
                if payslip.state in (
                    PayslipState.DRAFT.value,
                    PayslipState.VERIFY.value,
                ):
                    await self.validate(
                        payslip.id, user_id=user_id, commit=False
                    )
            run.state = PayrollRunState.VALIDATED.value
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        await self.session.refresh(run)
        return run


    async def pay(
        self,
        run_id: int,
        user_id: int | None = None,
        *,
        payment_date: date | None = None,
        treasury: str = "bank",
    ) -> PayrollRun:
        """Marque un lot validé comme payé et comptabilise le décaissement.

        Écriture : D 422 (net à payer) / C 521 ou 571 (trésorerie). Le statut
        « payé » n'est validé qu'avec l'écriture (C-02/C-05).
        """
        run = await self.session.get(PayrollRun, run_id)
        if run is None:
            raise ValueError(f"Lot {run_id} introuvable")
        if run.state != PayrollRunState.VALIDATED.value:
            raise ValueError("Le lot doit être validé avant d'être payé")
        payslips = await self.list_payslips(run_id=run_id, limit=10_000)
        for payslip in payslips:
            payslip.state = PayslipState.PAID.value
        run.state = PayrollRunState.PAID.value
        await self.session.flush()

        from app.modules.accounting.services.posting_service import PostingService

        try:
            entry, _created = await PostingService(self.session).post_payroll_payment(
                run,
                payment_date=payment_date,
                treasury=treasury,
            )
            if entry is not None:
                run.entry_id = entry.id
        except Exception:
            await self.session.rollback()
            raise

        await self.session.commit()
        await self.session.refresh(run)

        from app.core.services.audit_service import AuditService

        await AuditService(self.session).log(
            "payroll_run.paid", "payroll_run", run.id,
            company_id=run.company_id, user_id=user_id,
            new_values={"state": run.state, "total_net": run.total_net},
        )
        return run

    async def back_to_draft(
        self, payslip_id: int, user_id: int | None = None
    ) -> Payslip:
        """Remet un bulletin en brouillon et annule son écriture en négatif."""
        payslip = await self.get(payslip_id)
        if payslip is None:
            raise ValueError(f"Bulletin {payslip_id} introuvable")
        if payslip.state == PayslipState.PAID.value:
            raise ValueError("Un bulletin payé ne peut pas être remis en brouillon")

        from app.modules.accounting.services.posting_service import PostingService

        await PostingService(self.session).reverse_source(
            payslip.company_id, "payslip", payslip.id
        )
        payslip.entry_id = None

        payslip.state = PayslipState.DRAFT.value
        await self.session.commit()
        await self.session.refresh(payslip)
        return payslip


__all__ = ["PayslipService"]

