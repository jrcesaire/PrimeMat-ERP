/**
 * État et sérialisation du formulaire produit par onglets.
 *
 * Toute la logique de visibilité des onglets et de construction du payload est
 * pure : elle est testée sans React ni réseau.
 */
import { buildAttributesPayload } from "@/lib/catalogue";
import type {
  Product,
  ProductAttributeDraft,
  ProductPayload,
} from "@/lib/types";

export type ProductFormTab =
  | "general"
  | "attributes"
  | "sales"
  | "prices"
  | "purchases"
  | "inventory";

export interface FormRelated {
  id: number;
  name: string;
  relationType: string;
}

export interface FormPriceLine {
  label: string;
  price: number;
  minQuantity: number;
}

export interface FormSupplierLine {
  supplierId: number;
  quantity: number | null;
  unitId: number | null;
  purchasePrice: number | null;
  leadTimeDays: number | null;
  isPrimary: boolean;
}

export interface ProductFormValues {
  name: string;
  categoryId: number | null;
  productType: string;
  billingPolicy: string;
  trackInventory: boolean;
  barcode: string;
  sellingPrice: number;
  pricePerMeter: number;
  purchasePrice: number;
  unitLength: number;
  saleUnitId: number | null;
  purchaseUnitId: number | null;
  enableSales: boolean;
  enablePos: boolean;
  enableSubscriptions: boolean;
  enablePurchases: boolean;
  isShared: boolean;
  internalNotes: string;
  taxesSale: number[];
  taxesPurchase: number[];
  packaging: string;
  tags: string[];
  isPublished: boolean;
  websiteSequence: number | null;
  ecommerceCategoryIds: number[];
  ribbon: string;
  quoteDescription: string;
  ecommerceDescription: string;
  related: FormRelated[];
  priceLines: FormPriceLine[];
  suppliers: FormSupplierLine[];
  purchaseControlPolicy: string;
  purchaseDescription: string;
  weight: number | null;
  volume: number | null;
  customerLeadTimeDays: number | null;
  productionWarehouseId: number | null;
  inventoryWarehouseId: number | null;
  inventoryResponsibleId: number | null;
  receiptDescription: string;
  deliveryDescription: string;
  attributes: ProductAttributeDraft[];
  imageFile: File | null;
  imageRemoved: boolean;
}

/**
 * Formulaire produit vierge.
 *
 * Fabrique (et non constante partagée) : chaque appel retourne des tableaux et
 * objets neufs. C'est ce qui garantit qu'un nouveau produit ne récupère jamais
 * les attributs (propriétés), taxes ou lignes saisis pour le précédent —
 * même après plusieurs créations d'affilée.
 */
export function emptyProductForm(): ProductFormValues {
  return {
    name: "",
    categoryId: null,
    productType: "goods",
    billingPolicy: "ordered",
    trackInventory: false,
    barcode: "",
    sellingPrice: 0,
    pricePerMeter: 0,
    purchasePrice: 0,
    unitLength: 2.5,
    saleUnitId: null,
    purchaseUnitId: null,
    enableSales: true,
    enablePos: false,
    enableSubscriptions: false,
    enablePurchases: true,
    isShared: true,
    internalNotes: "",
    taxesSale: [],
    taxesPurchase: [],
    packaging: "",
    tags: [],
    isPublished: false,
    websiteSequence: null,
    ecommerceCategoryIds: [],
    ribbon: "",
    quoteDescription: "",
    ecommerceDescription: "",
    related: [],
    priceLines: [],
    suppliers: [],
    purchaseControlPolicy: "received",
    purchaseDescription: "",
    weight: null,
    volume: null,
    customerLeadTimeDays: null,
    productionWarehouseId: null,
    inventoryWarehouseId: null,
    inventoryResponsibleId: null,
    receiptDescription: "",
    deliveryDescription: "",
    attributes: [],
    imageFile: null,
    imageRemoved: false,
  };
}

/**
 * Valeurs par défaut — lecture seule (tests, aperçus).
 *
 * Le formulaire utilise `emptyProductForm()` pour travailler sur des objets
 * neufs ; ne jamais muter cette constante.
 */
export const EMPTY_PRODUCT_FORM: ProductFormValues = emptyProductForm();

