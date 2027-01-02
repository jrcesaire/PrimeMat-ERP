"""Catalogue remis au site web.

Seules des informations destinées au public sortent d'ici : jamais de prix, de
marge, de fournisseur, de stock ni de note interne. Le choix des produits
affichés se fait dans la console du site.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload, selectinload

from app.core.models.company import Agency
from app.modules.catalogue.models.product import Product, ProductCategory, ProductUnit
from app.modules.catalogue.models.product_agency import ProductAgency
from app.modules.catalogue.models.variant import ProductProperty, ProductPropertyLink


class SiteCatalogueService:
    def __init__(self, session: AsyncSession, company_id: int):
        self.session = session
        self.company_id = company_id

    async def _products(self) -> dict[int, Product]:
        """Produits proposés, par identifiant de la version groupe.

        Modifier un produit depuis un établissement en crée une copie locale et
        laisse l'original intact. Le site montre la version du siège, sinon
        celle du groupe.
        """
        agencies = (await self.session.execute(
            select(Agency.id, Agency.is_headquarters).where(
                Agency.company_id == self.company_id,
                Agency.is_active.is_(True), Agency.is_archived.is_(False),
            ).order_by(Agency.is_headquarters.desc(), Agency.id)
        )).all()
        reference_agency = next(
            (row.id for row in agencies if row.is_headquarters or len(agencies) == 1), None
        )
        rows = (await self.session.execute(
            select(Product).where(Product.company_id == self.company_id).options(
                lazyload("*"),
                selectinload(Product.property_links)
                .selectinload(ProductPropertyLink.property)
                .selectinload(ProductProperty.values),
            ).order_by(Product.id)
        )).scalars().all()
        products = {p.id: p for p in rows if p.override_of_id is None and p.agency_id is None}
        for row in rows:
            if row.agency_id == reference_agency and row.override_of_id in products:
                products[row.override_of_id] = row

        # Retiré de tous les établissements : plus personne ne peut le vendre.
        disabled: dict[int, set[int]] = {}
        for product_id, agency_id in (await self.session.execute(
            select(ProductAgency.product_id, ProductAgency.agency_id).where(
                ProductAgency.company_id == self.company_id, ProductAgency.is_active.is_(False)
            )
        )).all():
            disabled.setdefault(product_id, set()).add(agency_id)
        active = {row.id for row in agencies}
        return {
            root: p for root, p in products.items()
            if p.enable_sales and p.status != "archived"
            and not (active and active <= disabled.get(root, set()))
        }

    async def export(self) -> dict[str, Any]:
        categories = (await self.session.execute(
            select(ProductCategory).where(ProductCategory.company_id == self.company_id)
            .options(lazyload("*")).order_by(ProductCategory.id)
        )).scalars().all()
        units = {u.id: u for u in (await self.session.execute(
            select(ProductUnit).where(ProductUnit.company_id == self.company_id)
        )).scalars()}
        products = await self._products()
        return {
            "categories": [
                {
                    "id": c.id, "name": c.name, "parent_id": c.parent_id,
                    "description": c.description, "sale_mode": c.sale_mode,
                }
                for c in categories if c.is_active
            ],
            "products": [
                self._public(root, p, units.get(p.sale_unit_id)) for root, p in products.items()
            ],
        }

    @staticmethod
    def _public(root_id: int, product: Product, unit: ProductUnit | None) -> dict[str, Any]:
        by_length = product.sale_mode in ("length", "dual")
        return {
            "id": root_id,
            "reference": product.reference,
            "name": product.name,
            "category_id": product.category_id,
            "brand": product.brand,
            "short_description": product.description,
            "description": product.ecommerce_description,
            "sale_mode": product.sale_mode,
            "unit_code": "ML" if by_length else (unit.code if unit else "PCE"),
            "unit_label": "mètre linéaire" if by_length else (
                unit.name.lower() if unit else "pièce"
            ),
            "ribbon": product.ribbon,
            "tags": product.tags or [],
            "attributes": [
                {"name": link.property.name, "values": [v.value for v in link.property.values]}
                for link in product.property_links
                # Une base ancienne peut garder un lien vers un attribut supprimé.
                if link.property and link.property.is_active and link.property.values
            ],
            #: Change à chaque nouvelle photo, sans révéler où elle est rangée.
            "image": product.image_key.rsplit("/", 1)[-1] if product.image_key else None,
        }

    async def image(self, product_id: int) -> tuple[str, str | None] | None:
        """Emplacement et type de la photo d'un produit proposé au site."""
        product = (await self._products()).get(product_id)
        if product is None or not product.image_key:
            return None
        return product.image_key, product.image_content_type
