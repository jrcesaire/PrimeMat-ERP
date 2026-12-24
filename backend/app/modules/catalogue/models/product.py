"""Modèles Produit, Catégorie, Unité et Conversion."""
from __future__ import annotations

from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, MappedColumn, relationship
from sqlalchemy import select

from app.core.database import AgencyMixin, Base, TenantMixin
from app.shared.enums import DocumentStatus, ProductType, SaleMode


class ProductCategory(Base, TenantMixin):
    """Catégorie de produit (Ciment, Fer, Tôles...).

    ``sale_mode`` définit le mode de vente des produits de la catégorie :

    - ``unit``   : vendus à l'unité (défaut)
    - ``length`` : vendus au mètre linéaire (tôles BAC)
    - ``dual``   : au ml OU à la pièce de longueur standard (accessoires)

    Les sous-catégories héritent du mode de leur parent.
    """

    name: Mapped[str] = MappedColumn(String(100), nullable=False)
    code: Mapped[str | None] = MappedColumn(String(20), index=True)
    description: Mapped[str | None] = MappedColumn(String(500))
    parent_id: Mapped[int | None] = MappedColumn(
        Integer, ForeignKey("product_categories.id"), nullable=True
    )
    sale_mode: Mapped[str] = MappedColumn(
        String(10), default=SaleMode.UNIT.value, nullable=False
    )
    is_active: Mapped[bool] = MappedColumn(Boolean, default=True)

    # Jamais chargée d'office : lister les catégories chargeait tout le catalogue.
    products: Mapped[list["Product"]] = relationship(
        "Product", back_populates="category", lazy="select"
    )
    children: Mapped[list["ProductCategory"]] = relationship(
        "ProductCategory",
        back_populates="parent",
        lazy="selectin",
    )
    parent: Mapped["ProductCategory | None"] = relationship(
        "ProductCategory",
        back_populates="children",
        remote_side="ProductCategory.id",
    )

    async def resolve_sale_mode(self, session=None) -> SaleMode:
        """Résout le mode de vente effectif en remontant les ancêtres.

        La première catégorie de la chaîne (self → racine) portant un mode
        non-unitaire (length/dual) le définit ; sinon ``unit``.
        """
        current: ProductCategory | None = self
        depth = 0
        while current is not None and depth < 10:  # garde-fou anti-boucle
            try:
                mode = SaleMode(current.sale_mode or SaleMode.UNIT.value)
            except ValueError:
                mode = SaleMode.UNIT
            if mode != SaleMode.UNIT:
                return mode
            if current.parent_id is None:
                return SaleMode.UNIT
            if session is not None:
                current = await session.get(ProductCategory, current.parent_id)
            else:
                current = await ProductCategory.get_by_id(current.parent_id)
            depth += 1
        return SaleMode.UNIT

    @classmethod
    async def get_by_id(cls, category_id: int) -> "ProductCategory | None":
        from app.core.database import AsyncSessionLocal

        async with AsyncSessionLocal() as session:
            return await session.get(cls, category_id)

    def __repr__(self) -> str:
        return f"<ProductCategory {self.code or self.name}>"


class ProductUnit(Base, TenantMixin):
    """Unité de mesure (sac, pièce, barre, mètre, kg, litre, rouleau...).

    Le code est unique **par entreprise** : deux unités « SAC » dans la même
    société rendraient le sélecteur du formulaire produit ambigu.
    """

    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_product_unit_company_code"),
    )

    name: Mapped[str] = MappedColumn(String(50), nullable=False)
    code: Mapped[str] = MappedColumn(String(10), nullable=False, index=True)
    symbol: Mapped[str | None] = MappedColumn(String(10))
    is_active: Mapped[bool] = MappedColumn(Boolean, default=True)

    def __repr__(self) -> str:
        return f"<ProductUnit {self.code}>"


