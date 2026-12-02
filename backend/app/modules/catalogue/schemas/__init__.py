"""Schémas du module Catalogue (produits, catégories, unités, tôles BAC)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ProductBase(BaseModel):
    """Champs communs d'un produit."""

    model_config = ConfigDict(from_attributes=True)

    reference: str
    barcode: str | None = None
    name: str
    description: str | None = None
    category_id: int | None = None
    brand: str | None = None
    storage_type: str = "stockable"
    purchase_unit_id: int | None = None
    sale_unit_id: int | None = None
    conversion_factor: float = 1.0
    sell_by_length: bool = False
    unit_length: float | None = None
    price_per_meter: float | None = None
    purchase_price: float | None = None
    selling_price: float | None = None
    margin_percent: float | None = None
    tax_id: int | None = None
    lead_time_days: int | None = None
    reorder_point: float | None = None
    primary_supplier_id: int | None = None
    status: str = "draft"
    attributes: dict[str, Any] = Field(default_factory=dict)

    # Onglets du formulaire produit
    product_type: str = "goods"
    billing_policy: str = "ordered"
    track_inventory: bool = False
    enable_sales: bool = True
    enable_pos: bool = False
    enable_subscriptions: bool = False
    enable_purchases: bool = True
    is_shared: bool = True
    internal_notes: str | None = None
    quote_description: str | None = None
    ecommerce_description: str | None = None
    purchase_description: str | None = None
    receipt_description: str | None = None
    delivery_description: str | None = None
    packaging: str | None = None
    tags: list[str] = Field(default_factory=list)
    ecommerce_category_ids: list[int] = Field(default_factory=list)
    is_published: bool = False
    website_sequence: int | None = None
    ribbon: str | None = None
    purchase_control_policy: str = "received"
    weight: float | None = None
    volume: float | None = None
    customer_lead_time_days: int | None = None
    production_warehouse_id: int | None = None
    inventory_warehouse_id: int | None = None
    inventory_responsible_id: int | None = None


class ProductAttributeInput(BaseModel):
    """Attribut déclaré à la création ou à l'édition d'un produit.

    - ``property_id`` cible une propriété existante de la bibliothèque ;
    - à défaut, ``name`` est résolu sans accents ni casse : la propriété est
      réutilisée si elle existe, créée sinon ;
    - ``values`` enrichit la propriété de façon idempotente (une valeur déjà
      présente n'est pas dupliquée).

    La propriété est une donnée **d'entreprise** : la déclarer sur un produit
    ne l'applique jamais aux autres.
    """

    property_id: int | None = None
    name: str | None = None
    values: list[str] = Field(default_factory=list)


class ProductTaxInput(BaseModel):
    """Taxe appliquée au produit (vente ou achat)."""

    tax_id: int
    tax_type: str = "sale"


class ProductRelatedInput(BaseModel):
    """Produit lié (optionnel, accessoire ou alternative)."""

    related_product_id: int
    relation_type: str = "optional"


class ProductPriceLineInput(BaseModel):
    """Ligne de liste de prix du produit."""

    label: str = ""
    price: float = 0
    min_quantity: float = 1


class ProductSupplierInput(BaseModel):
    """Fournisseur du produit (quantité, unité, prix, délai)."""

    supplier_id: int
    quantity: float | None = None
    unit_id: int | None = None
    purchase_price: float | None = None
    lead_time_days: int | None = None
    is_primary: bool = False


class ProductCreate(ProductBase):
    """Création de produit — référence auto-générée si absente.

    ``product_attributes`` évite un second appel : les axes déclarés sont
    créés/rattachés dans la même transaction que le produit.
    """

    reference: str | None = None  # type: ignore[assignment]
    product_attributes: list[ProductAttributeInput] = Field(default_factory=list)
    taxes: list[ProductTaxInput] = Field(default_factory=list)
    related: list[ProductRelatedInput] = Field(default_factory=list)
    price_lines: list[ProductPriceLineInput] = Field(default_factory=list)
    suppliers: list[ProductSupplierInput] = Field(default_factory=list)


