"""
Configuration de la base de données.

Fournit :
- ``engine``      — moteur asynchrone SQLAlchemy 2
- ``AsyncSession`` — session asynchrone injectable
- ``Base``        — classe de base déclarative partagée
- ``TenantMixin`` — colonnes multi-entreprise + audit
- ``init_db``     — création des tables (dev / tests)
- ``close_db``    — fermeture du moteur
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, AsyncIterator

from sqlalchemy import ForeignKey, Integer, and_, or_
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_engine_from_config,
    async_sessionmaker,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    MappedColumn,
    declared_attr,
    with_loader_criteria,
)
from sqlalchemy import event
from sqlalchemy.sql import visitors

from app.core.config import settings
from app.core.tenant import (
    AGENCY_EXCLUDED_MODELS,
    INCLUDE_ALL_AGENCIES,
    INCLUDE_ALL_TENANTS,
    TENANT_EXCLUDED_MODELS,
    get_current_agency,
    get_current_company,
)


# ------------------------------------------------------------------ #
# Helpers
# ------------------------------------------------------------------ #
def _camel_to_snake(name: str) -> str:
    s1 = re.sub("(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub("([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _pluralize(snake: str) -> str:
    if snake.endswith("y"):
        return snake[:-1] + "ies"
    if not snake.endswith("s"):
        return snake + "s"
    return snake


# ------------------------------------------------------------------ #
# Declarative base
# ------------------------------------------------------------------ #
class Base(DeclarativeBase):
    """Classe de base — génère __tablename__ en snake_case pluriel."""

    @declared_attr  # type: ignore[misc]
    def __tablename__(cls) -> str:  # noqa: N805
        snake = _camel_to_snake(cls.__name__)
        return _pluralize(snake)


# ------------------------------------------------------------------ #
# TenantMixin — colonnes communes multi-entreprise + audit
# ------------------------------------------------------------------ #
class TenantMixin:
    """
    Mixin ajoutant les colonnes communes à tous les modèles métier.

    - id          — clé primaire auto-incrémentée
    - company_id  — isolation multi-entreprise
    - created_at / updated_at  — audit temporel
    - created_by / updated_by  — traçabilité utilisateur (optionnel)
    """

    __allow_unmapped__ = True

    id: Mapped[int] = MappedColumn(Integer, primary_key=True, autoincrement=True)

    @declared_attr  # type: ignore[misc]
    def company_id(cls) -> Mapped[int]:
        return MappedColumn(
            Integer,
            ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )

    @declared_attr  # type: ignore[misc]
    def created_at(cls) -> Mapped[datetime]:
        return MappedColumn(default=datetime.utcnow, nullable=False)

    @declared_attr  # type: ignore[misc]
    def updated_at(cls) -> Mapped[datetime]:
        return MappedColumn(
            default=datetime.utcnow,
            onupdate=datetime.utcnow,
            nullable=False,
        )

    @declared_attr  # type: ignore[misc]
    def created_by(cls) -> Mapped[int | None]:
        return MappedColumn(
            Integer,
            ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        )

    @declared_attr  # type: ignore[misc]
    def updated_by(cls) -> Mapped[int | None]:
        return MappedColumn(
            Integer,
            ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        )


# ------------------------------------------------------------------ #
# AgencyMixin — second axe d'isolation (établissement)
# ------------------------------------------------------------------ #
class AgencyMixin:
    """
    Mixin ajoutant l'axe d'isolation « établissement ».

    ``agency_id`` est **nullable** : une ligne sans établissement appartient au
    socle hérité de l'entreprise (visible de tous ses établissements). Cette
    tolérance garantit la compatibilité des données historiques et permet aux
    tables de référence partagées (tiers, catalogue) de rester au niveau
    entreprise.

    Le filtrage est appliqué automatiquement par ``_apply_tenant_filter`` et
    l'estampillage à la création par ``_stamp_agency_on_flush``.
    """

    __allow_unmapped__ = True

    @declared_attr  # type: ignore[misc]
    def agency_id(cls) -> Mapped[int | None]:
        return MappedColumn(
            Integer,
            ForeignKey("agencies.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        )


# ------------------------------------------------------------------ #
# Engine & session
# ------------------------------------------------------------------ #
engine = async_engine_from_config(
    {"sqlalchemy.url": str(settings.database_url)},
    pool_size=20,
    max_overflow=30,
    pool_pre_ping=True,
    pool_recycle=3600,
    echo=settings.debug,
    # Les valeurs (mots de passe, clés, données clients) restent hors des journaux.
    hide_parameters=True,
    future=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


# ------------------------------------------------------------------ #
# Isolation multi-tenant automatique
# ------------------------------------------------------------------ #
@event.listens_for(AsyncSession.sync_session_class, "do_orm_execute")
def _apply_tenant_filter(orm_exec_state):  # noqa: ANN001
    """
    Ajoute automatiquement les filtres d'isolation à toute requête SELECT ORM.

    - ``WHERE company_id = ?`` sur tous les modèles multi-entreprise ;
    - ``WHERE (agency_id IS NULL OR agency_id = ?)`` sur les modèles portant
      l'axe établissement, lorsqu'un établissement est actif.

    - Superadmin / tâches système / login : contexte ``None`` → pas de filtre.
    - Les chargements de colonnes/relations (selectinload, lazy) ne sont pas
      refiltrés : ils dérivent d'objets parents déjà filtrés.
    - Opt-out ponctuel : ``.execution_options(include_all_tenants=True)`` ou
      ``.execution_options(include_all_agencies=True)``.
    """
    if not orm_exec_state.is_select:
        return
    if orm_exec_state.is_column_load or orm_exec_state.is_relationship_load:
        return

    company_id = get_current_company()
    agency_id = get_current_agency()
    options = orm_exec_state.execution_options
    if options.get(INCLUDE_ALL_TENANTS):
        company_id = None
    if options.get(INCLUDE_ALL_AGENCIES):
        agency_id = None
    if company_id is None and agency_id is None:
        return

    company_clauses = []
    agency_clauses = []
    seen: set[type] = set()
    for mapper in orm_exec_state.all_mappers:
        cls = mapper.class_
        if cls in seen:
            continue
        seen.add(cls)
        if cls.__name__ in TENANT_EXCLUDED_MODELS:
            continue
        table = cls.__table__
        if company_id is not None and "company_id" in table.columns:
            company_clauses.append(table.c.company_id == company_id)
        if (
            agency_id is not None
            and "agency_id" in table.columns
            and cls.__name__ not in AGENCY_EXCLUDED_MODELS
        ):
            # ``agency_id IS NULL`` = socle hérité de l'entreprise, partagé
            # par tous ses établissements.
            agency_clauses.append(
                or_(table.c.agency_id.is_(None), table.c.agency_id == agency_id)
            )

    predicates = []
    if company_clauses:
        predicates.append(or_(*company_clauses))
    if agency_clauses:
        predicates.append(or_(*agency_clauses))
    if predicates:
        orm_exec_state.statement = orm_exec_state.statement.where(
            and_(*predicates)
        )
    elif not seen:
        # ``select(func.count()).select_from(Model)`` et les comptages sur
        # sous-requête (``count_query``) n'exposent aucune entité : sans ce
        # repli, leurs totaux additionnaient toutes les entreprises.
        orm_exec_state.statement = _scope_entityless_select(
            orm_exec_state.statement, company_id, agency_id
        )


def _scope_entityless_select(statement, company_id, agency_id):  # noqa: ANN001, ANN202
    """Cloisonne un SELECT sans entité, d'après les tables qu'il parcourt."""
    models = {mapper.local_table: mapper.class_ for mapper in Base.registry.mappers}
    found: set[type] = set()
    for element in visitors.iterate(statement):
        cls = models.get(getattr(element, "_deannotate", lambda: element)())
        if cls is not None:
            found.add(cls)

    for cls in found:
        if cls.__name__ in TENANT_EXCLUDED_MODELS:
            continue
        columns = cls.__table__.c
        clauses = []
        if company_id is not None and "company_id" in columns:
            clauses.append(cls.company_id == company_id)
        if (
            agency_id is not None
            and "agency_id" in columns
            and cls.__name__ not in AGENCY_EXCLUDED_MODELS
        ):
            clauses.append(or_(cls.agency_id.is_(None), cls.agency_id == agency_id))
        if clauses:
            statement = statement.options(
                with_loader_criteria(cls, and_(*clauses), include_aliases=True)
            )
    return statement


@event.listens_for(AsyncSession.sync_session_class, "before_flush")
def _stamp_agency_on_flush(session, flush_context, instances):  # noqa: ANN001
    """
    Estampille l'établissement actif sur les objets créés.

    Un service métier n'a donc pas à renseigner ``agency_id`` : la valeur est
    prise dans le contexte de la requête (donc du jeton), jamais du payload
    client. Une valeur explicitement fournie est conservée (imports, tâches).

    Les modèles marqués ``__agency_socle__`` (tiers, catalogue) sont **exclus** :
    une donnée du socle est partagée par défaut ; seule une surcharge locale
    (copy-on-write, D-06) porte un ``agency_id``.
    """
    agency_id = get_current_agency()
    if agency_id is None:
        return
    for obj in session.new:
        table = getattr(obj, "__table__", None)
        if table is None or "agency_id" not in table.columns:
            continue
        if getattr(type(obj), "__agency_socle__", False):
            continue
        if getattr(obj, "agency_id", None) is None:
            obj.agency_id = agency_id



async def get_session() -> AsyncIterator[AsyncSession]:
    """Dépendance FastAPI — fournit une session async."""
    async with AsyncSessionLocal() as session:
        yield session


SessionDep = AsyncSession


async def init_db() -> None:
    """Crée toutes les tables (développement / tests uniquement)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """Ferme le moteur — appelée au shutdown de l'application."""
    await engine.dispose()
