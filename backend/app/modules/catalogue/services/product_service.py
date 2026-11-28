"""Service du module Catalogue — logique métier des produits et tôles BAC."""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalogue.models.product import (
    Product,
    ProductCategory,
    ProductPriceLine,
    ProductRelatedLink,
    ProductSupplier,
    ProductTaxLink,
    ProductUnit,
    UnitConversion,
)
from app.modules.catalogue.models.variant import (
    ProductProperty,
    ProductPropertyLink,
    ProductPropertyValue,
    ProductVariant,
    ProductVariantProperty,
)
from app.modules.catalogue.models.bac import BACSheet, BACCut
from app.modules.catalogue.services.attribute_resolution import (
    AttributeDraft,
    ExistingProperty,
    normalize_label,
    resolve_attributes,
)
from app.modules.catalogue.schemas import (
    BACSheetCreate,
    ProductAttributeInput,
    ProductCreate,
    ProductPriceLineInput,
    ProductRelatedInput,
    ProductSupplierInput,
    ProductTaxInput,
    ProductUpdate,
    PropertyCreate,
    PropertyValueCreate,
    VariantGenerate,
    VariantUpdate,
)
from app.shared.enums import SaleMode

logger = logging.getLogger(__name__)

PRODUCT_TYPES = {"goods", "service", "combo"}
BILLING_POLICIES = {"ordered", "received"}
TAX_TYPES = {"sale", "purchase"}
RELATION_TYPES = {"optional", "accessory", "alternative"}

TEXT_FIELDS = (
    "internal_notes",
    "quote_description",
    "ecommerce_description",
    "purchase_description",
    "receipt_description",
    "delivery_description",
    "packaging",
    "ribbon",
)


def _pop_inputs(payload: dict, key: str, model):
    """Retire une liste imbriquée du payload et la convertit en schémas.

    ``None`` = champ absent (ne rien remplacer) ; ``[]`` = liste fournie vide
    (remplacer par une liste vide).
    """
    if key not in payload:
        return None
    raw = payload.pop(key)
    if raw is None:
        return []
    return [model(**item) for item in raw]


def compute_bac_line(cuts: list[dict[str, float]]) -> dict[str, float]:
    """
    Calcule les totaux d'une ligne de tôle BAC multi-longueurs.

    Formule pour chaque sous-ligne ::
        Montant = Quantité × Longueur × Prix unitaire

    Retourne ``total_length`` (Σ quantité×longueur) et ``total`` (Σ montants).
    """
    total_length = 0.0
    total_amount = 0.0
    for cut in cuts:
        qty = float(cut.get("quantity", 0))
        length = float(cut.get("length", 0))
        price = float(cut.get("unit_price", 0))
        total_length += qty * length
        total_amount += qty * length * price
    return {"total_length": total_length, "total_amount": total_amount}


