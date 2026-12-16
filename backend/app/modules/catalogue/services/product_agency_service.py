"""Disponibilité d'un produit par établissement — service (phase 6).

Trois responsabilités :

1. **Lire** la disponibilité d'un établissement (liste paginée produit × état) ;
2. **Écrire** les exceptions : unitairement, par lot, ou en masse par catégorie ;
3. **Filtrer** les listes vendables des autres modules (`not_disabled_by_agency`).

Règles tenues ici :

- R-40 / R-44 : pas de ligne ⇒ produit actif ; on **supprime** la ligne quand on
  réactive, la table reste donc un registre d'exceptions et ne grossit pas avec
  le catalogue ;
- R-42 : une désactivation est locale, elle ne touche que l'établissement visé ;
- R-43 : le statut global du produit prime — ce service ne fait que retirer un
  produit du périmètre d'un site, il ne peut pas rendre vendable un brouillon.

Le filtre de vente est un ``NOT EXISTS`` explicite, pas une jointure globale :
le coût est payé par les seules requêtes qui listent des produits vendables.
"""
from __future__ import annotations

from sqlalchemy import delete, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.company import Agency
from app.core.models.user import User
from app.core.services.audit_service import AuditService
from app.modules.catalogue.models.product import Product, ProductCategory
from app.modules.catalogue.models.product_agency import ProductAgency


def not_disabled_by_agency(agency_id: int | None):  # noqa: ANN201
    """Condition « produit vendable pour cet établissement ».

    ``None`` (aucun contexte d'établissement) ⇒ aucune condition : un
    superutilisateur hors site voit tout, comme avant la phase 6.
    """
    if agency_id is None:
        return None
    return ~exists(
        select(ProductAgency.id).where(
            ProductAgency.product_id == Product.id,
            ProductAgency.agency_id == agency_id,
            ProductAgency.is_active.is_(False),
        )
    )


class AgencyNotFound(LookupError):
    """Établissement inexistant dans l'entreprise."""


class ProductNotFound(LookupError):
    """Produit inexistant dans l'entreprise."""