class ProductUpdate(BaseModel):
    """Mise à jour partielle d'un produit.

    Les champs de prix sont résolus avec le mode de vente de la catégorie : un
    produit « au mètre » ne peut pas recevoir un prix à l'unité, et inversement.
    """

    reference: str | None = None
    barcode: str | None = None
    name: str | None = None
    description: str | None = None
    category_id: int | None = None
    brand: str | None = None
    storage_type: str | None = None
    selling_price: float | None = None
    purchase_price: float | None = None
    price_per_meter: float | None = None
    unit_length: float | None = None
    purchase_unit_id: int | None = None
    sale_unit_id: int | None = None
    conversion_factor: float | None = None
    tax_id: int | None = None
    lead_time_days: int | None = None
    reorder_point: float | None = None
    #: Remplace les attributs déclarés quand le champ est fourni.
    product_attributes: list[ProductAttributeInput] | None = None

    product_type: str | None = None
    billing_policy: str | None = None
    track_inventory: bool | None = None
    enable_sales: bool | None = None
    enable_pos: bool | None = None
    enable_subscriptions: bool | None = None
    enable_purchases: bool | None = None
    is_shared: bool | None = None
    internal_notes: str | None = None
    quote_description: str | None = None
    ecommerce_description: str | None = None
    purchase_description: str | None = None
    receipt_description: str | None = None
    delivery_description: str | None = None
    packaging: str | None = None
    tags: list[str] | None = None
    ecommerce_category_ids: list[int] | None = None
    is_published: bool | None = None
    website_sequence: int | None = None
    ribbon: str | None = None
    purchase_control_policy: str | None = None
    weight: float | None = None
    volume: float | None = None
    customer_lead_time_days: int | None = None
    production_warehouse_id: int | None = None
    inventory_warehouse_id: int | None = None
    inventory_responsible_id: int | None = None

    taxes: list[ProductTaxInput] | None = None
    related: list[ProductRelatedInput] | None = None
    price_lines: list[ProductPriceLineInput] | None = None
    suppliers: list[ProductSupplierInput] | None = None


class ProductRead(ProductBase):
    """Produit tel que retourné par l'API."""

    id: int
    company_id: int
    #: Établissement propriétaire d'une surcharge locale (``None`` = socle).
    agency_id: int | None = None
    #: Ligne socle d'origine lorsqu'il s'agit d'une surcharge locale (D-06).
    override_of_id: int | None = None
    sale_mode: str = "unit"      # mode effectif résolu depuis la catégorie
    is_bac_sheet: bool = False   # vrai si vendu au mètre linéaire
    variants_count: int = 0
    #: Clé de stockage de l'image principale (None si le produit n'en a pas).
    image_key: str | None = None
    image_content_type: str | None = None
    created_at: datetime
    updated_at: datetime


class ProductCategoryCreate(BaseModel):
    name: str
    code: str | None = None
    description: str | None = None
    parent_id: int | None = None
    sale_mode: str = "unit"  # unit | length | dual


class ProductCategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str | None = None
    description: str | None = None
    parent_id: int | None = None
    sale_mode: str = "unit"
    is_active: bool
    company_id: int


class CategoryTreeNode(ProductCategoryRead):
    """Nœud de l'arborescence des catégories (mode effectif résolu)."""

    resolved_sale_mode: str = "unit"
    sells_by_length: bool = False
    children: list["CategoryTreeNode"] = Field(default_factory=list)


class ProductUnitCreate(BaseModel):
    name: str
    code: str
    symbol: str | None = None


class ProductUnitRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    symbol: str | None = None
    is_active: bool
    company_id: int


class UnitConversionCreate(BaseModel):
    from_unit_id: int
    to_unit_id: int
    factor: float


class UnitConversionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_unit_id: int
    to_unit_id: int
    factor: float


