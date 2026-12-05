"""
Service des indicateurs de la console d'administration.

Un seul principe : **le serveur calcule, l'écran affiche**. Chaque indicateur
est produit par une requête d'agrégation (jamais en chargeant des lignes pour
les compter en Python), et il porte sa base de comparaison.

Périmètre : un superutilisateur voit toutes les entreprises ; tout autre compte
est borné à son entreprise. Les filtres sont explicites ici, en plus du filtre
tenant du listener ORM, pour que le service reste juste même appelé hors
requête HTTP (tâches, tests).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.agency_membership import UserAgency
from app.core.models.audit_log import AuditLog
from app.core.models.company import Agency
from app.core.models.role import Role
from app.core.models.user import User, UserRole
from app.core.schemas.admin import (
    AdminAccounts,
    AdminActivityItem,
    AdminAttentionItem,
    AdminAuditItem,
    AdminEstablishments,
    AdminOverview,
    AdminProducts,
    AdminRoles,
    AdminSessions,
)

#: Action journalisée lors d'une révocation d'accès (phase 3).
REVOKE_ACTION = "user.revoke"


class AdminOverviewService:
    """Agrégats de la console d'administration."""

    def __init__(self, session: AsyncSession, requester: User):
        self.session = session
        self.requester = requester

    # ------------------------------------------------------------------ #
    # Périmètre
    # ------------------------------------------------------------------ #
    @property
    def company_id(self) -> int | None:
        """Entreprise administrée ; ``None`` pour un superutilisateur."""
        return None if self.requester.is_superuser else self.requester.company_id

    def _scope(self, column):  # noqa: ANN001, ANN201
        cid = self.company_id
        return [] if cid is None else [column == cid]

    async def _scalar_counts(self, stmt) -> tuple[int, ...]:  # noqa: ANN001
        row = (await self.session.execute(stmt)).first()
        if row is None:
            return ()
        return tuple(int(value or 0) for value in row)

    # ------------------------------------------------------------------ #
    # Comptes
    # ------------------------------------------------------------------ #
    async def _accounts(self, now: datetime) -> AdminAccounts:
        cutoff = now - timedelta(days=30)
        previous = cutoff - timedelta(days=30)

        without_role = ~User.id.in_(select(UserRole.user_id))

        stmt = (
            select(
                func.count(),
                func.sum(case((User.is_active.is_(True), 1), else_=0)),
                func.sum(case((User.last_login_at.is_(None), 1), else_=0)),
                func.sum(case((without_role, 1), else_=0)),
                func.sum(case((User.created_at >= cutoff, 1), else_=0)),
                func.sum(
                    case(
                        (
                            and_(
                                User.created_at >= previous,
                                User.created_at < cutoff,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
            )
            .select_from(User)
            .where(*self._scope(User.company_id))
        )
        total, active, never_connected, no_role, created_30, created_prev = (
            await self._scalar_counts(stmt)
        )
        return AdminAccounts(
            total=total,
            active=active,
            suspended=max(total - active, 0),
            without_role=no_role,
            never_connected=never_connected,
            created_last_30_days=created_30,
            created_previous_30_days=created_prev,
        )

    # ------------------------------------------------------------------ #
    # Établissements
    # ------------------------------------------------------------------ #
    async def _establishments(self) -> AdminEstablishments:
        # Un établissement « peuplé » l'est soit par la table d'affectations,
        # soit par l'établissement principal historique (``users.agency_id``).
        linked = select(UserAgency.agency_id)
        primary = select(User.agency_id).where(User.agency_id.is_not(None))
        has_user = or_(Agency.id.in_(linked), Agency.id.in_(primary))

        stmt = (
            select(
                func.count(),
                func.sum(
                    case(
                        (
                            and_(
                                Agency.is_active.is_(True),
                                Agency.is_archived.is_(False),
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                func.sum(case((Agency.is_archived.is_(True), 1), else_=0)),
                func.sum(case((~has_user, 1), else_=0)),
            )
            .select_from(Agency)
            .where(*self._scope(Agency.company_id))
        )
        total, active, archived, without_user = await self._scalar_counts(stmt)
        return AdminEstablishments(
            total=total,
            active=active,
            archived=archived,
            without_user=without_user,
        )

    # ------------------------------------------------------------------ #
    # Rôles
    # ------------------------------------------------------------------ #
    async def _roles(self) -> AdminRoles:
        stmt = (
            select(
                func.count(),
                func.sum(case((Role.is_system.is_(False), 1), else_=0)),
                func.sum(case((Role.id.in_(select(UserRole.role_id)), 1), else_=0)),
            )
            .select_from(Role)
            .where(*self._scope(Role.company_id))
        )
        total, custom, in_use = await self._scalar_counts(stmt)
        return AdminRoles(total=total, custom=custom, in_use=in_use)

    # ------------------------------------------------------------------ #
    # Révocations
    # ------------------------------------------------------------------ #
    async def _sessions(self, now: datetime) -> AdminSessions:
        cutoff = now - timedelta(days=7)
        previous = cutoff - timedelta(days=7)

        stmt = (
            select(
                func.sum(case((AuditLog.created_at >= cutoff, 1), else_=0)),
                func.sum(
                    case(
                        (
                            and_(
                                AuditLog.created_at >= previous,
                                AuditLog.created_at < cutoff,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
            )
            .select_from(AuditLog)
            .where(AuditLog.action == REVOKE_ACTION, *self._scope(AuditLog.company_id))
        )
        revoked, revoked_previous = await self._scalar_counts(stmt)
        return AdminSessions(
            revoked_last_7_days=revoked, revoked_previous_7_days=revoked_previous
        )

    # ------------------------------------------------------------------ #
    # Anomalies actionnables
    # ------------------------------------------------------------------ #
    @staticmethod
    def _attention(
        accounts: AdminAccounts,
        establishments: AdminEstablishments,
        products: AdminProducts | None = None,
    ) -> list[AdminAttentionItem]:
        """Trois anomalies maximum : au-delà, plus rien n'est lu.

        L'ordre est celui de l'actionnabilité immédiate : un compte sans rôle ne
        peut rien faire, un site sans compte est mort, un produit retiré se
        décide en un clic. « Jamais connecté » vient en dernier (information).
        """
        items: list[AdminAttentionItem] = []

        if accounts.without_role:
            items.append(
                AdminAttentionItem(
                    key="users_without_role",
                    label="Comptes sans rôle",
                    count=accounts.without_role,
                    href="/console/utilisateurs?sans_role=1",
                    severity="warning",
                )
            )
        if establishments.without_user:
            items.append(
                AdminAttentionItem(
                    key="agencies_without_user",
                    label="Établissements sans compte",
                    count=establishments.without_user,
                    href="/console/etablissements?sans_utilisateur=1",
                    severity="warning",
                )
            )
        if products is not None and products.agencies_affected:
            items.append(
                AdminAttentionItem(
                    key="products_disabled",
                    label="Produits retirés d'un site",
                    count=products.disabled,
                    href="/console/catalogue?statut=disabled",
                    severity="warning",
                )
            )
        if accounts.never_connected:
            items.append(
                AdminAttentionItem(
                    key="users_never_connected",
                    label="Comptes jamais connectés",
                    count=accounts.never_connected,
                    href="/console/utilisateurs?jamais_connecte=1",
                    severity="info",
                )
            )
        return items[:3]

    # ------------------------------------------------------------------ #
    # Entrées publiques
    # ------------------------------------------------------------------ #
    async def overview(self, products: AdminProducts | None = None) -> AdminOverview:
        """Charge utile complète de l'accueil.

        ``products`` est fourni par l'appelant (l'API, qui interroge le module
        catalogue) : le service Core met en forme et plafonne les anomalies, il
        n'a pas à connaître les tables des modules.
        """
        now = datetime.utcnow()
        accounts = await self._accounts(now)
        establishments = await self._establishments()

        return AdminOverview(
            generated_at=now,
            scope_company_id=self.company_id,
            accounts=accounts,
            establishments=establishments,
            roles=await self._roles(),
            sessions=await self._sessions(now),
            products=products,
            attention=self._attention(accounts, establishments, products),
        )

    async def activity(self, limit: int = 20) -> list[AdminActivityItem]:
        """Dernières actions d'administration, de la plus récente à la plus ancienne."""
        items, _ = await self.audit(page=1, page_size=limit)
        return items

    # ------------------------------------------------------------------ #
    # Journal filtrable (phase 7)
    # ------------------------------------------------------------------ #
    def _audit_conditions(
        self,
        *,
        action: str | None = None,
        actor: str | None = None,
        entity_type: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list:  # noqa: ANN401
        conditions = []
        cid = self.company_id
        if cid is not None:
            conditions.append(AuditLog.company_id == cid)

        if action:
            conditions.append(AuditLog.action == action)
        if entity_type:
            conditions.append(AuditLog.entity_type == entity_type)
        if date_from is not None:
            conditions.append(AuditLog.created_at >= date_from)
        if date_to is not None:
            # Borne **exclusive** : l'appelant passe le lendemain à minuit, ce
            # qui rend la période inclusive sans perdre les secondes.
            conditions.append(AuditLog.created_at < date_to)
        if actor:
            needle = actor.strip()
            if needle.isdigit():
                conditions.append(AuditLog.user_id == int(needle))
            elif needle:
                conditions.append(User.email.ilike(f"%{needle}%"))
        return conditions

    async def audit(
        self,
        *,
        action: str | None = None,
        actor: str | None = None,
        entity_type: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[AdminAuditItem], int]:
        """Page du journal + total **du filtre** (le compte guide la pagination)."""
        conditions = self._audit_conditions(
            action=action,
            actor=actor,
            entity_type=entity_type,
            date_from=date_from,
            date_to=date_to,
        )

        total = int(
            await self.session.scalar(
                select(func.count())
                .select_from(AuditLog)
                .outerjoin(User, User.id == AuditLog.user_id)
                .where(*conditions)
            )
            or 0
        )

        stmt = (
            select(AuditLog, User.email)
            .outerjoin(User, User.id == AuditLog.user_id)
            .where(*conditions)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .offset(max(page - 1, 0) * page_size)
            .limit(page_size)
        )
        rows = (await self.session.execute(stmt)).all()

        return (
            [
                AdminAuditItem(
                    id=entry.id,
                    created_at=entry.created_at,
                    action=entry.action,
                    entity_type=entry.entity_type,
                    entity_id=entry.entity_id,
                    user_id=entry.user_id,
                    user_email=email,
                    ip_address=entry.ip_address,
                )
                for entry, email in rows
            ],
            total,
        )

    async def audit_actions(self) -> list[tuple[str, int]]:
        """Actions réellement présentes, avec leur volume.

        Alimente le filtre de l'écran : une liste écrite à la main finirait par
        proposer des actions qui n'existent plus et par en oublier de nouvelles.
        """
        cid = self.company_id
        scope = [] if cid is None else [AuditLog.company_id == cid]

        rows = (
            await self.session.execute(
                select(AuditLog.action, func.count())
                .where(*scope)
                .group_by(AuditLog.action)
                .order_by(func.count().desc(), AuditLog.action)
            )
        ).all()
        return [(action, int(count)) for action, count in rows]