class CatalogueService:
    """Service Catalogue."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ------------------------------------------------------------------ #
    # Catégories — mode de vente
    # ------------------------------------------------------------------ #
    async def resolve_category_mode(
        self, category: ProductCategory
    ) -> SaleMode:
        """Mode de vente effectif d'une catégorie (remonte les ancêtres)."""
        return await category.resolve_sale_mode(self.session)

    async def build_category_tree(self) -> list[dict]:
        """Arborescence complète des catégories avec modes résolus."""
        result = await self.session.execute(select(ProductCategory))
        categories = list(result.scalars().all())
        by_id = {c.id: c for c in categories}

        # Résout les modes (avec cache pour éviter les remontées répétées)
        resolved: dict[int, SaleMode] = {}

        async def _resolve(cat: ProductCategory) -> SaleMode:
            if cat.id in resolved:
                return resolved[cat.id]
            own = SaleMode.UNIT
            try:
                own = SaleMode(cat.sale_mode or SaleMode.UNIT.value)
            except ValueError:
                own = SaleMode.UNIT
            if own != SaleMode.UNIT:
                resolved[cat.id] = own
                return own
            if cat.parent_id and cat.parent_id in by_id:
                mode = await _resolve(by_id[cat.parent_id])
            else:
                mode = SaleMode.UNIT
            resolved[cat.id] = mode
            return mode

        for cat in categories:
            await _resolve(cat)

        def _node(cat: ProductCategory) -> dict:
            mode = resolved.get(cat.id, SaleMode.UNIT)
            return {
                "id": cat.id,
                "name": cat.name,
                "code": cat.code,
                "description": cat.description,
                "parent_id": cat.parent_id,
                "sale_mode": cat.sale_mode,
                "is_active": cat.is_active,
                "company_id": cat.company_id,
                "resolved_sale_mode": mode.value,
                "sells_by_length": mode.sells_by_length,
                "children": [
                    _node(c) for c in categories if c.parent_id == cat.id
                ],
            }

        roots = [c for c in categories if c.parent_id is None]
        return [_node(c) for c in roots]

    # ------------------------------------------------------------------ #
    # Produits — dérivation du mode + validations
    # ------------------------------------------------------------------ #
    async def _derive_sale_attributes(
        self, category_id: int | None, data_dict: dict
    ) -> dict:
        """Détermine sell_by_length et valide les prix selon le mode.

        Retourne le dict modifié (sell_by_length écrasé).
        Lève ``ValueError`` si les prix sont incohérents avec le mode.
        """
        category = None
        if category_id is not None:
            category = await self.session.get(ProductCategory, category_id)
            if category is None:
                raise ValueError(f"Catégorie {category_id} introuvable")

        mode = SaleMode.UNIT
        if category is not None:
            mode = await self.resolve_category_mode(category)

        sells_length = mode.sells_by_length
        data_dict["sell_by_length"] = sells_length
        data_dict["sale_mode"] = mode.value

        ppm = data_dict.get("price_per_meter")
        sp = data_dict.get("selling_price")

        if mode == SaleMode.LENGTH:
            if not ppm:
                raise ValueError(
                    "Un produit de cette catégorie se vend au mètre linéaire : "
                    "'price_per_meter' est requis."
                )
            data_dict["selling_price"] = None
        elif mode == SaleMode.UNIT:
            if not sp:
                raise ValueError(
                    "Un produit de cette catégorie se vend à l'unité : "
                    "'selling_price' est requis."
                )
            data_dict["price_per_meter"] = None
            data_dict["sell_by_length"] = False
        else:  # DUAL
            if not ppm:
                raise ValueError(
                    "Un produit de cette catégorie se vend au mètre linéaire "
                    "(et à la pièce au prorata) : 'price_per_meter' est requis."
                )
        return data_dict

    async def create_product(self, data: ProductCreate) -> Product:
        payload = data.model_dump()
        attribute_inputs = payload.pop("product_attributes", []) or []
        tax_inputs = [ProductTaxInput(**item) for item in payload.pop("taxes", []) or []]
        related_inputs = [
            ProductRelatedInput(**item) for item in payload.pop("related", []) or []
        ]
        price_line_inputs = [
            ProductPriceLineInput(**item)
            for item in payload.pop("price_lines", []) or []
        ]
        supplier_inputs = [
            ProductSupplierInput(**item)
            for item in payload.pop("suppliers", []) or []
        ]
        payload = self._normalize_form_fields(payload)
        category_id = payload.get("category_id")
        payload = await self._derive_sale_attributes(category_id, payload)

        # Type de produit : stockable (quincaillerie) / on_demand (production)
        # / hybrid (les deux) / service
        stype = str(payload.get("storage_type") or "stockable").strip().lower()
        if stype not in ("stockable", "on_demand", "hybrid", "service"):
            raise ValueError(f"Type de produit invalide : {stype}")
        payload["storage_type"] = stype

        # Hérite du tenant de sa catégorie
        company_id = None
        if category_id:
            cat = await self.session.get(ProductCategory, category_id)
            if cat is not None:
                payload["company_id"] = cat.company_id
                company_id = cat.company_id
        if company_id is None:
            from app.core.tenant import get_current_company

            company_id = get_current_company() or 1
        # La colonne est NOT NULL : sans catégorie, le tenant doit être posé
        # explicitement (sans quoi l'INSERT échoue en NotNullViolation quand
        # aucun contexte d'entreprise n'est actif).
        payload["company_id"] = company_id

        if not payload.get("website_sequence"):
            payload["website_sequence"] = await self._next_website_sequence(company_id)

        # Code-barres unique (scan / QR)
        barcode = payload.get("barcode")
        if barcode:
            existing = (await self.session.execute(
                select(Product).where(Product.barcode == barcode)
            )).scalars().first()
            if existing is not None:
                raise ValueError(
                    f"Le code-barres « {barcode} » est déjà attribué "
                    f"au produit {existing.reference} - {existing.name}"
                )

        # Référence système séquentielle (nomenclature « product »)
        if not payload.get("reference"):
            from app.core.services.sequence_service import SequenceService

            payload["reference"] = await SequenceService(self.session).next_value(
                "product", prefix="PRD", company_id=company_id
            )

        product = Product(**payload)
        self.session.add(product)
        await self.session.flush()
        if attribute_inputs:
            await self._apply_product_attributes(
                product,
                [ProductAttributeInput(**item) for item in attribute_inputs],
            )
        await self._apply_product_collections(
            product,
            taxes=tax_inputs,
            related=related_inputs,
            price_lines=price_line_inputs,
            suppliers=supplier_inputs,
        )
        await self.session.commit()
        await self.session.refresh(product)
        return product

    async def get_product(self, product_id: int) -> Product | None:
        return await self.session.get(Product, product_id)

    async def list_products(
        self, skip: int = 0, limit: int = 100, category_id: int | None = None
    ) -> list[Product]:
        stmt = select(Product).offset(skip).limit(limit).order_by(Product.id)
        if category_id:
            stmt = stmt.where(Product.category_id == category_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_product(self, product_id: int, data: ProductUpdate) -> Product | None:
        product = await self.session.get(Product, product_id)
        if product is None:
            return None
        payload = data.model_dump(exclude_unset=True)
        attribute_inputs = payload.pop("product_attributes", None)
        tax_inputs = _pop_inputs(payload, "taxes", ProductTaxInput)
        related_inputs = _pop_inputs(payload, "related", ProductRelatedInput)
        price_line_inputs = _pop_inputs(payload, "price_lines", ProductPriceLineInput)
        supplier_inputs = _pop_inputs(payload, "suppliers", ProductSupplierInput)
        payload = self._normalize_form_fields(payload)

        # Code-barres unique (hors produit courant)
        barcode = payload.get("barcode")
        if barcode:
            existing = (await self.session.execute(
                select(Product).where(
                    Product.barcode == barcode,
                    Product.id != product_id,
                )
            )).scalars().first()
            if existing is not None:
                raise ValueError(
                    f"Le code-barres « {barcode} » est déjà attribué "
                    f"au produit {existing.reference} - {existing.name}"
                )

        # Détermine la catégorie effective (nouvelle ou existante)
        category_id = payload.get("category_id", product.category_id)
        # Fusionne avec les valeurs existantes pour valider les prix combinés
        merged = {
            "price_per_meter": payload.get(
                "price_per_meter", product.price_per_meter
            ),
            "selling_price": payload.get(
                "selling_price", product.selling_price
            ),
        }
        merged = await self._derive_sale_attributes(category_id, merged)
        payload["sell_by_length"] = merged["sell_by_length"]
        if "price_per_meter" in payload or merged["price_per_meter"] is None:
            payload.setdefault("price_per_meter", merged["price_per_meter"])
        if "selling_price" in payload or merged["selling_price"] is None:
            payload.setdefault("selling_price", merged["selling_price"])

        for field, value in payload.items():
            setattr(product, field, value)
        if attribute_inputs is not None:
            await self._apply_product_attributes(
                product,
                [ProductAttributeInput(**item) for item in attribute_inputs],
                replace=True,
            )
        await self._apply_product_collections(
            product,
            taxes=tax_inputs,
            related=related_inputs,
            price_lines=price_line_inputs,
            suppliers=supplier_inputs,
        )
        await self.session.commit()
        await self.session.refresh(product)
        return product

    def _normalize_form_fields(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Nettoie et valide les champs des onglets du formulaire."""
        for key in TEXT_FIELDS:
            if key in payload and payload[key] is not None:
                payload[key] = str(payload[key]).strip() or None

        if "tags" in payload:
            raw_tags = payload.get("tags") or []
            cleaned: list[str] = []
            for value in raw_tags:
                label = str(value).strip()
                if label and label not in cleaned:
                    cleaned.append(label)
            payload["tags"] = cleaned[:50]

        if "ecommerce_category_ids" in payload:
            payload["ecommerce_category_ids"] = [
                int(value) for value in (payload.get("ecommerce_category_ids") or [])
            ]

        product_type = payload.get("product_type")
        if product_type is not None:
            if product_type not in PRODUCT_TYPES:
                raise ValueError(
                    "Type de produit invalide (goods, service ou combo)"
                )
            if product_type == "service":
                payload["track_inventory"] = False

        for key in ("billing_policy", "purchase_control_policy"):
            value = payload.get(key)
            if value is not None and value not in BILLING_POLICIES:
                raise ValueError(f"Valeur invalide pour {key} : {value}")

        return payload

    async def _next_website_sequence(self, company_id: int | None) -> int:
        """Séquence e-commerce suivante (MAX + 1, base 11 274)."""
        stmt = select(func.max(Product.website_sequence))
        if company_id:
            stmt = stmt.where(Product.company_id == company_id)
        current = await self.session.scalar(stmt)
        return int(current or 11274) + 1

    async def _clear_collection(self, model, product_id: int) -> None:
        """Supprime les lignes d'une collection produit (remplacement complet)."""
        rows = (
            await self.session.execute(
                select(model).where(model.product_id == product_id)
            )
        ).scalars().all()
        for row in rows:
            await self.session.delete(row)
        if rows:
            await self.session.flush()

    async def _apply_product_collections(
        self,
        product: Product,
        *,
        taxes: list[ProductTaxInput] | None = None,
        related: list[ProductRelatedInput] | None = None,
        price_lines: list[ProductPriceLineInput] | None = None,
        suppliers: list[ProductSupplierInput] | None = None,
    ) -> None:
        """Applique taxes, produits liés, lignes de prix et fournisseurs.

        ``None`` laisse la collection inchangée ; une liste (même vide) la
        remplace intégralement.
        """
        if taxes is not None:
            await self._clear_collection(ProductTaxLink, product.id)
            seen: set[tuple[int, str]] = set()
            for item in taxes:
                tax_type = (item.tax_type or "sale").lower()
                if tax_type not in TAX_TYPES:
                    raise ValueError(f"Type de taxe invalide : {item.tax_type}")
                key = (item.tax_id, tax_type)
                if key in seen:
                    continue
                seen.add(key)
                self.session.add(
                    ProductTaxLink(
                        product_id=product.id,
                        tax_id=item.tax_id,
                        tax_type=tax_type,
                        company_id=product.company_id,
                    )
                )

        if related is not None:
            await self._clear_collection(ProductRelatedLink, product.id)
            seen_related: set[tuple[int, str]] = set()
            for item in related:
                relation_type = (item.relation_type or "optional").lower()
                if relation_type not in RELATION_TYPES:
                    raise ValueError(
                        f"Type de relation invalide : {item.relation_type}"
                    )
                if item.related_product_id == product.id:
                    raise ValueError("Un produit ne peut pas être lié à lui-même")
                key = (item.related_product_id, relation_type)
                if key in seen_related:
                    continue
                seen_related.add(key)
                self.session.add(
                    ProductRelatedLink(
                        product_id=product.id,
                        related_product_id=item.related_product_id,
                        relation_type=relation_type,
                        company_id=product.company_id,
                    )
                )

        if price_lines is not None:
            await self._clear_collection(ProductPriceLine, product.id)
            for index, item in enumerate(price_lines):
                label = (item.label or "").strip()
                if not label:
                    continue
                self.session.add(
                    ProductPriceLine(
                        product_id=product.id,
                        label=label,
                        price=item.price or 0,
                        min_quantity=item.min_quantity
                        if item.min_quantity is not None
                        else 1,
                        position=index,
                    )
                )

        if suppliers is not None:
            await self._clear_collection(ProductSupplier, product.id)
            primary_supplier: int | None = None
            seen_suppliers: set[int] = set()
            for item in suppliers:
                if item.supplier_id in seen_suppliers:
                    continue
                seen_suppliers.add(item.supplier_id)
                if item.is_primary and primary_supplier is None:
                    primary_supplier = item.supplier_id
                self.session.add(
                    ProductSupplier(
                        product_id=product.id,
                        supplier_id=item.supplier_id,
                        quantity=item.quantity,
                        unit_id=item.unit_id,
                        purchase_price=item.purchase_price,
                        lead_time_days=item.lead_time_days,
                        is_primary=item.is_primary,
                        company_id=product.company_id,
                    )
                )
            product.primary_supplier_id = primary_supplier

    async def list_product_taxes(self, product_id: int) -> list[ProductTaxLink]:
        result = await self.session.execute(
            select(ProductTaxLink).where(ProductTaxLink.product_id == product_id)
        )
        return list(result.scalars().all())

    async def list_product_related(self, product_id: int) -> list[ProductRelatedLink]:
        result = await self.session.execute(
            select(ProductRelatedLink).where(
                ProductRelatedLink.product_id == product_id
            )
        )
        return list(result.scalars().all())

    async def list_product_price_lines(
        self, product_id: int
    ) -> list[ProductPriceLine]:
        result = await self.session.execute(
            select(ProductPriceLine)
            .where(ProductPriceLine.product_id == product_id)
            .order_by(ProductPriceLine.position, ProductPriceLine.id)
        )
        return list(result.scalars().all())

    async def list_product_suppliers(self, product_id: int) -> list[ProductSupplier]:
        result = await self.session.execute(
            select(ProductSupplier).where(ProductSupplier.product_id == product_id)
        )
        return list(result.scalars().all())

    async def _apply_product_attributes(
        self,
        product: Product,
        inputs: list[ProductAttributeInput],
        *,
        replace: bool = False,
    ) -> None:
        """Crée/relie les attributs déclarés sur un produit.

        - une propriété existante est réutilisée (comparaison sans accents ni
          casse), sinon elle est créée dans la bibliothèque de l'entreprise ;
        - les valeurs fournies sont ajoutées si elles manquent ;
        - ``replace=True`` retire d'abord les liens existants (mode édition).

        Aucun attribut n'est appliqué aux autres produits : seule la table de
        liaison du produit courant est modifiée.
        """
        properties = list(
            (
                await self.session.execute(
                    select(ProductProperty).where(
                        ProductProperty.company_id == product.company_id
                    )
                )
            ).scalars().all()
        )
        by_name = {normalize_label(prop.name): prop for prop in properties}

        resolved = resolve_attributes(
            [
                AttributeDraft(
                    property_id=item.property_id,
                    name=item.name,
                    values=tuple(item.values or []),
                )
                for item in inputs
            ],
            [ExistingProperty(id=prop.id, name=prop.name) for prop in properties],
        )

        # Valeurs déjà présentes, lues en une requête : une propriété créée puis
        # « flushée » dans cette transaction n'a pas de collection chargée, et
        # y accéder déclencherait un lazy-load interdit en async.
        value_keys: dict[int, set[str]] = {}
        value_positions: dict[int, int] = {}
        existing_values = (
            await self.session.execute(
                select(ProductPropertyValue)
                .join(
                    ProductProperty,
                    ProductProperty.id == ProductPropertyValue.property_id,
                )
                .where(ProductProperty.company_id == product.company_id)
            )
        ).scalars().all()
        for value in existing_values:
            value_keys.setdefault(value.property_id, set()).add(
                normalize_label(value.value)
            )
            value_positions[value.property_id] = max(
                value_positions.get(value.property_id, 0), (value.position or 0) + 1
            )

        selected: list[ProductProperty] = []
        for decision in resolved:
            prop = by_name.get(normalize_label(decision.name))
            if prop is None:
                prop = ProductProperty(
                    name=decision.name,
                    position=len(properties),
                    company_id=product.company_id,
                )
                self.session.add(prop)
                await self.session.flush()
                properties.append(prop)
                by_name[normalize_label(prop.name)] = prop

            known = value_keys.setdefault(prop.id, set())
            for raw in decision.values_to_add:
                key = normalize_label(raw)
                if key in known:
                    continue
                position = value_positions.get(prop.id, 0)
                self.session.add(
                    ProductPropertyValue(
                        property_id=prop.id,
                        value=raw,
                        position=position,
                        company_id=product.company_id,
                    )
                )
                value_positions[prop.id] = position + 1
                known.add(key)
            selected.append(prop)

        # Liens existants lus explicitement : la collection du produit n'est pas
        # forcément chargée à la création (accès lazy interdit en async).
        existing_links = list(
            (
                await self.session.execute(
                    select(ProductPropertyLink).where(
                        ProductPropertyLink.product_id == product.id
                    )
                )
            ).scalars().all()
        )
        if replace:
            for link in existing_links:
                await self.session.delete(link)
            await self.session.flush()
            links_by_property: dict[int, ProductPropertyLink] = {}
        else:
            links_by_property = {link.property_id: link for link in existing_links}

        for index, prop in enumerate(selected):
            link = links_by_property.get(prop.id)
            if link is None:
                self.session.add(
                    ProductPropertyLink(
                        product_id=product.id,
                        property_id=prop.id,
                        position=index,
                        company_id=product.company_id,
                    )
                )
            else:
                link.position = index

    async def delete_product(self, product_id: int) -> bool:
        product = await self.session.get(Product, product_id)
        if product is None:
            return False
        await self.session.delete(product)
        await self.session.commit()
        return True

    # ------------------------------------------------------------------ #
    # Tôles BAC
    # ------------------------------------------------------------------ #
    async def create_bac_sheet(self, data: BACSheetCreate) -> BACSheet:
        sheet_data = data.model_dump()
        cuts_data = sheet_data.pop("cuts", [])
        sheet = BACSheet(**sheet_data)
        for cut_data in cuts_data:
            sheet.cuts.append(BACCut(**cut_data))
        self.session.add(sheet)
        await self.session.commit()
        await self.session.refresh(sheet)
        return sheet

    async def get_bac_sheet(self, sheet_id: int) -> BACSheet | None:
        return await self.session.get(BACSheet, sheet_id)

    async def add_bac_cut(self, sheet_id: int, cut_data: dict[str, Any]) -> BACCut | None:
        sheet = await self.session.get(BACSheet, sheet_id)
        if sheet is None:
            return None
        cut = BACCut(**cut_data, sheet_id=sheet_id)
        self.session.add(cut)
        await self.session.commit()
        await self.session.refresh(cut)
        return cut

    async def delete_bac_cut(self, cut_id: int) -> bool:
        cut = await self.session.get(BACCut, cut_id)
        if cut is None:
            return False
        await self.session.delete(cut)
        await self.session.commit()
        return True

    # ------------------------------------------------------------------ #
    # Variantes de produits — propriétés, valeurs, génération
    # ------------------------------------------------------------------ #
    async def list_properties(self) -> list[ProductProperty]:
        """Propriétés de l'entreprise (avec leurs valeurs)."""
        result = await self.session.execute(
            select(ProductProperty).order_by(ProductProperty.position, ProductProperty.id)
        )
        return list(result.scalars().all())

    async def create_property(
        self, data: PropertyCreate, company_id: int | None = None
    ) -> ProductProperty:
        """Crée une propriété (nom unique par entreprise) avec valeurs initiales."""
        name = (data.name or "").strip()
        if not name:
            raise ValueError("Le nom de la propriété est obligatoire")
        wanted = normalize_label(name)
        existing_query = select(ProductProperty)
        if company_id is not None:
            existing_query = existing_query.where(
                ProductProperty.company_id == company_id
            )
        existing = (await self.session.execute(existing_query)).scalars().all()
        duplicate = next(
            (prop for prop in existing if normalize_label(prop.name) == wanted), None
        )
        if duplicate is not None:
            raise ValueError(f"La propriété « {duplicate.name} » existe déjà")
        prop = ProductProperty(name=name, company_id=company_id)
        pos = 0
        for raw in data.values:
            value = (raw or "").strip()
            if value:
                prop.values.append(ProductPropertyValue(value=value, position=pos, company_id=company_id))
                pos += 1
        self.session.add(prop)
        await self.session.commit()
        await self.session.refresh(prop)
        return prop

    async def delete_property(self, property_id: int) -> bool:
        """Supprime une propriété (et détache les variantes qui l'utilisent)."""
        prop = await self.session.get(ProductProperty, property_id)
        if prop is None:
            return False
        links = (await self.session.execute(
            select(ProductVariantProperty).where(
                ProductVariantProperty.property_id == property_id
            )
        )).scalars().all()
        for link in links:
            await self.session.delete(link)
        await self.session.delete(prop)
        await self.session.commit()
        return True

    async def add_property_value(
        self, property_id: int, data: PropertyValueCreate
    ) -> ProductPropertyValue | None:
        """Ajoute une valeur à une propriété (idempotent)."""
        prop = await self.session.get(ProductProperty, property_id)
        if prop is None:
            return None
        value = (data.value or "").strip()
        if not value:
            raise ValueError("La valeur est obligatoire")
        for existing in prop.values:
            if normalize_label(existing.value) == normalize_label(value):
                return existing
        link = ProductPropertyValue(
            property_id=property_id, value=value,
            position=len(prop.values), company_id=prop.company_id,
        )
        self.session.add(link)
        await self.session.commit()
        await self.session.refresh(link)
        return link

    async def delete_property_value(self, value_id: int) -> bool:
        """Supprime une valeur (et détache les variantes qui l'utilisent)."""
        val = await self.session.get(ProductPropertyValue, value_id)
        if val is None:
            return False
        links = (await self.session.execute(
            select(ProductVariantProperty).where(
                ProductVariantProperty.value_id == value_id
            )
        )).scalars().all()
        for link in links:
            await self.session.delete(link)
        await self.session.delete(val)
        await self.session.commit()
        return True

    # ------------------------------------------------------------------ #
    # Attributs déclarés sur un produit + tarification par écarts
    # ------------------------------------------------------------------ #
    async def product_attributes(self, product_id: int) -> list[dict[str, Any]]:
        """Attributs **déclarés** sur un produit, avec les écarts de prix.

        C'est la charge utile de l'écran de devis : le vendeur ne voit que les
        axes de ce produit, et les cases à cocher connaissent déjà l'impact
        tarifaire de chaque valeur.
        """
        links = (await self.session.execute(
            select(ProductPropertyLink)
            .where(ProductPropertyLink.product_id == product_id)
            .order_by(ProductPropertyLink.position, ProductPropertyLink.id)
        )).scalars().all()

        attributes: list[dict[str, Any]] = []
        for link in links:
            prop = link.property or await self.session.get(
                ProductProperty, link.property_id
            )
            if prop is None or not prop.is_active:
                continue
            attributes.append(
                {
                    "property_id": prop.id,
                    "name": prop.name,
                    "position": link.position,
                    "values": [
                        {
                            "id": value.id,
                            "value": value.value,
                            "price_delta": float(value.price_delta or 0),
                            "price_per_meter_delta": float(
                                value.price_per_meter_delta or 0
                            ),
                            "purchase_price_delta": float(
                                value.purchase_price_delta or 0
                            ),
                        }
                        for value in prop.values
                    ],
                }
            )
        return attributes

    async def set_product_properties(
        self, product_id: int, property_ids: list[int]
    ) -> list[dict[str, Any]]:
        """Déclare les attributs d'un produit (remplace la sélection).

        Un produit sans attribut déclaré ne peut pas en avoir : cette méthode
        est donc le seul moyen d'ouvrir un axe de variation, et la liste vide
        referme tous les axes.
        """
        product = await self.session.get(Product, product_id)
        if product is None:
            raise ValueError("Produit introuvable")

        wanted = list(dict.fromkeys(property_ids))  # doublons éliminés, ordre gardé
        if wanted:
            found = (await self.session.execute(
                select(ProductProperty.id).where(
                    ProductProperty.id.in_(wanted),
                    ProductProperty.company_id == product.company_id,
                )
            )).scalars().all()
            missing = [pid for pid in wanted if pid not in set(found)]
            if missing:
                raise ValueError(
                    f"Propriété(s) introuvable(s) : {', '.join(map(str, missing))}"
                )

        existing = {link.property_id: link for link in product.property_links}
        for prop_id, link in existing.items():
            if prop_id not in wanted:
                await self.session.delete(link)
        for index, prop_id in enumerate(wanted):
            link = existing.get(prop_id)
            if link is None:
                self.session.add(
                    ProductPropertyLink(
                        product_id=product_id,
                        property_id=prop_id,
                        position=index,
                        company_id=product.company_id,
                    )
                )
            else:
                link.position = index
        await self.session.commit()
        return await self.product_attributes(product_id)

    async def update_property_value(
        self, value_id: int, data: dict[str, Any]
    ) -> ProductPropertyValue | None:
        """Met à jour une valeur : libellé et/ou écarts de prix."""
        value = await self.session.get(ProductPropertyValue, value_id)
        if value is None:
            return None
        if data.get("value") is not None:
            label = str(data["value"]).strip()
            if not label:
                raise ValueError("La valeur est obligatoire")
            value.value = label
        for field in ("price_delta", "price_per_meter_delta", "purchase_price_delta"):
            if data.get(field) is not None:
                setattr(value, field, float(data[field]))
        await self.session.commit()
        await self.session.refresh(value)
        return value

    async def set_product_attribute_inputs(
        self, product_id: int, inputs: list[ProductAttributeInput]
    ) -> list[dict[str, Any]]:
        """Remplace les attributs déclarés à partir de saisies de formulaire.

        Variante enrichie de :meth:`set_product_properties` : une ligne peut
        désigner une propriété existante ou un libellé à créer, avec ses valeurs.
        """
        product = await self.session.get(Product, product_id)
        if product is None:
            raise ValueError("Produit introuvable")
        await self._apply_product_attributes(product, inputs, replace=True)
        await self.session.commit()
        return await self.product_attributes(product_id)

    async def update_property(
        self, property_id: int, data: dict[str, Any]
    ) -> ProductProperty | None:
        """Renomme / réordonne / active une propriété de la bibliothèque.

        Le renommage est refusé s'il crée un doublon (comparaison normalisée) :
        deux propriétés « Couleur » et « couleur » n'ont pas de sens.
        """
        prop = await self.session.get(ProductProperty, property_id)
        if prop is None:
            return None

        name = data.get("name")
        if name is not None:
            label = str(name).strip()
            if not label:
                raise ValueError("Le nom de la propriété est obligatoire")
            wanted = normalize_label(label)
            siblings = (
                (
                    await self.session.execute(
                        select(ProductProperty).where(
                            ProductProperty.company_id == prop.company_id
                        )
                    )
                ).scalars().all()
            )
            duplicate = next(
                (
                    other
                    for other in siblings
                    if other.id != property_id
                    and normalize_label(other.name) == wanted
                ),
                None,
            )
            if duplicate is not None:
                raise ValueError(f"La propriété « {duplicate.name} » existe déjà")
            prop.name = label

        if data.get("position") is not None:
            prop.position = int(data["position"])
        if data.get("is_active") is not None:
            prop.is_active = bool(data["is_active"])

        await self.session.commit()
        await self.session.refresh(prop)
        return prop

    async def set_product_image(
        self, product_id: int, image_key: str, content_type: str
    ) -> Product | None:
        """Mémorise la clé de stockage de l'image principale du produit."""
        product = await self.session.get(Product, product_id)
        if product is None:
            return None
        product.image_key = image_key
        product.image_content_type = content_type
        await self.session.commit()
        await self.session.refresh(product)
        return product

    async def clear_product_image(self, product_id: int) -> Product | None:
        """Retire l'image principale (la suppression du fichier est à la charge de l'appelant)."""
        product = await self.session.get(Product, product_id)
        if product is None:
            return None
        product.image_key = None
        product.image_content_type = None
        await self.session.commit()
        await self.session.refresh(product)
        return product

    async def list_variants(self, product_id: int) -> list[ProductVariant]:
        """Variantes d'un produit (défaut en premier)."""
        result = await self.session.execute(
            select(ProductVariant)
            .where(ProductVariant.product_id == product_id)
            .order_by(ProductVariant.is_default.desc(), ProductVariant.id)
        )
        return list(result.scalars().all())

    async def resolve_variant(
        self, product: Product, value_ids: list[int]
    ) -> ProductVariant | None:
        """Trouve — ou crée — la variante correspondant aux valeurs cochées.

        Le produit cartésien n'est plus obligatoire : le vendeur coche
        « 0,30 mm » et « Bleu » sur une tôle qui n'avait jamais vendu cette
        combinaison, la variante est créée à la volée. Règles vérifiées :

        - une seule valeur par propriété (**produit scalaire**) ;
        - la propriété doit être **déclarée** sur le produit ;
        - combinaison déjà existante → réutilisée (idempotent).
        """
        if not value_ids:
            return None

        wanted_ids = list(dict.fromkeys(value_ids))
        values = (await self.session.execute(
            select(ProductPropertyValue).where(ProductPropertyValue.id.in_(wanted_ids))
        )).scalars().all()
        if len(values) != len(wanted_ids):
            raise ValueError("Valeur d'attribut introuvable")

        declared = {link.property_id for link in product.property_links}
        seen: set[int] = set()
        for value in values:
            if value.property_id not in declared:
                prop = await self.session.get(ProductProperty, value.property_id)
                name = prop.name if prop else str(value.property_id)
                raise ValueError(
                    f"Le produit ne propose pas l'attribut « {name} ». "
                    "Ajoutez-le d'abord aux attributs du produit."
                )
            if value.property_id in seen:
                raise ValueError(
                    "Une seule valeur par attribut est autorisée sur une ligne."
                )
            seen.add(value.property_id)

        # Ordre stable : position de la propriété, puis position de la valeur.
        props = {
            prop.id: prop
            for prop in (await self.session.execute(
                select(ProductProperty).where(ProductProperty.id.in_(list(seen)))
            )).scalars().all()
        }
        values.sort(
            key=lambda v: (
                props[v.property_id].position if v.property_id in props else 0,
                v.property_id,
                v.position,
                v.id,
            )
        )

        suffix = " / ".join(value.value for value in values)
        existing = (await self.session.execute(
            select(ProductVariant).where(
                ProductVariant.product_id == product.id,
                ProductVariant.name_suffix == suffix,
            )
        )).scalars().first()
        if existing is not None:
            return existing

        count = len(await self.list_variants(product.id))
        variant = ProductVariant(
            product_id=product.id,
            company_id=product.company_id,
            name_suffix=suffix,
            reference=f"{product.reference}-{count + 1}" if product.reference else None,
        )
        for value in values:
            variant.properties.append(
                ProductVariantProperty(
                    property_id=value.property_id,
                    value_id=value.id,
                    company_id=product.company_id,
                )
            )
        self.session.add(variant)
        await self.session.commit()
        await self.session.refresh(variant)
        return variant

    async def generate_variants(
        self, product_id: int, data: VariantGenerate
    ) -> list[ProductVariant]:
        """Génère le produit cartésien des valeurs choisies (idempotent).

        Ex. Couleur {Rouge, Vert} x Finition {Mat} => 2 variantes.
        Les combinaisons déjà existantes (même suffixe) sont ignorées.
        """
        product = await self.session.get(Product, product_id)
        if product is None:
            raise ValueError("Produit introuvable")
        if not data.values:
            raise ValueError("Aucune valeur sélectionnée")

        # Garde-fou du lot variantes : on ne génère que les axes que le produit
        # a **déclarés**. Sans cela, un sac de ciment pouvait recevoir les
        # couleurs d'une tôle simplement parce que la propriété existe.
        declared = {link.property_id for link in product.property_links}
        if not declared:
            raise ValueError(
                "Ce produit ne déclare aucun attribut : ajoutez d'abord les "
                "attributs du produit avant de générer des variantes."
            )
        undeclared = [pid for pid in data.values if pid not in declared]
        if undeclared:
            names = []
            for pid in undeclared:
                prop = await self.session.get(ProductProperty, pid)
                names.append(f"« {prop.name} »" if prop else str(pid))
            raise ValueError(
                f"Attribut(s) non déclaré(s) sur ce produit : {', '.join(names)}."
            )

        # Propriétés dans l'ordre stable (position, id)
        prop_ids = sorted(data.values.keys())
        props = (await self.session.execute(
            select(ProductProperty).where(ProductProperty.id.in_(prop_ids))
        )).scalars().all()
        props.sort(key=lambda p: (p.position, p.id))
        prop_by_id = {p.id: p for p in props}

        existing = await self.list_variants(product_id)
        existing_suffixes = {v.name_suffix for v in existing}

        combos: list[list[ProductPropertyValue]] = [[]]
        for pid in [p.id for p in props]:
            prop = prop_by_id[pid]
            chosen_ids = data.values.get(pid) or []
            chosen = [v for v in prop.values if v.id in chosen_ids]
            if not chosen:
                raise ValueError(f"Aucune valeur valide pour « {prop.name} »")
            combos = [c + [v] for c in combos for v in chosen]

        created: list[ProductVariant] = []
        counter = len(existing)
        for combo in combos:
            suffix = " / ".join(v.value for v in combo)
            if suffix in existing_suffixes:
                continue
            counter += 1
            variant = ProductVariant(
                product_id=product_id,
                company_id=product.company_id,
                name_suffix=suffix,
                reference=f"{product.reference}-{counter}" if product.reference else None,
                selling_price=float(product.selling_price) if data.copy_prices and product.selling_price else None,
                purchase_price=float(product.purchase_price) if data.copy_prices and product.purchase_price else None,
                price_per_meter=float(product.price_per_meter) if data.copy_prices and product.price_per_meter else None,
            )
            for v in combo:
                variant.properties.append(
                    ProductVariantProperty(
                        property_id=v.property_id, value_id=v.id,
                        company_id=product.company_id,
                    )
                )
            self.session.add(variant)
            created.append(variant)
        await self.session.commit()

        # Première variante par défaut si aucune ne l'est
        variants = await self.list_variants(product_id)
        if variants and not any(v.is_default for v in variants):
            variants[0].is_default = True
            await self.session.commit()
        return created

    async def update_variant(
        self, variant_id: int, data: VariantUpdate
    ) -> ProductVariant | None:
        """Met à jour une variante (défaut exclusif)."""
        variant = await self.session.get(ProductVariant, variant_id)
        if variant is None:
            return None
        payload = data.model_dump(exclude_unset=True)
        if payload.get("is_default"):
            others = (await self.session.execute(
                select(ProductVariant).where(
                    ProductVariant.product_id == variant.product_id,
                    ProductVariant.id != variant_id,
                )
            )).scalars().all()
            for other in others:
                other.is_default = False
        for field, value in payload.items():
            setattr(variant, field, value)
        await self.session.commit()
        await self.session.refresh(variant)
        return variant

    async def delete_variant(self, variant_id: int) -> bool:
        variant = await self.session.get(ProductVariant, variant_id)
        if variant is None:
            return False
        await self.session.delete(variant)
        await self.session.commit()
        return True