class UnitConversion(Base, TenantMixin):
    """Conversion entre unités (1 palette = 50 sacs, 1 rouleau = 100 mètres)."""

    from_unit_id: Mapped[int] = MappedColumn(
        ForeignKey("product_units.id"), nullable=False
    )
    to_unit_id: Mapped[int] = MappedColumn(
        ForeignKey("product_units.id"), nullable=False
    )
    factor: Mapped[float] = MappedColumn(Numeric(20, 8), nullable=False)

    from_unit: Mapped["ProductUnit"] = relationship(
        "ProductUnit", foreign_keys=[from_unit_id], lazy="selectin"
    )
    to_unit: Mapped["ProductUnit"] = relationship(
        "ProductUnit", foreign_keys=[to_unit_id], lazy="selectin"
    )
class Product(Base, TenantMixin, AgencyMixin):
    """
    Produit du catalogue.

    Types de produits : ``STOCKABLE``, ``NON_STOCKABLE``, ``HYBRIDE``, ``SERVICE``.
    Pour les tôles BAC : ``sell_by_length`` active la segmentation par longueur.

    Socle partagé : ``agency_id`` reste ``NULL`` pour la version groupe. Une
    modification faite depuis un établissement crée une **surcharge locale**
    (``override_of_id``) sans altérer la ligne partagée (D-06).
    """

    #: Ligne socle surchargée par cet établissement (``NULL`` = ligne de socle).
    override_of_id: Mapped[int | None] = MappedColumn(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=True, index=True
    )

    #: Socle partagé : aucune estampille automatique à la création (D-06).
    __agency_socle__ = True

    reference: Mapped[str] = MappedColumn(String(50), nullable=False, index=True)
    barcode: Mapped[str | None] = MappedColumn(String(50), index=True)
    name: Mapped[str] = MappedColumn(String(200), nullable=False)
    description: Mapped[str | None] = MappedColumn(String(1000))

    category_id: Mapped[int | None] = MappedColumn(
        ForeignKey("product_categories.id"), nullable=True
    )
    category: Mapped["ProductCategory | None"] = relationship(
        "ProductCategory", back_populates="products"
    )

    brand: Mapped[str | None] = MappedColumn(String(100))
    storage_type: Mapped[str] = MappedColumn(
        String(20), default=ProductType.STOCKABLE.value, index=True
    )

    purchase_unit_id: Mapped[int | None] = MappedColumn(
        ForeignKey("product_units.id"), nullable=True
    )
    sale_unit_id: Mapped[int | None] = MappedColumn(
        ForeignKey("product_units.id"), nullable=True
    )
    conversion_factor: Mapped[float] = MappedColumn(Numeric(10, 6), default=1)

    # Segmentation longueur (tôles BAC)
    sell_by_length: Mapped[bool] = MappedColumn(Boolean, default=False)
    sale_mode: Mapped[str] = MappedColumn(
        String(10), default=SaleMode.UNIT.value, index=True
    )
    unit_length: Mapped[float | None] = MappedColumn(Numeric(10, 4))
    price_per_meter: Mapped[float | None] = MappedColumn(Numeric(10, 4))

    @property
    def is_bac_sheet(self) -> bool:
        """Vrai si le produit se vend au mètre linéaire (tôle BAC ou dual)."""
        return bool(self.sell_by_length)

    # Prix
    purchase_price: Mapped[float | None] = MappedColumn(Numeric(12, 4))
    selling_price: Mapped[float | None] = MappedColumn(Numeric(12, 4))
    margin_percent: Mapped[float | None] = MappedColumn(Numeric(6, 2))
    tax_id: Mapped[int | None] = MappedColumn(ForeignKey("taxes.id"), nullable=True)

    # Approvisionnement
    lead_time_days: Mapped[int | None] = MappedColumn(Integer)
    reorder_point: Mapped[float | None] = MappedColumn(Numeric(12, 4))
    reorder_quantity: Mapped[float | None] = MappedColumn(Numeric(12, 4))

    primary_supplier_id: Mapped[int | None] = MappedColumn(
        ForeignKey("partners.id"), nullable=True
    )

    # Divers
    status: Mapped[str] = MappedColumn(String(20), default=DocumentStatus.DRAFT.value)
    attributes: Mapped[dict[str, Any]] = MappedColumn(JSON, default=dict)

    # ------------------------------------------------------------------ #
    # Formulaire produit par onglets
    # ------------------------------------------------------------------ #
    #: Biens / Service / Combo — distinct du comportement de stock.
    product_type: Mapped[str] = MappedColumn(String(10), default="goods", index=True)
    #: Quantités commandées ou reçues.
    billing_policy: Mapped[str] = MappedColumn(String(10), default="ordered")
    track_inventory: Mapped[bool] = MappedColumn(Boolean, default=False)
    #: Portée du produit (cases à cocher de l'en-tête).
    enable_sales: Mapped[bool] = MappedColumn(Boolean, default=True)
    enable_pos: Mapped[bool] = MappedColumn(Boolean, default=False)
    enable_subscriptions: Mapped[bool] = MappedColumn(Boolean, default=False)
    enable_purchases: Mapped[bool] = MappedColumn(Boolean, default=True)
    #: Visible pour toutes les sociétés du groupe.
    is_shared: Mapped[bool] = MappedColumn(Boolean, default=True)

    #: Notes et descriptions par usage.
    internal_notes: Mapped[str | None] = MappedColumn(Text)
    quote_description: Mapped[str | None] = MappedColumn(Text)
    ecommerce_description: Mapped[str | None] = MappedColumn(Text)
    purchase_description: Mapped[str | None] = MappedColumn(Text)
    receipt_description: Mapped[str | None] = MappedColumn(Text)
    delivery_description: Mapped[str | None] = MappedColumn(Text)

    #: Boutique e-commerce.
    packaging: Mapped[str | None] = MappedColumn(String(100))
    tags: Mapped[list[str]] = MappedColumn(JSON, default=list)
    ecommerce_category_ids: Mapped[list[int]] = MappedColumn(JSON, default=list)
    is_published: Mapped[bool] = MappedColumn(Boolean, default=False)
    website_sequence: Mapped[int | None] = MappedColumn(Integer)
    ribbon: Mapped[str | None] = MappedColumn(String(100))

    #: Achats : contrôle des factures fournisseurs.
    purchase_control_policy: Mapped[str] = MappedColumn(String(10), default="received")

    #: Inventaire / logistique.
    weight: Mapped[float | None] = MappedColumn(Numeric(12, 4))
    volume: Mapped[float | None] = MappedColumn(Numeric(12, 4))
    customer_lead_time_days: Mapped[int | None] = MappedColumn(Integer)
    production_warehouse_id: Mapped[int | None] = MappedColumn(
        ForeignKey("warehouses.id"), nullable=True
    )
    inventory_warehouse_id: Mapped[int | None] = MappedColumn(
        ForeignKey("warehouses.id"), nullable=True
    )
    inventory_responsible_id: Mapped[int | None] = MappedColumn(
        ForeignKey("users.id"), nullable=True
    )

    # Image principale (miniature des tuiles du catalogue).
    # La clé pointe un objet du stockage configuré (local ou S3) ; le type MIME
    # est mémorisé pour resservir le fichier sans le relire.
    image_key: Mapped[str | None] = MappedColumn(String(255))
    image_content_type: Mapped[str | None] = MappedColumn(String(50))

    # Relations
    supplier_links: Mapped[list["ProductSupplier"]] = relationship(
        "ProductSupplier",
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # Variantes (propriétés + valeurs => combinaisons vendables)
    variants: Mapped[list["ProductVariant"]] = relationship(
        "ProductVariant",
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # Attributs déclarés : axes de variation autorisés sur CE produit.
    # Un produit sans lien n'a structurellement aucun attribut.
    property_links: Mapped[list["ProductPropertyLink"]] = relationship(
        "ProductPropertyLink",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="ProductPropertyLink.position, ProductPropertyLink.id",
    )

    # Onglets du formulaire : taxes, produits liés, lignes de prix.
    tax_links: Mapped[list["ProductTaxLink"]] = relationship(
        "ProductTaxLink",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    related_links: Mapped[list["ProductRelatedLink"]] = relationship(
        "ProductRelatedLink",
        cascade="all, delete-orphan",
        lazy="selectin",
        foreign_keys="ProductRelatedLink.product_id",
    )
    price_lines: Mapped[list["ProductPriceLine"]] = relationship(
        "ProductPriceLine",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="ProductPriceLine.position, ProductPriceLine.id",
    )

    @property
    def variants_count(self) -> int:
        return len(self.variants)

    def __repr__(self) -> str:
        return f"<Product {self.reference} - {self.name}>"


product_units_link = Table(
    "product_units_link",
    Base.metadata,
    Column(
        "product_id", Integer,
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True,
    ),
    Column(
        "unit_id", Integer,
        ForeignKey("product_units.id", ondelete="CASCADE"), primary_key=True,
    ),
)


class ProductSupplier(Base, TenantMixin):
    """
    Relation Produit <-> Fournisseur.

    - prix d'achat spécifique
    - fournisseur principal / alternatif
    - délai d'approvisionnement
    """

    product_id: Mapped[int] = MappedColumn(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    supplier_id: Mapped[int] = MappedColumn(
        ForeignKey("partners.id", ondelete="CASCADE"), nullable=False
    )
    is_primary: Mapped[bool] = MappedColumn(Boolean, default=False)
    purchase_price: Mapped[float | None] = MappedColumn(Numeric(12, 4))
    quantity: Mapped[float | None] = MappedColumn(Numeric(12, 4))
    unit_id: Mapped[int | None] = MappedColumn(
        ForeignKey("product_units.id"), nullable=True
    )
    lead_time_days: Mapped[int | None] = MappedColumn(Integer)
    is_active: Mapped[bool] = MappedColumn(Boolean, default=True)

    product: Mapped["Product"] = relationship("Product", back_populates="supplier_links")
    supplier: Mapped["Partner"] = relationship("Partner", lazy="selectin")
    unit: Mapped["ProductUnit | None"] = relationship("ProductUnit", lazy="selectin")

    def __repr__(self) -> str:
        return f"<ProductSupplier product={self.product_id} supplier={self.supplier_id}>"


class ProductTaxLink(Base, TenantMixin):
    """Taxe appliquée à un produit, à la vente ou à l'achat."""

    __tablename__ = "product_taxes"
    __table_args__ = (
        UniqueConstraint(
            "product_id", "tax_id", "tax_type", name="uq_product_tax"
        ),
    )

    product_id: Mapped[int] = MappedColumn(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tax_id: Mapped[int] = MappedColumn(
        ForeignKey("taxes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tax_type: Mapped[str] = MappedColumn(String(10), default="sale", nullable=False)


class ProductRelatedLink(Base, TenantMixin):
    """Produit lié : optionnel, accessoire ou alternative."""

    __tablename__ = "product_related"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "related_product_id",
            "relation_type",
            name="uq_product_related",
        ),
    )

    product_id: Mapped[int] = MappedColumn(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    related_product_id: Mapped[int] = MappedColumn(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relation_type: Mapped[str] = MappedColumn(
        String(20), default="optional", nullable=False
    )

    related_product: Mapped["Product"] = relationship(
        "Product",
        foreign_keys="ProductRelatedLink.related_product_id",
        lazy="selectin",
    )

    @property
    def related_name(self) -> str | None:
        return self.related_product.name if self.related_product else None


class ProductPriceLine(Base):
    """Ligne de liste de prix propre au produit (prix, quantité minimale)."""

    __tablename__ = "product_price_lines"

    id: Mapped[int] = MappedColumn(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = MappedColumn(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = MappedColumn(String(100), nullable=False)
    price: Mapped[float] = MappedColumn(Numeric(12, 4), default=0, nullable=False)
    min_quantity: Mapped[float] = MappedColumn(
        Numeric(12, 4), default=1, nullable=False
    )
    position: Mapped[int] = MappedColumn(Integer, default=0, nullable=False)