class BACCutCreate(BaseModel):
    quantity: float = 1
    length: float
    unit_price: float | None = None


class BACCutRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    quantity: float
    length: float
    unit_price: float | None = None
    total_length: float
    subtotal: float


class BACSheetCreate(BaseModel):
    product_id: int
    profile: str | None = None
    material: str | None = None
    thickness: float | None = None
    useful_width: float | None = None
    total_width: float | None = None
    color: str | None = None
    finish: str | None = None
    standard_length: float | None = None
    unit_measure: str = "m"
    unit_cost: float | None = None
    unit_price: float | None = None
    supplier_id: int | None = None
    cuts: list[BACCutCreate] = Field(default_factory=list)


class BACSheetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    profile: str | None = None
    material: str | None = None
    thickness: float | None = None
    useful_width: float | None = None
    total_width: float | None = None
    color: str | None = None
    finish: str | None = None
    standard_length: float | None = None
    unit_measure: str
    unit_cost: float | None = None
    unit_price: float | None = None
    cuts: list[BACCutRead] = Field(default_factory=list)

# ------------------------------------------------------------------ #
# Variantes de produits — propriétés, valeurs, variantes
# ------------------------------------------------------------------ #
class PropertyValueRead(BaseModel):
    """Valeur d'une propriété (ex. Rouge)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    value: str
    position: int = 0
    #: Ecarts de prix appliques au produit de base (lot variantes).
    price_delta: float = 0
    price_per_meter_delta: float = 0
    purchase_price_delta: float = 0


class PropertyCreate(BaseModel):
    """Création d'une propriété (ex. Couleur) avec valeurs initiales."""

    name: str
    values: list[str] = Field(default_factory=list)


class PropertyRead(BaseModel):
    """Propriété et ses valeurs possibles."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    position: int = 0
    is_active: bool = True
    values: list[PropertyValueRead] = Field(default_factory=list)


class PropertyValueCreate(BaseModel):
    """Ajout d'une valeur sur une propriété existante."""

    value: str


class VariantPropertyRead(BaseModel):
    """(Propriété, valeur) d'une variante."""

    model_config = ConfigDict(from_attributes=True)

    property_id: int
    property_name: str
    value_id: int
    value: str


class VariantRead(BaseModel):
    """Variante d'un produit."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    reference: str | None = None
    name_suffix: str
    selling_price: float | None = None
    purchase_price: float | None = None
    price_per_meter: float | None = None
    is_default: bool = False
    is_active: bool = True
    properties: list[VariantPropertyRead] = Field(default_factory=list)


class VariantGenerate(BaseModel):
    """Génération des variantes — valeurs choisies par propriété.

    ``values`` : {property_id: [value_ids]} — le produit cartésien des
    valeurs crée les variantes (idempotent : les combinaisons existantes
    sont ignorées).
    """

    values: dict[int, list[int]] = Field(default_factory=dict)
    copy_prices: bool = True


class VariantUpdate(BaseModel):
    """Mise à jour partielle d'une variante."""

    reference: str | None = None
    selling_price: float | None = None
    purchase_price: float | None = None
    price_per_meter: float | None = None
    is_active: bool | None = None
    is_default: bool | None = None


# ------------------------------------------------------------------ #
# Variantes de produits — propriétés, valeurs, variantes
# ------------------------------------------------------------------ #
class PropertyValueRead(BaseModel):
    """Valeur d'une propriété (ex. Rouge)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    value: str
    position: int = 0
    #: Ecarts de prix appliques au produit de base (lot variantes).
    price_delta: float = 0
    price_per_meter_delta: float = 0
    purchase_price_delta: float = 0


class PropertyCreate(BaseModel):
    """Création d'une propriété (ex. Couleur) avec valeurs initiales."""

    name: str
    values: list[str] = Field(default_factory=list)


class PropertyRead(BaseModel):
    """Propriété et ses valeurs possibles."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    position: int = 0
    is_active: bool = True
    values: list[PropertyValueRead] = Field(default_factory=list)


class PropertyValueCreate(BaseModel):
    """Ajout d'une valeur sur une propriété existante."""

    value: str