class ProductAvailabilityService:
    """Lecture et écriture des exceptions de disponibilité."""

    def __init__(self, session: AsyncSession, company_id: int | None = None):
        self.session = session
        self.company_id = company_id

    # ------------------------------------------------------------------ #
    # Périmètre
    # ------------------------------------------------------------------ #
    async def resolve_agency(self, agency_id: int) -> Agency:
        """Charge l'établissement en s'assurant qu'il est de l'entreprise."""
        agency = await self.session.get(Agency, agency_id)
        if agency is None:
            raise AgencyNotFound("Établissement introuvable")
        if self.company_id is not None and agency.company_id != self.company_id:
            raise AgencyNotFound("Établissement hors de votre entreprise")
        return agency

    def _page_statement(self, agency_id: int, company_id: int):  # noqa: ANN202
        """Jointure gauche sur les exceptions (une seule ligne par couple)."""
        return (
            select(Product, ProductAgency.is_active, ProductCategory.name)
            .outerjoin(
                ProductAgency,
                (ProductAgency.product_id == Product.id)
                & (ProductAgency.agency_id == agency_id),
            )
            .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
            .where(Product.company_id == company_id)
        )

    async def page(
        self,
        agency_id: int,
        *,
        q: str | None = None,
        status: str | None = None,
        category_id: int | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[tuple[Product, bool, str | None]], int]:
        """Page de produits avec leur disponibilité **effective**."""
        agency = await self.resolve_agency(agency_id)
        company_id = agency.company_id

        conditions = []
        if q:
            like = f"%{q.strip()}%"
            conditions.append(
                or_(Product.name.ilike(like), Product.reference.ilike(like))
            )
        if category_id is not None:
            descendants = await self._category_with_children(category_id, company_id)
            conditions.append(Product.category_id.in_(descendants))
        if status == "disabled":
            conditions.append(ProductAgency.is_active.is_(False))
        elif status == "enabled":
            conditions.append(
                or_(ProductAgency.id.is_(None), ProductAgency.is_active.is_(True))
            )

        stmt = (
            self._page_statement(agency_id, company_id)
            .where(*conditions)
            .order_by(Product.name)
            .offset(skip)
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).unique().all()

        total = await self.session.scalar(
            select(func.count())
            .select_from(Product)
            .outerjoin(
                ProductAgency,
                (ProductAgency.product_id == Product.id)
                & (ProductAgency.agency_id == agency_id),
            )
            .where(Product.company_id == company_id, *conditions)
        )

        return (
            [
                (product, True if link_active is None else bool(link_active), category)
                for product, link_active, category in rows
            ],
            int(total or 0),
        )

    async def _category_with_children(
        self, category_id: int, company_id: int
    ) -> list[int]:
        """Catégorie + descendance : « toute la catégorie » doit le rester."""
        rows = (
            await self.session.execute(
                select(ProductCategory.id, ProductCategory.parent_id).where(
                    ProductCategory.company_id == company_id
                )
            )
        ).all()
        children: dict[int, list[int]] = {}
        for node_id, parent_id in rows:
            if parent_id is not None:
                children.setdefault(parent_id, []).append(node_id)

        seen: list[int] = []
        stack = [category_id]
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.append(current)
            stack.extend(children.get(current, []))
        return seen

    # ------------------------------------------------------------------ #
    # Écriture
    # ------------------------------------------------------------------ #
    async def _existing_links(self, agency_id: int) -> dict[int, ProductAgency]:
        rows = (
            await self.session.execute(
                select(ProductAgency).where(ProductAgency.agency_id == agency_id)
            )
        ).scalars().all()
        return {link.product_id: link for link in rows}

    async def _ensure_products(
        self, product_ids: list[int], company_id: int
    ) -> None:
        if not product_ids:
            return
        known = set(
            (
                await self.session.execute(
                    select(Product.id).where(
                        Product.id.in_(product_ids),
                        Product.company_id == company_id,
                    )
                )
            ).scalars().all()
        )
        unknown = sorted(set(product_ids) - known)
        if unknown:
            raise ProductNotFound(f"Produit(s) introuvable(s) : {unknown}")

    async def apply(
        self,
        agency_id: int,
        items: list[tuple[int, bool]],
        *,
        actor: User | None = None,
        request: object | None = None,
    ) -> dict[str, int]:
        """Applique une liste de bascules — **idempotent**.

        Réactiver supprime la ligne : le registre ne contient que des
        exceptions, donc l'état « actif » n'occupe aucune place (R-40).

        Chaque écriture est journalisée (Q-12) : sans cela, « qui a retiré ce
        produit du site ? » n'aurait de réponse nulle part.
        """
        agency = await self.resolve_agency(agency_id)
        company_id = agency.company_id
        await self._ensure_products(
            [product_id for product_id, _ in items], company_id
        )

        links = await self._existing_links(agency_id)
        disabled: list[int] = []
        enabled: list[int] = []
        for product_id, is_active in items:
            link = links.get(product_id)
            if is_active:
                if link is not None:
                    await self.session.delete(link)
                    links.pop(product_id, None)
                enabled.append(product_id)
            else:
                if link is None:
                    self.session.add(
                        ProductAgency(
                            company_id=company_id,
                            agency_id=agency_id,
                            product_id=product_id,
                            is_active=False,
                        )
                    )
                else:
                    link.is_active = False
                disabled.append(product_id)

        if actor is not None and (disabled or enabled):
            await AuditService(self.session).log(
                action="product_availability.update",
                entity_type="agency",
                entity_id=agency_id,
                company_id=company_id,
                user_id=actor.id,
                new_values={"disabled": disabled, "enabled": enabled},
                request=request,
            )

        await self.session.commit()
        return {
            "agency_id": agency_id,
            "disabled": len(disabled),
            "enabled": len(enabled),
            "products": len(items),
        }

    async def apply_bulk(
        self,
        agency_id: int,
        *,
        is_active: bool,
        category_id: int | None = None,
        product_ids: list[int] | None = None,
        actor: User | None = None,
        request: object | None = None,
    ) -> dict[str, int]:
        """Application de masse : une catégorie entière ou une sélection."""
        agency = await self.resolve_agency(agency_id)

        if category_id is not None:
            categories = await self._category_with_children(
                category_id, agency.company_id
            )
            ids = list(
                (
                    await self.session.execute(
                        select(Product.id).where(
                            Product.company_id == agency.company_id,
                            Product.category_id.in_(categories),
                        )
                    )
                ).scalars().all()
            )
        else:
            ids = list(product_ids or [])

        if not ids:
            return {
                "agency_id": agency_id,
                "disabled": 0,
                "enabled": 0,
                "products": 0,
            }

        result = await self.apply(
            agency_id,
            [(pid, bool(is_active)) for pid in ids],
            actor=actor,
            request=request,
        )
        if actor is not None:
            # L'action de masse laisse une trace distincte : « 42 produits
            # retirés en un clic » ne se relit pas comme 42 décisions.
            await AuditService(self.session).log(
                action="product_availability.bulk",
                entity_type="agency",
                entity_id=agency_id,
                company_id=agency.company_id,
                user_id=actor.id,
                new_values={
                    "is_active": bool(is_active),
                    "category_id": category_id,
                    "products": len(ids),
                },
                request=request,
            )
            await self.session.commit()
        return result

    # ------------------------------------------------------------------ #
    # Compteurs et vérification
    # ------------------------------------------------------------------ #
    async def disabled_count(self, agency_id: int) -> int:
        return int(
            await self.session.scalar(
                select(func.count())
                .select_from(ProductAgency)
                .where(
                    ProductAgency.agency_id == agency_id,
                    ProductAgency.is_active.is_(False),
                )
            )
            or 0
        )

    async def disabled_counts(self, agency_ids: list[int]) -> dict[int, int]:
        """Nombre de produits désactivés par établissement (une requête)."""
        if not agency_ids:
            return {}
        rows = (
            await self.session.execute(
                select(ProductAgency.agency_id, func.count())
                .where(
                    ProductAgency.agency_id.in_(agency_ids),
                    ProductAgency.is_active.is_(False),
                )
                .group_by(ProductAgency.agency_id)
            )
        ).all()
        return {int(agency_id): int(count) for agency_id, count in rows}

    async def is_available(self, product_id: int, agency_id: int) -> bool:
        """Le produit est-il vendable dans cet établissement ?"""
        blocked = await self.session.scalar(
            select(ProductAgency.id)
            .where(
                ProductAgency.product_id == product_id,
                ProductAgency.agency_id == agency_id,
                ProductAgency.is_active.is_(False),
            )
            .limit(1)
        )
        return blocked is None

    def _product_scope(self) -> list:  # noqa: ANN401
        return (
            []
            if self.company_id is None
            else [Product.company_id == self.company_id]
        )

    async def overview_counts(self, agency_ids: list[int]) -> dict[str, int]:
        """Compteurs consolidés pour l'accueil (une requête par compteur).

        Le Core ne lit pas ``product_agencies`` : il reçoit ce dictionnaire et le
        met en forme. La dépendance reste dans le sens module → Core.
        """
        counts = await self.disabled_counts(agency_ids)
        catalogue_total = int(
            await self.session.scalar(
                select(func.count())
                .select_from(Product)
                .where(*self._product_scope())
            )
            or 0
        )
        return {
            "disabled": sum(counts.values()),
            "agencies_affected": sum(1 for value in counts.values() if value),
            "catalogue_total": catalogue_total,
        }


async def assert_available(
    session: AsyncSession, product: Product | None, agency_id: int | None
) -> None:
    """Refuse la vente d'un produit retiré du site (devis, commande, PoS).

    Le filtre des listes évite de proposer le produit ; cette vérification
    ferme le dernier chemin — un identifiant forgé ou une ligne reprise.
    """
    if product is None:
        return
    if product.status == "archived":
        raise ValueError(f"Le produit « {product.name} » est archivé.")
    if not product.enable_sales:
        raise ValueError(f"La vente du produit « {product.name} » est désactivée.")
    if product.category_id is not None:
        category = await session.get(ProductCategory, product.category_id)
        if category is not None and not category.is_active:
            raise ValueError(
                f"La catégorie du produit « {product.name} » est inactive."
            )
    if agency_id is None:
        return
    if not await ProductAvailabilityService(session).is_available(
        product.id, agency_id
    ):
        raise ValueError(
            f"Le produit « {product.name} » n'est pas disponible dans cet "
            "établissement."
        )