/** Pré-remplit l'état depuis un produit existant. */
export function formValuesFromProduct(
  product: Product,
): Partial<ProductFormValues> {
  return {
    name: product.name ?? "",
    categoryId: product.category_id ?? null,
    productType: product.product_type ?? "goods",
    billingPolicy: product.billing_policy ?? "ordered",
    trackInventory: Boolean(product.track_inventory),
    barcode: product.barcode ?? "",
    sellingPrice: product.selling_price ?? 0,
    pricePerMeter: product.price_per_meter ?? 0,
    purchasePrice: product.purchase_price ?? 0,
    unitLength: product.unit_length ?? 2.5,
    saleUnitId: product.sale_unit_id ?? null,
    purchaseUnitId: product.purchase_unit_id ?? null,
    enableSales: product.enable_sales !== false,
    enablePos: Boolean(product.enable_pos),
    enableSubscriptions: Boolean(product.enable_subscriptions),
    enablePurchases: product.enable_purchases !== false,
    isShared: product.is_shared !== false,
    internalNotes: product.internal_notes ?? "",
    packaging: product.packaging ?? "",
    tags: product.tags ?? [],
    isPublished: Boolean(product.is_published),
    websiteSequence: product.website_sequence ?? null,
    ecommerceCategoryIds: product.ecommerce_category_ids ?? [],
    ribbon: product.ribbon ?? "",
    quoteDescription: product.quote_description ?? "",
    ecommerceDescription: product.ecommerce_description ?? "",
    purchaseControlPolicy: product.purchase_control_policy ?? "received",
    purchaseDescription: product.purchase_description ?? "",
    weight: product.weight ?? null,
    volume: product.volume ?? null,
    customerLeadTimeDays: product.customer_lead_time_days ?? null,
    productionWarehouseId: product.production_warehouse_id ?? null,
    inventoryWarehouseId: product.inventory_warehouse_id ?? null,
    inventoryResponsibleId: product.inventory_responsible_id ?? null,
    receiptDescription: product.receipt_description ?? "",
    deliveryDescription: product.delivery_description ?? "",
  };
}

/** Onglets visibles selon les cases de portée de l'en-tête. */
export function visibleTabs(values: ProductFormValues): ProductFormTab[] {
  const tabs: ProductFormTab[] = ["general", "attributes"];
  if (values.enableSales) tabs.push("sales", "prices");
  if (values.enablePurchases) tabs.push("purchases");
  if (values.enableSales || values.enablePurchases) tabs.push("inventory");
  return tabs;
}

export const TAB_LABELS: Record<ProductFormTab, string> = {
  general: "Informations générales",
  attributes: "Attributs & Variantes",
  sales: "Ventes",
  prices: "Prix",
  purchases: "Achats",
  inventory: "Inventaire",
};

function blankToNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

/**
 * Construit le payload API.
 *
 * ``saleMode`` provient de la catégorie (unité / mètre / dual) : seul le prix
 * pertinent est envoyé, l'autre est laissé au serveur.
 */
export function buildProductPayload(
  values: ProductFormValues,
  saleMode: "unit" | "length" | "dual",
): ProductPayload {
  const storageType =
    values.productType === "service"
      ? "service"
      : values.productType === "combo"
        ? "hybrid"
        : values.trackInventory
          ? "stockable"
          : "on_demand";

  return {
    name: values.name.trim(),
    category_id: values.categoryId,
    product_type: values.productType,
    billing_policy: values.billingPolicy,
    track_inventory:
      values.productType === "service" ? false : values.trackInventory,
    storage_type: storageType,
    barcode: values.barcode.trim() || undefined,
    selling_price: saleMode === "length" ? undefined : Number(values.sellingPrice),
    price_per_meter:
      saleMode === "unit" ? undefined : Number(values.pricePerMeter),
    unit_length: saleMode === "dual" ? Number(values.unitLength) : undefined,
    purchase_price: Number(values.purchasePrice) || 0,
    sale_unit_id: values.saleUnitId,
    purchase_unit_id: values.purchaseUnitId,
    enable_sales: values.enableSales,
    enable_pos: values.enablePos,
    enable_subscriptions: values.enableSubscriptions,
    enable_purchases: values.enablePurchases,
    is_shared: values.isShared,
    internal_notes: blankToNull(values.internalNotes),
    quote_description: blankToNull(values.quoteDescription),
    ecommerce_description: blankToNull(values.ecommerceDescription),
    purchase_description: blankToNull(values.purchaseDescription),
    receipt_description: blankToNull(values.receiptDescription),
    delivery_description: blankToNull(values.deliveryDescription),
    packaging: blankToNull(values.packaging),
    tags: values.tags,
    ecommerce_category_ids: values.ecommerceCategoryIds,
    is_published: values.isPublished,
    website_sequence: values.websiteSequence,
    ribbon: blankToNull(values.ribbon),
    purchase_control_policy: values.purchaseControlPolicy,
    weight: values.weight,
    volume: values.volume,
    customer_lead_time_days: values.customerLeadTimeDays,
    production_warehouse_id: values.productionWarehouseId,
    inventory_warehouse_id: values.inventoryWarehouseId,
    inventory_responsible_id: values.inventoryResponsibleId,
    taxes: [
      ...values.taxesSale.map((taxId) => ({
        tax_id: taxId,
        tax_type: "sale" as const,
      })),
      ...values.taxesPurchase.map((taxId) => ({
        tax_id: taxId,
        tax_type: "purchase" as const,
      })),
    ],
    related: values.related.map((item) => ({
      related_product_id: item.id,
      relation_type: item.relationType,
    })),
    price_lines: values.priceLines
      .filter((line) => line.label.trim().length > 0)
      .map((line) => ({
        label: line.label.trim(),
        price: Number(line.price) || 0,
        min_quantity: Number(line.minQuantity) || 1,
      })),
    suppliers: values.suppliers
      .filter((line) => line.supplierId > 0)
      .map((line) => ({
        supplier_id: line.supplierId,
        quantity: line.quantity,
        unit_id: line.unitId,
        purchase_price: line.purchasePrice,
        lead_time_days: line.leadTimeDays,
        is_primary: line.isPrimary,
      })),
    product_attributes: buildAttributesPayload(values.attributes),
  };
}