class VariantPropertyRead(BaseModel):
    """(Propriété, valeur) d'une variante."""

    property_id: int
    property_name: str
    value_id: int
    value: str


class VariantRead(BaseModel):
    """Variante d'un produit."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    reference: str | None = None
    name_suffix: str
    selling_price: float | None = None
    purchase_price: float | None = None
    price_per_meter: float | None = None
    is_default: bool = False
    is_active: bool = True
    properties: list[VariantPropertyRead] = Field(default_factory=list)


class VariantGenerate(BaseModel):
    """Génération des variantes — valeurs choisies par propriété.

    ``values`` : {property_id: [value_ids]} — le produit cartésien des
    valeurs crée les variantes (idempotent : les combinaisons existantes
    sont ignorées).
    """

    values: dict[int, list[int]] = Field(default_factory=dict)
    copy_prices: bool = True


class VariantUpdate(BaseModel):
    """Mise à jour partielle d'une variante."""

    reference: str | None = None
    selling_price: float | None = None
    purchase_price: float | None = None
    price_per_meter: float | None = None
    is_active: bool | None = None
    is_default: bool | None = None


# ------------------------------------------------------------------ #
# Attributs déclarés d'un produit — axes de variation et écarts de prix
# ------------------------------------------------------------------ #
class AttributeValueRead(BaseModel):
    """Valeur d'attribut avec son impact tarifaire."""

    id: int
    value: str
    price_delta: float = 0
    price_per_meter_delta: float = 0
    purchase_price_delta: float = 0


class AttributeRead(BaseModel):
    """Attribut déclaré sur un produit (ex. Épaisseur) et ses valeurs."""

    property_id: int
    name: str
    position: int = 0
    values: list[AttributeValueRead] = Field(default_factory=list)


class ProductAttributesUpdate(BaseModel):
    """Déclaration des attributs d'un produit (remplace la sélection).

    - ``property_ids`` : sélection de propriétés existantes (rétro-compatible) ;
    - ``attributes``  : forme enrichie (propriété existante ou nom à créer,
      avec valeurs) utilisée par le formulaire produit.
    """

    property_ids: list[int] = Field(default_factory=list)
    attributes: list[ProductAttributeInput] | None = None


class PropertyValueUpdate(BaseModel):
    """Mise à jour d'une valeur : libellé et/ou écarts de prix."""

    value: str | None = None
    price_delta: float | None = None
    price_per_meter_delta: float | None = None
    purchase_price_delta: float | None = None


# ------------------------------------------------------------------ #
# Réglages du catalogue — propriétés et unités de mesure
# ------------------------------------------------------------------ #
class PropertyUpdate(BaseModel):
    """Mise à jour d'une propriété (bibliothèque d'entreprise)."""

    name: str | None = None
    position: int | None = None
    is_active: bool | None = None


class ProductUnitUpdate(BaseModel):
    """Mise à jour d'une unité de mesure."""

    name: str | None = None
    code: str | None = None
    symbol: str | None = None
    is_active: bool | None = None


# ------------------------------------------------------------------ #
# Onglets du formulaire produit — lectures dédiées
# ------------------------------------------------------------------ #
class ProductTaxRead(BaseModel):
    """Taxe liée à un produit."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tax_id: int
    tax_type: str


class ProductRelatedRead(BaseModel):
    """Produit lié."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    related_product_id: int
    related_name: str | None = None
    relation_type: str


class ProductPriceLineRead(BaseModel):
    """Ligne de liste de prix du produit."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    price: float
    min_quantity: float
    position: int = 0


class ProductSupplierRead(BaseModel):
    """Fournisseur du produit."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    supplier_id: int
    quantity: float | None = None
    unit_id: int | None = None
    purchase_price: float | None = None
    lead_time_days: int | None = None
    is_primary: bool = False
    is_active: bool = True

