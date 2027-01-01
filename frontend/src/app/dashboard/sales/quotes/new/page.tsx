/**
 * Devis / Commande — formulaire façon Odoo, sur toute la largeur de l'écran.
 *
 * - Barre d'actions contextuelle + barre de statut en chevrons
 * - Champs en 2 colonnes (client/adresses | dates/conditions)
 * - Onglets : Lignes · Autres informations · Notes
 * - Tableau de lignes dense avec coupes BAC en sous-lignes dépliables
 * - Remise par ligne, remise globale et TVA — totaux HT / TVA / Total
 */
"use client";
import { findSocleRow } from "@/lib/socle";
import { NumberInput } from "@/components/ui/number-input";
import { confirmCancelQuoteOptions, useConfirm } from "@/components/ui/confirm";
import { FormPage } from "@/components/ui/form-screen";

import { Suspense, Fragment, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import {
  Plus,
  Trash2,
  Scissors,
  Printer,
  CheckCircle2,
  ChevronRight,
  ReceiptText,
  Send,
  Pencil,
  AlignLeft,
  Ban,
  Undo2,
  Heading,
  ShoppingCart,
  Save,
  Truck,
} from "lucide-react";
import { Notice } from "@/components/ui/notice";
import { useLeaveGuard } from "@/lib/leave-guard";
import { DocumentHistoryPanel } from "@/components/documents/document-history";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useProducts } from "@/hooks/useCatalogue";
import {
  usePartners,
  useSites,
} from "@/hooks/useCRM";
import {
  SALES_KEYS,
  useCreateQuote,
  useCancelQuote,
  useConfirmQuote,
  useQuoteBackToDraft,
  useOrder,
  useQuoteOrder,
  useQuote,
  useUpdateOrder,
  useUpdateQuote,
} from "@/hooks/useSales";
import {
  useCreateInvoiceFromQuote,
  useOrderInvoices,
} from "@/hooks/useOperations";
import { useCurrentUser, usePermission } from "@/hooks/useAuth";
import { useCreateOrderFromQuote, useQuotePurchaseOrder } from "@/hooks/usePurchases";
import { PurchaseOrderPdfScreen } from "@/components/purchases/purchase-order-pdf-screen";
import { type QuoteShare, useQuoteShare } from "@/hooks/useQuoteShare";
import { useSalespersons } from "@/hooks/useUsers";
import { ClientAutocomplete } from "@/components/crm/client-autocomplete";
import { ShareQuoteScreen } from "@/components/documents/share-quote-screen";
import { ProductPicker } from "@/components/sales/product-picker";
import { SectionTitleRow, SectionTotalRow } from "@/components/sales/section-rows";
import type { AttributeSelection } from "@/components/sales/variant-picker";
import { ProductConfigScreen } from "@/components/sales/product-config-screen";
import { ShippingScreen } from "@/components/sales/shipping-screen";
import { printOrder, printQuote } from "@/lib/api/pdf";
import {
  CreditOverrideDeclined,
  useCreditOverride,
} from "@/hooks/useCreditOverride";
import { handleApiError } from "@/lib/api/client";
import { partnerBillingAddress } from "@/lib/crm-address";
import { resolveShipping, shippingSummary } from "@/lib/quote-shipping";
import {
  documentSections,
  insertInSection,
  removeSectionedLine,
  sectionNames,
  sectionStarts,
} from "@/lib/document-sections";
import { lineTotals } from "@/lib/sales-lines";
import { cn, formatCurrency, formatDate, formatNumber, StatusBadge } from "@/lib/utils";
import type { Partner, Product, PurchaseOrder } from "@/lib/types";
import {
  CutsEditor,
  type LineState,
} from "@/components/sales/line-editors";

let lineKey = 1;

function emptyLine(): LineState {
  return {
    key: lineKey++,
    product_id: null,
    variant_id: null,
    variant_name: null,
    variant_value_ids: [],
    description: "",
    sell_by_length: false,
    standard_piece: false,
    quantity: 1,
    unit_price: 0,
    discount_percent: 0,
    cuts: [{ key: Date.now(), quantity: 1, length: 0 }],
  };
}

/** Totaux d'une ligne — calcul partagé avec l'éditeur de facture. */

/**
 * Message d'erreur lisible pour l'utilisateur : le `detail` FastAPI quand il
 * existe, sinon un texte exploitable. Sans cela, un 500 — dont le corps est du
 * texte brut « Internal Server Error », sans champ `detail` — n'affichait que
 * « Request failed with status code 500 », sans aucun indice sur la cause.
 */
function describeError(err: unknown, fallback: string): string {
  const { message, status } = handleApiError(err);
  if (!message) return fallback;
  if (status && status >= 500) {
    return `${message} — erreur serveur (HTTP ${status}). ${fallback}`;
  }
  return message;
}

const PAYMENT_TERMS = [
  "Immédiat",
  "À la commande",
  "7 jours",
  "15 jours",
  "30 jours",
  "45 jours",
  "60 jours",
];

/** Date ISO (YYYY-MM-DD) + 1 mois — jour clampé (31/01 → 28/02). */
function addOneMonthISO(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  if (!y || !m || !d) return "";
  const nextY = m === 12 ? y + 1 : y;
  const nextM = m === 12 ? 1 : m + 1;
  const lastDay = new Date(Date.UTC(nextY, nextM, 0)).getUTCDate();
  return `${nextY}-${String(nextM).padStart(2, "0")}-${String(
    Math.min(d, lastDay)
  ).padStart(2, "0")}`;
}

export default function NewQuotePage() {
  return (
    <Suspense fallback={null}>
      <NewQuotePageInner />
    </Suspense>
  );
}

/** Accord donné par le client depuis le lien public. */
function OnlineAgreement({ share, confirmed }: { share: QuoteShare; confirmed: boolean }) {
  const who = `${share.accepted_name}, le ${formatDate(share.accepted_at)}`;
  const [tone, text] = confirmed
    ? ["border-success/35 bg-success-soft text-success", `Validé en ligne par ${who}.`]
    : share.accepted_current
      ? [
          "border-warning/35 bg-warning-soft text-warning",
          `Validé en ligne par ${who}. À confirmer ici${
            share.blocked_reason ? ` : ${share.blocked_reason}` : "."
          }`,
        ]
      : [
          "border-warning/35 bg-warning-soft text-warning",
          `Validé en ligne par ${who}, puis modifié : partagez-le à nouveau pour un nouvel accord.`,
        ];
  return (
    <div role="status" className={`rounded-control border px-4 py-2 text-body ${tone}`}>
      {text}
    </div>
  );
}

function NewQuotePageInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const editId = Number(searchParams.get("id")) || null; // devis
  const editOrderId = Number(searchParams.get("orderId")) || null; // commande
  const editingOrder = !!editOrderId;

  const { data: partners = [] } = usePartners();
  const { data: sites = [] } = useSites();
  const { data: products = [], isLoading: loadingProducts } = useProducts();
  const confirm = useConfirm();
  const createQuote = useCreateQuote();
  const updateQuote = useUpdateQuote();
  const updateOrder = useUpdateOrder();
  const confirmQuote = useConfirmQuote();
  const cancelQuote = useCancelQuote();
  const quoteBackToDraft = useQuoteBackToDraft();
  const withCreditOverride = useCreditOverride();
  const { data: existingQuote, dataUpdatedAt: quoteReadAt } = useQuote(editId ?? 0);
  const { data: existingOrder, dataUpdatedAt: orderReadAt } = useOrder(editOrderId ?? 0);
  const { data: currentUser } = useCurrentUser();
  const { data: salespersons = [] } = useSalespersons();
  const { data: linkedOrder = null } = useQuoteOrder(editId);
  const { data: invoices = [] } = useOrderInvoices(editOrderId || linkedOrder?.id);
  const createInvoice = useCreateInvoiceFromQuote();

  const entity = existingQuote ?? existingOrder;
  const confirmedDoc = entity?.status === "confirmed";
  const cancelledDoc = entity?.status === "cancelled";
  // Un document confirmé ou annulé se lit, mais ne se modifie plus.
  const locked = confirmedDoc || cancelledDoc;

  // --- Partage en ligne : le client a pu valider pendant que l'écran est ouvert ---
  const queryClient = useQueryClient();
  const { data: share } = useQuoteShare(editingOrder ? null : editId);
  const shareStatus = share?.quote_status;
  useEffect(() => {
    if (shareStatus !== "confirmed") return;
    void queryClient.invalidateQueries({ queryKey: [SALES_KEYS.quotes] });
    void queryClient.invalidateQueries({ queryKey: [SALES_KEYS.orders] });
  }, [shareStatus, queryClient]);

  // --- Bon de commande fournisseur tiré du devis confirmé ---
  const can = usePermission();
  const canPurchase =
    !editingOrder && !!editId && confirmedDoc && can("purchase_order:edit");
  const { data: purchaseOrder } = useQuotePurchaseOrder(editId, canPurchase);
  const createPurchaseOrder = useCreateOrderFromQuote();
  const [pdfOrder, setPdfOrder] = useState<PurchaseOrder | null>(null);

  // --- Parcours de vente : facture liée au devis / à la commande (étape 2) ---
  const linkedInvoice = useMemo(
    () =>
      invoices.find((i) => !["cancelled", "credit"].includes(i.status)) ?? null,
    [invoices]
  );

  // --- État du formulaire ---
  const [partnerId, setPartnerId] = useState<number | null>(null);
  const [siteId, setSiteId] = useState<number | null>(null);
  // Adresse de facturation : instantané saisissable. Tant que l'utilisateur ne
  // l'a pas modifiée, elle suit l'adresse du client sélectionné.
  const [billingAddress, setBillingAddress] = useState("");
  const billingTouchedRef = useRef(false);
  const [salespersonId, setSalespersonId] = useState<number | null>(null);
  const [quoteDate, setQuoteDate] = useState(
    new Date().toISOString().slice(0, 10)
  );
  // Validité par défaut : 1 mois après la date d'émission.
  const [validUntil, setValidUntil] = useState(() =>
    addOneMonthISO(new Date().toISOString().slice(0, 10))
  );
  const validTouchedRef = useRef(false);
  const [paymentTerm, setPaymentTerm] = useState("Immédiat");
  const [customerReference, setCustomerReference] = useState("");
  const [shareOpen, setShareOpen] = useState(false);
  const [deliveryDate, setDeliveryDate] = useState("");
  const [notes, setNotes] = useState("");
  const [terms, setTerms] = useState("");
  const [taxPercent, setTaxPercent] = useState(0);
  const [globalDiscount, setGlobalDiscount] = useState(0);
  // Expédition — ajoutée après la remise globale. Deux états : « Incluse »
  // (port offert, montant forcé à 0) ou un montant forfaitaire saisi dans l'écran
  // ouvert par le bouton de la barre des totaux.
  const [shippingAmount, setShippingAmount] = useState(0);
  const [shippingIncluded, setShippingIncluded] = useState(false);
  const [shippingOpen, setShippingOpen] = useState(false);
  const [lines, setLines] = useState<LineState[]>([emptyLine()]);
  // Ligne dont l'écran « Configurez votre produit » est ouverte.
  const [configKey, setConfigKey] = useState<number | null>(null);
  // Lignes dont le champ de description est déplié.
  const [descOpen, setDescOpen] = useState<Record<number, boolean>>({});

  const [activeTab, setActiveTab] = useState<"lines" | "info" | "notes">("lines");
  const [expandedKey, setExpandedKey] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [justSaved, setJustSaved] = useState<string | null>(null);
  const loadedForRef = useRef<string | null>(null);
  // Signature du formulaire, mise à jour à chaque rendu : sert de référence à
  // l'enregistrement automatique (voir payloadSignature plus bas).
  const signatureRef = useRef<() => string>(() => "");
  // Passe à vrai le temps d'un rendu après hydratation d'un devis existant.
  const [hydration, setHydration] = useState(0);

  const partner: Partner | null =
    findSocleRow(partners, partnerId) ?? null;
  const productOf = (line: LineState): Product | null =>
    products.find((p) => p.id === line.product_id) ?? null;
  const partnerSites = sites.filter((s) => s.partner_id === partnerId);

  // L'adresse de facturation suit le client tant qu'elle n'a pas été saisie
  // manuellement (ou enregistrée sur le devis).
  useEffect(() => {
    if (billingTouchedRef.current) return;
    setBillingAddress(partnerBillingAddress(partner));
  }, [partner]);

  // --- Contact commercial ---
  // Choix du commercial : admin/manager uniquement (miroir des règles
  // backend `_is_privileged_seller_chooser`). Un compte commercial voit
  // le champ grisé avec le nom concerné.
  const roleCodes = new Set(
    (currentUser?.roles ?? []).map((r) => (r.code ?? "").trim().toLowerCase())
  );
  const isChooser =
    currentUser?.is_superuser === true ||
    ["admin", "manager", "administrateur"].some((c) => roleCodes.has(c));
  const salespersonLabel = (() => {
    const found = salespersons.find((sp) => sp.id === salespersonId);
    if (found) return `${found.first_name} ${found.last_name}`;
    if (salespersonId != null) return `Utilisateur #${salespersonId}`;
    // Nouveau devis : le commercial sera le créateur.
    return currentUser
      ? `${currentUser.first_name} ${currentUser.last_name}`
      : "—";
  })();

  // --- Pré-remplissage en mode édition (une seule fois par entité) ---
  useEffect(() => {
    // Sans le catalogue, l'unité et la pièce standard des lignes seraient
    // fausses, et le document paraîtrait modifié dès son ouverture.
    if (
      !entity ||
      loadingProducts ||
      loadedForRef.current === `${entity.id}-${editingOrder ? "o" : "q"}`
    )
      return;
    loadedForRef.current = `${entity.id}-${editingOrder ? "o" : "q"}`;
    setPartnerId(entity.partner_id);
    setSiteId(entity.site_id ?? null);
    // Adresse de facturation : celle enregistrée sur le document, sinon elle
    // continue de suivre l'adresse du client.
    const storedBilling = (
      entity as { billing_address?: string | null }
    ).billing_address;
    setBillingAddress(storedBilling ?? "");
    billingTouchedRef.current = Boolean(storedBilling);
    setNotes(entity.notes ?? "");
    // Devis comme commande portent les frais d'expédition : on les affiche
    // dans la barre des totaux (seul le devis les enregistre).
    setShippingAmount(
      Number((entity as { shipping_amount?: number | null }).shipping_amount ?? 0)
    );
    setShippingIncluded(
      Boolean(
        (entity as { shipping_included?: boolean | null }).shipping_included
      )
    );
    const starts = sectionStarts(entity.lines.map((l) => l.section_name));
    setLines(
      entity.lines.map((l, index) => {
        const product = products.find((p) => p.id === l.product_id) ?? null;
        const cuts = (l.cuts ?? []).map((c, i) => ({
          key: Date.now() + i,
          quantity: Number(c.quantity),
          length: Number(c.length),
        }));
        const isStandardPiece =
          product?.sale_mode === "dual" &&
          cuts.length === 1 &&
          product.unit_length != null &&
          Math.abs(cuts[0].length - Number(product.unit_length)) < 0.001;
        return {
          key: lineKey++,
          product_id: l.product_id,
          variant_id: l.variant_id ?? null,
          variant_name: l.variant_name ?? null,
          // Les valeurs cochées ne sont pas renvoyées par l'API : la ligne
          // repart en « attributs non précisés » tant que l'utilisateur ne
          // recoche pas (le libellé et le prix enregistrés, eux, sont conservés).
          variant_value_ids: [],
          section: starts[index],
          description: l.description ?? "",
          sell_by_length: l.sell_by_length && !isStandardPiece,
          standard_piece: isStandardPiece,
          quantity: isStandardPiece
            ? Number(cuts[0].quantity)
            : Number(
                (l as { quantity?: number }).quantity ??
                  (l as { quantity_ordered?: number }).quantity_ordered ??
                  1
              ),
          unit_price: Number(l.unit_price),
          discount_percent: Number(
            (l as { discount_percent?: number }).discount_percent ?? 0
          ),
          cuts:
            cuts.length > 0
              ? cuts
              : [{ key: Date.now(), quantity: 1, length: 0 }],
        };
      })
    );
    if (!editingOrder && "quote_date" in entity) {
      const q = entity as typeof existingQuote & { quote_date: string };
      setQuoteDate(q.quote_date?.slice(0, 10) ?? "");
      setSalespersonId(q.salesperson_id ?? null);
      setValidUntil(q.valid_until?.slice(0, 10) ?? "");
      validTouchedRef.current = true; // ne pas recalculer en mode édition
      setTerms(q.terms ?? "");
      setTaxPercent(Number(q.metadata_json?.tax_percent ?? 0));
      setGlobalDiscount(Number(q.discount_amount ?? 0));
      setPaymentTerm(q.metadata_json?.payment_term ?? "Immédiat");
      setCustomerReference(q.metadata_json?.customer_reference ?? "");
    }
    // L'état hydraté devient la référence d'enregistrement : sans cela, la
    // première minute d'enregistrement automatique réécrirait un devis intact.
    // Ce compteur change dans le même rendu que les champs ci-dessus.
    setHydration((n) => n + 1);
  }, [entity, editingOrder, products, loadingProducts]);

  // Prend la signature **après** application de l'état hydraté : au moment où
  // l'effet de chargement s'exécute, le rendu courant porte encore l'ancien
  // formulaire (vide), et le document paraîtrait modifié dès son ouverture.
  // L'utilisateur courant décide de l'envoi du commercial : tant qu'il n'est
  // pas chargé, l'empreinte n'est pas comparable. On attend son arrivée.
  const hasCurrentUser = Boolean(currentUser);
  useEffect(() => {
    if (hydration === 0 || !hasCurrentUser) return;
    const reference = signatureRef.current();
    lastSavedSignatureRef.current = reference;
    setSavedSignature(reference);
  }, [hydration, hasCurrentUser]);

  // --- Mutations des lignes ---
  const updateLine = (key: number, patch: Partial<LineState>) =>
    setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));

  // Une ligne sans produit produirait une ligne de devis vide (« null » côté
  // API) : on refuse d'en ajouter une nouvelle tant que la précédente n'est
  // pas renseignée, plutôt que de laisser une erreur 422 à l'enregistrement.
  const productlessLineIndex = lines.findIndex((l) => l.product_id == null);
  const hasProductlessLine = productlessLineIndex >= 0;
  const addLineDisabledReason = hasProductlessLine
    ? `Sélectionnez un produit sur la ligne ${productlessLineIndex + 1} avant d'ajouter une nouvelle ligne.`
    : undefined;

  const addLine = () => {
    if (hasProductlessLine) {
      setError(addLineDisabledReason ?? null);
      return;
    }
    setLines((ls) => [...ls, emptyLine()]);
  };

  const removeLine = (key: number) =>
    setLines((ls) => (ls.length > 1 ? removeSectionedLine(ls, key) : ls));

  /** Nouvelle section en fin de devis, sur la ligne vide s'il y en a une. */
  const addSection = () => {
    const last = lines[lines.length - 1];
    if (last.product_id == null && last.section === undefined) {
      updateLine(last.key, { section: "" });
    } else if (hasProductlessLine) {
      setError(addLineDisabledReason ?? null);
    } else {
      setLines((ls) => [...ls, { ...emptyLine(), section: "" }]);
    }
  };

  /** Sections, avec leurs lignes : une ligne connaît sa section par sa clé. */
  const sections = documentSections(lines);
  const sectionTotal = (section: { lines: LineState[] }) =>
    section.lines.reduce((sum, l) => sum + lineTotals(l, productOf(l)).subtotal, 0);

  const handleProductChange = (
    key: number,
    productId: number | null,
    provided?: Product | null
  ) => {
    const product =
      provided ?? products.find((p) => p.id === productId) ?? null;
    const patch: Partial<LineState> = {
      product_id: productId,
      // Changer de produit invalide la variante et les attributs précédents.
      variant_id: null,
      variant_name: null,
      variant_value_ids: [],
      standard_piece: false,
      sell_by_length: false,
    };
    if (product) {
      if (product.sale_mode === "length") {
        patch.sell_by_length = true;
        patch.unit_price = Number(product.price_per_meter) || 0;
      } else if (product.sale_mode === "dual") {
        patch.unit_price = Number(product.price_per_meter) || 0;
      } else {
        patch.unit_price = Number(product.selling_price) || 0;
      }
    }
    updateLine(key, patch);
  };

  /**
   * Confirmation depuis l'écran « Configurez votre produit » : valeurs des
   * attributs, libellé, quantité et prix recalculé (base + écarts). Le serveur
   * refait le calcul — il peut poser un prix absolu sur la combinaison — d'où
   * `variant_id` remis à nul : la combinaison sera résolue côté serveur.
   */
  const handleConfigConfirm = (
    key: number,
    selection: AttributeSelection,
    quantity: number
  ) => {
    const line = lines.find((l) => l.key === key);
    const product = line ? productOf(line) : null;
    const useMeter =
      product != null && (product.sale_mode === "length" || product.sale_mode === "dual");
    const price = useMeter ? selection.pricePerMeter : selection.unitPrice;
    const patch: Partial<LineState> = {
      variant_value_ids: selection.valueIds,
      variant_id: null,
      variant_name: selection.label,
      quantity,
    };
    if (price !== null && price > 0) patch.unit_price = price;
    updateLine(key, patch);
    setConfigKey(null);
  };

  // Ligne et produit en cours de configuration.
  const configLine = configKey === null ? null : lines.find((l) => l.key === configKey) ?? null;
  const configProduct = configLine ? productOf(configLine) : null;

  // --- Totaux globaux ---
  // `lineTotals` ignore déjà les lignes sans produit (comme `buildPayloadLines`).
  const subTotal = useMemo(
    () => lines.reduce((s, l) => s + lineTotals(l, productOf(l)).subtotal, 0),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [lines, products]
  );
  const base = Math.max(subTotal - (Number(globalDiscount) || 0), 0);
  const taxAmount = base * ((Number(taxPercent) || 0) / 100);
  // L'expédition s'ajoute après la remise globale : elle n'est jamais remisée.
  // Incluse (port offert) → montant effectif nul.
  const shipping = resolveShipping(shippingIncluded, shippingAmount).amount;
  const grandTotal = base + taxAmount + shipping;

  // --- Enregistrement ---
  const buildPayloadLines = () => {
    const names = sectionNames(lines);
    return lines
      .filter(
        (l): l is LineState & { product_id: number } => l.product_id != null
      )
      .map((l) => {
        const product = productOf(l);
        const isBac =
          !!product &&
          (product.sale_mode === "length" ||
            (l.sell_by_length && !l.standard_piece));
        if (isBac) {
          return {
            product_id: l.product_id,
            variant_id: l.variant_id,
            variant_value_ids: l.variant_value_ids ?? [],
            section_name: names.get(l.key) ?? null,
            description: l.description?.trim() || undefined,
            quantity: 1,
            unit: "ml",
            sell_by_length: true,
            unit_price: l.unit_price,
            discount_percent: l.discount_percent,
            cuts: l.cuts
              .filter((c) => Number(c.length) > 0 && Number(c.quantity) > 0)
              .map((c) => ({ quantity: c.quantity, length: c.length })),
          };
        }
        const totalLen = lineTotals(l, product).totalLength;
        return {
          product_id: l.product_id,
          variant_id: l.variant_id,
          variant_value_ids: l.variant_value_ids ?? [],
          section_name: names.get(l.key) ?? null,
          description: l.description?.trim() || undefined,
          ...(editingOrder
            ? { quantity_ordered: totalLen }
            : { quantity: l.quantity }),
          unit: l.standard_piece ? "pièce" : (product as unknown as { unit?: string } | null)?.unit ?? "u",
          sell_by_length: false,
          unit_price: l.unit_price,
          discount_percent: l.discount_percent,
        };
      });
  };

  // --- Enregistrement (manuel et automatique) ---------------------------
  // L'enregistrement n'imprime ni ne télécharge rien : il écrit le devis et
  // laisse l'utilisateur sur son écran. Le PDF reste une action explicite
  // (bouton Imprimer).
  const lastSavedSignatureRef = useRef<string>("");
  const localIdRef = useRef<number | null>(null);
  // Dernier commercial connu : l'hydratation d'un devis le renseigne, puis un
  // rendu intermédiaire peut le vider. Sans ce garde-fou, l'enregistrement
  // automatique renverrait ``salesperson_id: null`` et effacerait le commercial
  // du devis — et l'empreinte changerait à chaque minute.
  const salespersonSnapshotRef = useRef<number | null>(null);
  if (salespersonId != null) salespersonSnapshotRef.current = salespersonId;
  const effectiveSalesperson = salespersonId ?? salespersonSnapshotRef.current;
  // Empreinte de la dernière écriture réussie : elle pilote l'état du bouton
  // Enregistrer (grisé tant que rien n'a changé).
  const [savedSignature, setSavedSignature] = useState<string>("");
  const persistRef = useRef<(silent?: boolean) => Promise<boolean>>(async () => false);

  /** Ligne décrite sans article (demande du site) : elle serait perdue. */
  const lineWithoutProduct = () => {
    const index = lines.findIndex((l) => l.product_id == null && l.description?.trim());
    return index < 0
      ? null
      : `Choisissez l'article de la ligne ${index + 1} (« ${lines[index].description.trim()} »), ou supprimez cette ligne.`;
  };

  /** Empreinte du formulaire : sert à ne pas réenregistrer un devis inchangé. */
  const payloadSignature = () =>
    JSON.stringify({
      partnerId,
      siteId,
      // L'adresse reprise du client arrive après le chargement : tant qu'elle
      // n'a pas été saisie, elle ne rend pas le document « modifié ».
      billingAddress: billingTouchedRef.current ? billingAddress : null,
      quoteDate,
      validUntil,
      notes,
      terms,
      globalDiscount,
      taxPercent,
      shippingAmount,
      shippingIncluded,
      paymentTerm,
      customerReference,
      salesperson: isChooser ? effectiveSalesperson : null,
      lines: buildPayloadLines(),
      // Retirer une ligne sans article est aussi une modification à enregistrer.
      withoutProduct: lines.filter((l) => l.product_id == null && l.description?.trim()).length,
    });

  /**
   * Écrit le devis (ou la commande) sur le serveur.
   *
   * ``silent`` = enregistrement automatique : aucune validation bloquante,
   * aucun message d'erreur si le document est incomplet (pas de client ou pas
   * de ligne), et rien n'est envoyé si le formulaire n'a pas changé.
   */
  const persist = async (silent = false): Promise<boolean> => {
    if (!silent) {
      setError(null);
      setJustSaved(null);
    }
    if (!partnerId) {
      if (!silent) setError("Veuillez sélectionner ou créer un client.");
      return false;
    }
    if (!lines.some((l) => l.product_id != null)) {
      if (!silent) setError("Ajoutez au moins une ligne avec un produit.");
      return false;
    }
    const missingProduct = lineWithoutProduct();
    if (missingProduct) {
      if (!silent) setError(missingProduct);
      return false;
    }
    const signature = payloadSignature();
    if (silent && signature === lastSavedSignatureRef.current) return false;

    const payloadLines = buildPayloadLines();
    const activeId = editId ?? localIdRef.current;
    try {
      if (activeId) {
        await updateQuote.mutateAsync({
          id: activeId,
          data: {
            partner_id: partnerId,
            site_id: siteId,
            billing_address: billingAddress.trim() || null,
            quote_date: quoteDate || undefined,
            valid_until: validUntil || null,
            notes: notes || null,
            terms: terms || null,
            discount_amount: Number(globalDiscount) || 0,
            tax_percent: Number(taxPercent) || 0,
            shipping_amount: shipping,
            shipping_included: shippingIncluded,
            payment_term: paymentTerm,
            customer_reference: customerReference || null,
            lines: payloadLines,
            // Le backend ignore la valeur pour un compte non-admin.
            ...(isChooser ? { salesperson_id: effectiveSalesperson } : {}),
          },
        });
        if (!silent) setJustSaved("Devis enregistré");
      } else if (editOrderId) {
        await updateOrder.mutateAsync({
          id: editOrderId,
          data: {
            partner_id: partnerId,
            site_id: siteId,
            delivery_date_planned: deliveryDate || null,
            notes: notes || null,
            lines: payloadLines,
          },
        });
        if (!silent) setJustSaved("Commande enregistrée");
      } else {
        const created = await createQuote.mutateAsync({
          partner_id: partnerId,
          site_id: siteId,
          billing_address: billingAddress.trim() || null,
          quote_date: quoteDate || undefined,
          valid_until: validUntil || null,
          notes: notes || null,
          terms: terms || null,
          discount_amount: Number(globalDiscount) || 0,
          tax_percent: Number(taxPercent) || 0,
          shipping_amount: shipping,
          shipping_included: shippingIncluded,
          payment_term: paymentTerm,
          customer_reference: customerReference || null,
          lines: payloadLines,
          ...(isChooser ? { salesperson_id: effectiveSalesperson } : {}),
        });
        // L'identifiant est mémorisé tout de suite : l'enregistrement suivant
        // met à jour ce devis au lieu d'en créer un second, même si l'URL n'a
        // pas encore été rafraîchie.
        localIdRef.current = created.id;
        router.replace(`/dashboard/sales/quotes/new?id=${created.id}`);
        if (!silent) setJustSaved(`Devis ${created.reference} créé`);
      }
      lastSavedSignatureRef.current = signature;
      setSavedSignature(signature);
      return true;
    } catch (err: unknown) {
      setError(describeError(err, "Erreur lors de l'enregistrement du devis."));
      return false;
    }
  };

  persistRef.current = persist;
  signatureRef.current = payloadSignature;

  const handleSave = () => persist(false);

  // Empreinte courante : pilote l'état du bouton et le minuteur d'inactivité.
  const currentSignature = payloadSignature();
  const hasSomethingToSave =
    partnerId != null && lines.some((l) => l.product_id != null);
  // Avant la première référence (nouveau devis, ou hydratation en cours), on se
  // fie au contenu : un formulaire vide n'a rien à enregistrer.
  const isDirty = savedSignature
    ? currentSignature !== savedSignature
    : !entity && hasSomethingToSave;

  // Enregistrement automatique **après une minute sans action** : le minuteur
  // repart à chaque modification, donc une saisie continue n'écrit rien. Si
  // l'utilisateur enregistre lui-même, le minuteur est annulé (plus de
  // modification en attente). Un devis confirmé ou facturé est figé.
  useEffect(() => {
    if (locked || !isDirty) return;
    const timer = setTimeout(() => {
      void persistRef.current(true);
    }, 60_000);
    return () => clearTimeout(timer);
  }, [locked, isDirty, currentSignature]);

  /** Le client doit voir la version à l'écran : elle est d'abord enregistrée. */
  const handleShare = async () => {
    const missingProduct = lineWithoutProduct();
    if (missingProduct) return setError(missingProduct);
    if (!locked && isDirty && !(await persist(false))) return;
    setShareOpen(true);
  };

  const handleConfirm = async () => {
    if (!editId) return;
    const missingProduct = lineWithoutProduct();
    if (missingProduct) return setError(missingProduct);
    setError(null);
    try {
      const order = await withCreditOverride((creditOverride) =>
        confirmQuote.mutateAsync({ quoteId: editId, creditOverride }),
      );
      setJustSaved(`Devis confirmé — commande ${order.reference}, stock réservé`);
    } catch (err: unknown) {
      if (err instanceof CreditOverrideDeclined) return;
      setError(
        describeError(err, "Erreur lors de la confirmation du devis.")
      );
    }
  };

  const handleInvoice = async () => {
    if (!editId) return;
    setError(null);
    try {
      const res = await withCreditOverride((creditOverride) =>
        createInvoice.mutateAsync({ quoteId: editId, creditOverride }),
      );
      router.push(`/dashboard/invoicing/${res.invoice_id}`);
    } catch (err: unknown) {
      if (err instanceof CreditOverrideDeclined) return;
      setError(
        describeError(err, "Erreur lors de la création de la facture.")
      );
    }
  };

  /** Crée le bon (tous les produits du devis), puis propose d'en éditer le PDF. */
  const handlePurchaseOrder = async () => {
    if (purchaseOrder) return setPdfOrder(purchaseOrder);
    if (!editId) return;
    setError(null);
    try {
      const order = await createPurchaseOrder.mutateAsync(editId);
      setJustSaved(`Bon de commande ${order.number} créé et ajouté aux achats`);
      setPdfOrder(order);
    } catch (err: unknown) {
      setError(describeError(err, "Erreur lors de la création du bon de commande."));
    }
  };

  const handleCancelQuote = async () => {
    if (!editId || !entity) return;
    const { confirmed } = await confirm(confirmCancelQuoteOptions(entity.reference));
    if (!confirmed) return;
    setError(null);
    setJustSaved(null);
    try {
      await cancelQuote.mutateAsync(editId);
      setJustSaved("Devis annulé — quantités réservées libérées");
    } catch (err: unknown) {
      setError(describeError(err, "Erreur lors de l'annulation du devis."));
    }
  };

  const handleBackToDraft = async () => {
    if (!editId) return;
    setError(null);
    setJustSaved(null);
    try {
      await quoteBackToDraft.mutateAsync(editId);
      setJustSaved("Devis remis en préparation : il est de nouveau modifiable");
    } catch (err: unknown) {
      setError(describeError(err, "Erreur lors de la remise en devis."));
    }
  };

  const unsaved = isDirty && !locked;
  const askToLeave = async () => {
    const { confirmed } = await confirm({
      title: "Quitter sans enregistrer ?",
      description: "Les dernières modifications de ce document seront perdues.",
      confirmLabel: "Quitter sans enregistrer",
      cancelLabel: "Continuer la saisie",
      tone: "warning",
    });
    return confirmed;
  };
  useLeaveGuard(unsaved, askToLeave);

  const closeEditor = async () => {
    if (unsaved && !(await askToLeave())) return;
    router.push(editingOrder ? "/dashboard/sales/orders" : "/dashboard/sales");
  };

  const handlePrint = () => {
    if (editId)
      printQuote(editId).catch(() =>
        alert("Impossible de générer le PDF du devis.")
      );
    else if (editOrderId)
      printOrder(editOrderId).catch(() => alert("Impossible de générer le PDF."));
  };

  const busy =
    createQuote.isPending || updateQuote.isPending || updateOrder.isPending;

  // Titre + étape du workflow
  const title = editingOrder
    ? entity?.reference ?? "Nouvelle commande"
    : entity?.reference ?? "Nouveau devis";
  const timelineSteps = editingOrder
    ? ["Brouillon", "Confirmée", "Facturée"]
    : ["Brouillon", "Confirmé", "Facturé"];
  const currentStep = linkedInvoice ? timelineSteps.length : confirmedDoc ? 2 : 1;

  return (
    <FormPage
      onClose={() => void closeEditor()}
      title={title}
      description={
        entity
          ? `${editingOrder ? "Commande client" : "Devis client"} · créé le ${new Date(
              entity.created_at,
            ).toLocaleString("fr-FR")} · vendeur : ${salespersonLabel}`
          : "Choisissez le client, puis les articles."
      }
      size="full"
    >
      {/* Barre d'actions (façon Odoo) */}
      <div className="flex flex-wrap items-center gap-2">
        {!locked && (
          <Button
            onClick={() => void handleSave()}
            disabled={busy || !isDirty}
            size="sm"
            aria-label="Enregistrer"
            title={isDirty ? "Enregistrer le devis" : "Aucune modification à enregistrer"}
          >
            <Save className="h-4 w-4" />
          </Button>
        )}
        {!editingOrder && editId && !locked && (
          <Button
            variant="outline"
            className="flex items-center gap-2"
            onClick={handleConfirm}
            disabled={confirmQuote.isPending}
          >
            <CheckCircle2 className="h-4 w-4 text-success" />
            Confirmer
          </Button>
        )}
        {!editingOrder && editId && confirmedDoc && !linkedInvoice && (
          <Button
            variant="outline"
            className="flex items-center gap-2"
            onClick={handleInvoice}
            disabled={createInvoice.isPending}
          >
            <ReceiptText className="h-4 w-4 text-success" />
            {createInvoice.isPending ? "Facturation…" : "Créer facture"}
          </Button>
        )}
        {canPurchase && purchaseOrder !== undefined && (
          <Button
            variant="outline"
            className="flex items-center gap-2"
            onClick={() => void handlePurchaseOrder()}
            disabled={createPurchaseOrder.isPending}
          >
            <ShoppingCart className="h-4 w-4" />
            {createPurchaseOrder.isPending
              ? "Création…"
              : purchaseOrder
                ? `Bon de commande ${purchaseOrder.number}`
                : "Créer un bon de commande"}
          </Button>
        )}
        {pdfOrder && (
          <PurchaseOrderPdfScreen order={pdfOrder} onClose={() => setPdfOrder(null)} />
        )}
        {linkedInvoice && (
          <Button
            variant="outline"
            className="flex items-center gap-2"
            onClick={() =>
              router.push(`/dashboard/invoicing/${linkedInvoice.id}`)
            }
          >
            <ReceiptText className="h-4 w-4 text-success" />
            Voir la facture
          </Button>
        )}
        {entity && (
          <Button
            variant="outline"
            className="flex items-center gap-2"
            onClick={handlePrint}
          >
            <Printer className="h-4 w-4" />
            Imprimer
          </Button>
        )}

        {existingQuote && !cancelledDoc && can("quote:send") && (
          <Button
            variant="outline"
            className="flex items-center gap-2"
            onClick={() => void handleShare()}
            disabled={busy}
          >
            <Send className="h-4 w-4" />
            Partager
          </Button>
        )}
        {existingQuote && shareOpen && (
          <ShareQuoteScreen
            quoteId={existingQuote.id}
            reference={existingQuote.reference}
            amount={existingQuote.amount_total}
            onClose={() => setShareOpen(false)}
          />
        )}

        {!editingOrder && editId && confirmedDoc && !linkedInvoice && can("quote:edit") && (
          <Button
            variant="outline"
            className="flex items-center gap-2 text-danger"
            onClick={() => void handleCancelQuote()}
            disabled={cancelQuote.isPending}
          >
            <Ban className="h-4 w-4" />
            Annuler
          </Button>
        )}
        {!editingOrder && editId && cancelledDoc && can("quote:edit") && (
          <Button
            className="flex items-center gap-2"
            onClick={() => void handleBackToDraft()}
            disabled={quoteBackToDraft.isPending}
          >
            <Undo2 className="h-4 w-4" />
            Remettre en devis
          </Button>
        )}
        {cancelledDoc && <StatusBadge status="cancelled" />}

        {/* Barre de statut — chevrons du workflow */}
        <div className="ml-auto flex items-center overflow-hidden rounded-control border border-line">
          {timelineSteps.map((step, i) => {
            const stepNo = i + 1;
            const isCurrent = stepNo === currentStep;
            const isDone = stepNo < currentStep;
            return (
              <div
                key={step}
                className={`flex items-center gap-1.5 px-3 py-1.5 text-small font-medium ${
                  isCurrent
                    ? "bg-success-soft text-success"
                    : isDone
                      ? "text-success"
                      : "text-faint"
                }`}
              >
                {step}
                {i < timelineSteps.length - 1 && (
                  <ChevronRight className="h-3.5 w-3.5 text-faint" />
                )}
              </div>
            );
          })}
        </div>
      </div>

      <div
        className={cn(
          "grid grid-cols-1 gap-5",
          // En dessous, le tableau des articles a besoin de toute la largeur.
          // Le volet atteint 33 rem dès que l'écran le permet (1520 px).
          "min-[1400px]:grid-cols-[minmax(0,1fr)_clamp(22rem,calc(100vw-62rem),33rem)]",
        )}
      >
      <div className="min-w-0 space-y-4">
      {justSaved && (
        <div className="rounded-control border border-success/35 bg-success-soft px-4 py-2 text-body text-success">
          {justSaved}
        </div>
      )}

      {share?.accepted_at && !cancelledDoc && (
        <OnlineAgreement share={share} confirmed={confirmedDoc} />
      )}

      {/* Formulaire verrouillé si confirmé */}
      <fieldset disabled={locked} className="space-y-5">
        {/* Champs en 2 colonnes */}
        <Card className="grid grid-cols-1 gap-6 p-5 md:grid-cols-2">
          <div className="space-y-4">
            <div>
              <label className="mb-1 block text-small font-medium text-muted">
                Client *
              </label>
              <ClientAutocomplete
                value={partnerId}
                selectedLabel={partner?.name}
                onChange={(v) => {
                  setPartnerId(v);
                  setSiteId(null);
                  // Nouveau client → son adresse remplace l'ancienne.
                  billingTouchedRef.current = false;
                }}
              />
            </div>
            <div>
              <label htmlFor="sales-quotes-new-1" className="mb-1 block text-small font-medium text-muted">
                Adresse de facturation
              </label>
              <textarea id="sales-quotes-new-1"
                value={billingAddress}
                onChange={(e) => {
                  setBillingAddress(e.target.value);
                  billingTouchedRef.current = true;
                }}
                rows={2}
                maxLength={500}
                placeholder={
                  partner
                    ? "Adresse imprimée sur le devis"
                    : "Sélectionnez un client ou saisissez une adresse"
                }
                className="w-full rounded-control border border-line px-3 py-2 text-body text-ink focus:border-primary focus:outline-none"
              />
              <p className="mt-1 text-tiny text-muted">
                Préremplie avec l&apos;adresse du client, puis imprimée sur le
                devis et reprise sur la facture.
              </p>
            </div>
            {!editingOrder && (
              <div>
                <label className="mb-1 block text-small font-medium text-muted">
                  Contact commercial
                </label>
                {isChooser ? (
                  <select aria-label="Contact commercial"
                    value={salespersonId ?? ""}
                    onChange={(e) =>
                      setSalespersonId(
                        e.target.value ? Number(e.target.value) : null
                      )
                    }
                    className="h-9 w-full rounded-control border border-line bg-surface px-2 text-body focus:border-primary focus:outline-none"
                  >
                    <option value="">— Par défaut (moi-même) —</option>
                    {salespersons.map((sp) => (
                      <option key={sp.id} value={sp.id}>
                        {`${sp.first_name} ${sp.last_name}`}
                      </option>
                    ))}
                  </select>
                ) : (
                  <p className="min-h-9 rounded-control border border-line bg-subtle px-3 py-2 text-body text-muted">
                    {salespersonLabel}
                  </p>
                )}
              </div>
            )}
          </div>
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-small font-medium text-muted">
                  {editingOrder ? "Date de commande" : "Date du devis"}
                </label>
                {editingOrder ? (
                  <p className="min-h-9 rounded-control border border-line bg-subtle px-3 py-2 text-body text-muted">
                    {entity && "order_date" in entity
                      ? String(entity.order_date)
                      : quoteDate}
                  </p>
                ) : (
                  <Input aria-label="Date du devis"
                    type="date"
                    value={quoteDate}
                    onChange={(e) => {
                      setQuoteDate(e.target.value);
                      // Validité recalculée tant que l'utilisateur n'y est pas touché.
                      if (!validTouchedRef.current && e.target.value) {
                        setValidUntil(addOneMonthISO(e.target.value));
                      }
                    }}
                  />
                )}
              </div>
              <div>
                <label htmlFor="sales-quotes-new-2" className="mb-1 block text-small font-medium text-muted">
                  {editingOrder ? "Livraison prévue" : "Validité (expiration)"}
                </label>
                <Input id="sales-quotes-new-2"
                  type="date"
                  value={editingOrder ? deliveryDate : validUntil}
                  onChange={(e) => {
                    if (editingOrder) {
                      setDeliveryDate(e.target.value);
                    } else {
                      validTouchedRef.current = true;
                      setValidUntil(e.target.value);
                    }
                  }}
                />
              </div>
            </div>
            {!editingOrder && (
              <div>
                <label htmlFor="sales-quotes-new-3" className="mb-1 block text-small font-medium text-muted">
                  Conditions de paiement
                </label>
                <select id="sales-quotes-new-3"
                  value={paymentTerm}
                  onChange={(e) => setPaymentTerm(e.target.value)}
                  className="h-9 w-full rounded-control border border-line bg-surface px-2 text-body focus:border-primary focus:outline-none"
                >
                  {PAYMENT_TERMS.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>
        </Card>
      </fieldset>

      {/* Onglets : hors du formulaire verrouillé, pour rester consultables */}
      <div className="flex gap-1 border-b border-line">
          {(
            [
              ["lines", "Lignes de commande"],
              ["info", "Autres informations"],
              ["notes", "Notes"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              aria-pressed={activeTab === key}
              onClick={() => setActiveTab(key)}
              className={`-mb-px border-b-2 px-4 py-2 text-body font-medium transition-colors ${
                activeTab === key
                  ? "border-primary text-primary"
                  : "border-transparent text-muted hover:text-muted"
              }`}
            >
              {label}
            </button>
          ))}
      </div>

      <fieldset disabled={locked} className="space-y-5">
        {activeTab === "lines" && (
          <Card className="overflow-x-auto p-0">
            {/* Les chiffres gardent leur place ; c'est le nom du produit qui s'abrège. */}
            <table className="w-full min-w-[760px] text-body">
              <thead>
                <tr className="border-b border-line bg-subtle text-left text-micro uppercase tracking-[0.06em] text-muted">
                  <th className="px-3 py-2.5">Produit</th>
                  <th className="px-3 py-2.5 w-28">Quantité</th>
                  <th className="px-3 py-2.5 w-24">Unité</th>
                  <th className="px-3 py-2.5 w-28 text-right">P.U.</th>
                  <th className="px-3 py-2.5 w-20 text-right">Rem.%</th>
                  <th className="px-3 py-2.5 w-32 text-right">Montant</th>
                  <th className="px-2 py-2.5 w-10"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {sections.map((section, sectionIndex) => (
                  <Fragment key={section.lines[0].key}>
                    {section.lines[0].section !== undefined && (
                      <SectionTitleRow
                        value={section.lines[0].section}
                        fallback={section.name ?? ""}
                        colSpan={7}
                        onChange={(value) => updateLine(section.lines[0].key, { section: value })}
                        onRemove={() => updateLine(section.lines[0].key, { section: undefined })}
                      />
                    )}
                    {section.lines.map((line) => {
                      const product = productOf(line);
                      const totals = lineTotals(line, product);
                      const isBac =
                        product?.sale_mode === "length" ||
                        (product?.sale_mode === "dual" &&
                          !line.standard_piece &&
                          line.sell_by_length);
                      const isDual = product?.sale_mode === "dual";
                      const expanded = expandedKey === line.key;
                      return (
                        <Fragment key={line.key}>
                          {/* Ligne principale */}
                          <tr className="border-b border-line">
                            <td className="w-full max-w-0 px-3 py-2">
                              <div className="flex items-start gap-2">
                                <div className="min-w-0 flex-1">
                                  <ProductPicker
                                    value={line.product_id}
                                    products={products}
                                    onChange={(productId, product) =>
                                      handleProductChange(line.key, productId, product)
                                    }
                                  />
                                  {line.variant_name && (
                                    <p className="mt-0.5 truncate text-tiny text-muted">
                                      {line.variant_name}
                                    </p>
                                  )}
                                </div>
                                {/* Champ 1 : configuration des attributs (modale) */}
                                <button
                                  type="button"
                                  aria-label="Configurer le produit"
                                  title="Configurer le produit (attributs, quantité)"
                                  disabled={!product}
                                  onClick={() => setConfigKey(line.key)}
                                  className="mt-1 rounded p-1.5 text-muted hover:bg-subtle hover:text-ink disabled:cursor-not-allowed disabled:opacity-40"
                                >
                                  <Pencil className="h-3.5 w-3.5" />
                                </button>
                                {/* Champ 2 : description de la ligne */}
                                <button
                                  type="button"
                                  aria-label="Ajouter une description"
                                  title="Ajouter une description"
                                  onClick={() =>
                                    setDescOpen((prev) => ({
                                      ...prev,
                                      [line.key]: !prev[line.key],
                                    }))
                                  }
                                  className="mt-1 rounded p-1.5 text-muted hover:bg-subtle hover:text-ink"
                                >
                                  <AlignLeft className="h-3.5 w-3.5" />
                                </button>
                                {line.section === undefined && (
                                  <button
                                    type="button"
                                    aria-label="Commencer une section à cette ligne"
                                    title="Commencer une section à cette ligne"
                                    onClick={() => updateLine(line.key, { section: "" })}
                                    className="mt-1 rounded p-1.5 text-muted hover:bg-subtle hover:text-ink"
                                  >
                                    <Heading className="h-3.5 w-3.5" />
                                  </button>
                                )}
                              </div>
                              {(descOpen[line.key] ||
                                (line.product_id == null && line.description)) && (
                                <Input aria-label="Ajouter une description (reprise sur le devis et la facture)"
                                  className="mt-1 h-8 text-small"
                                  placeholder="Ajouter une description (reprise sur le devis et la facture)"
                                  value={line.description}
                                  onChange={(event) =>
                                    updateLine(line.key, { description: event.target.value })
                                  }
                                />
                              )}
                            </td>
                            <td className="px-3 py-2">
                              {isBac ? (
                                <span
                                  className="block text-right font-medium text-muted"
                                  title="Longueur totale (somme des coupes)"
                                >
                                  {formatNumber(totals.totalLength, 2)}
                                </span>
                              ) : (
                                <NumberInput aria-label="Quantité"
                                  min={0}
                                  className="h-8 min-w-[4.5rem] text-right"
                                  value={line.quantity}
                                  onChange={(v) => updateLine(line.key, {
                                      quantity: v,
                                    })
                                  }
                                />
                              )}
                            </td>
                            <td className="px-3 py-2 text-small text-muted">
                              {isBac
                                ? "ml"
                                : line.standard_piece
                                  ? `pièce${product?.unit_length ? ` de ${formatNumber(product.unit_length, 2)} m` : ""}`
                                  : (product as unknown as { unit?: string } | null)?.unit ?? "u"}
                            </td>
                            <td className="px-3 py-2">
                              <NumberInput aria-label="Prix unitaire"
                                min={0}
                                className="h-8 min-w-[6rem] text-right"
                                value={line.unit_price}
                                onChange={(v) => updateLine(line.key, {
                                    unit_price: v,
                                  })
                                }
                              />
                            </td>
                            <td className="px-3 py-2">
                              <NumberInput aria-label="Remise (%)"
                                min={0}
                                max={100}
                                className="h-8 min-w-[3.5rem] text-right"
                                value={line.discount_percent}
                                onChange={(v) => updateLine(line.key, {
                                    discount_percent: v,
                                  })
                                }
                              />
                            </td>
                            <td className="whitespace-nowrap px-3 py-2 text-right font-semibold text-ink">
                              {formatCurrency(totals.subtotal)}
                            </td>
                            <td className="px-2 py-2 text-center">
                              <button
                                onClick={() => removeLine(line.key)}
                                title="Supprimer la ligne"
                                aria-label="Supprimer la ligne"
                                className="inline-flex h-8 w-8 items-center justify-center rounded-control text-muted hover:bg-danger-soft hover:text-danger"
                              >
                                <Trash2 className="h-4 w-4" />
                              </button>
                            </td>
                          </tr>
                          {/* Sous-ligne : détail des coupes BAC */}
                          {isBac && (
                            <tr
                              key={`${line.key}-sub`}
                              className="border-b border-line bg-subtle/60"
                            >
                              <td colSpan={7} className="px-3 py-1.5">
                                <div className="flex items-center gap-3">
                                  <Scissors className="h-3.5 w-3.5 shrink-0 text-faint" />
                                  <span className="flex-1 text-small italic text-muted">
                                    {line.cuts.filter((c) => Number(c.length) > 0)
                                      .length > 0
                                      ? line.cuts
                                          .filter((c) => Number(c.length) > 0)
                                          .map(
                                            (c) =>
                                              `${formatNumber(c.quantity, 0)} feuille(s) de ${formatNumber(c.length, 2)} m`
                                          )
                                          .join(", ")
                                      : "Aucune coupe définie"}
                                  </span>
                                  <button
                                    onClick={() =>
                                      setExpandedKey(expanded ? null : line.key)
                                    }
                                    className="text-small font-medium text-primary hover:underline"
                                  >
                                    {expanded ? "Masquer" : "✂ Modifier les coupes"}
                                  </button>
                                </div>
                                {expanded && (
                                  <div className="mt-2 rounded-control border border-line bg-surface p-3">
                                    <CutsEditor
                                      line={line}
                                      onLineChange={(patch) =>
                                        updateLine(line.key, patch)
                                      }
                                    />
                                  </div>
                                )}
                              </td>
                            </tr>
                          )}
                          {/* Sous-ligne : choix de mode pour les produits dual */}
                          {isDual && !line.standard_piece && !isBac && (
                            <tr
                              key={`${line.key}-dual`}
                              className="border-b border-line bg-subtle/60"
                            >
                              <td colSpan={7} className="px-3 py-1.5">
                                <div className="flex items-center gap-2">
                                  <span className="text-small text-muted">
                                    Mode de vente :
                                  </span>
                                  <button
                                    onClick={() =>
                                      updateLine(line.key, {
                                        standard_piece: true,
                                        sell_by_length: false,
                                      })
                                    }
                                    className="rounded-control border border-line bg-surface px-2.5 py-1 text-small font-medium text-muted hover:bg-subtle"
                                  >
                                    À la pièce standard
                                  </button>
                                  <button
                                    onClick={() =>
                                      updateLine(line.key, {
                                        sell_by_length: true,
                                        standard_piece: false,
                                      })
                                    }
                                    className="rounded-control border border-line bg-surface px-2.5 py-1 text-small font-medium text-muted hover:bg-subtle"
                                  >
                                    Au mètre (coupes)
                                  </button>
                                </div>
                              </td>
                            </tr>
                          )}
                          {/* Sous-ligne : rappel prorata pièce standard */}
                          {isDual && line.standard_piece && (
                            <tr
                              key={`${line.key}-std`}
                              className="border-b border-line bg-subtle/60"
                            >
                              <td
                                colSpan={7}
                                className="px-3 py-1.5 text-small italic text-muted"
                              >
                                Pièce standard de{" "}
                                {formatNumber(product?.unit_length ?? 0, 2)} m —
                                facturée au prorata du mètre linéaire (
                                {formatNumber(line.quantity, 0)} ×{" "}
                                {formatNumber(product?.unit_length ?? 0, 2)} m ×{" "}
                                {formatCurrency(line.unit_price)}/ml).
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })}
                    {section.name !== null && (
                      <SectionTotalRow
                        name={section.name}
                        total={sectionTotal(section)}
                        colSpan={7}
                        addDisabled={hasProductlessLine}
                        onAddProduct={
                          sectionIndex < sections.length - 1
                            ? () =>
                                setLines((ls) =>
                                  insertInSection(ls, section.lines[0].key, emptyLine()),
                                )
                            : undefined
                        }
                      />
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
            <div className="border-t border-line px-3 py-2">
              <div className="flex flex-wrap items-center gap-x-6 gap-y-1">
                <button
                  type="button"
                  onClick={addLine}
                  disabled={hasProductlessLine}
                  title={addLineDisabledReason}
                  aria-disabled={hasProductlessLine}
                  className="flex min-h-6 items-center gap-1 text-body font-medium text-primary hover:underline disabled:cursor-not-allowed disabled:text-faint disabled:no-underline"
                >
                  <Plus className="h-4 w-4" />
                  Ajouter un produit
                </button>
                <button
                  type="button"
                  onClick={addSection}
                  className="flex min-h-6 items-center gap-1 text-body font-medium text-primary hover:underline disabled:cursor-not-allowed disabled:text-faint disabled:no-underline"
                >
                  <Heading className="h-4 w-4" />
                  Ajouter une section
                </button>
              </div>
              {hasProductlessLine && (
                <p className="mt-1 text-small text-muted">
                  {addLineDisabledReason}
                </p>
              )}
            </div>
          </Card>
        )}

        {activeTab === "info" && (
          <Card className="grid grid-cols-1 gap-6 p-5 md:grid-cols-2">
            <div>
              <label htmlFor="sales-quotes-new-4" className="mb-1 block text-small font-medium text-muted">
                Référence client (bon de commande)
              </label>
              <Input id="sales-quotes-new-4"
                value={customerReference}
                onChange={(e) => setCustomerReference(e.target.value)}
                placeholder="Ex. BC-2026-88"
              />
            </div>
            <div>
              <label className="mb-1 block text-small font-medium text-muted">
                Chantier / lieu de livraison
              </label>
              {partnerSites.length > 0 ? (
                <select aria-label="Chantier / lieu de livraison"
                  value={siteId ?? ""}
                  onChange={(e) =>
                    setSiteId(e.target.value ? Number(e.target.value) : null)
                  }
                  className="h-9 w-full rounded-control border border-line bg-surface px-2 text-body focus:border-primary focus:outline-none"
                >
                  <option value="">— Aucun —</option>
                  {partnerSites.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              ) : (
                <p className="min-h-9 rounded-control border border-line bg-subtle px-3 py-2 text-body text-muted">
                  Aucun chantier enregistré pour ce client
                </p>
              )}
            </div>
          </Card>
        )}

        {activeTab === "notes" && (
          <Card className="space-y-4 p-5">
            <div>
              <label htmlFor="sales-quotes-new-5" className="mb-1 block text-small font-medium text-muted">
                Notes internes (non imprimées)
              </label>
              <textarea id="sales-quotes-new-5"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                rows={3}
                className="w-full rounded-control border border-line px-3 py-2 text-body focus:border-primary focus:outline-none"
                placeholder="Notes visibles uniquement en interne…"
              />
            </div>
            <div>
              <label htmlFor="sales-quotes-new-6" className="mb-1 block text-small font-medium text-muted">
                Conditions particulières (imprimées sur le devis)
              </label>
              <textarea id="sales-quotes-new-6"
                value={terms}
                onChange={(e) => setTerms(e.target.value)}
                rows={3}
                className="w-full rounded-control border border-line px-3 py-2 text-body focus:border-primary focus:outline-none"
                placeholder="Ex. Matériaux vendus aux risques du client. Les articles découpés ne sont ni repris ni échangés…"
              />
            </div>
          </Card>
        )}
      </fieldset>
      </div>
      <DocumentHistoryPanel
        kind={editingOrder ? "order" : "quote"}
        id={editingOrder ? editOrderId : editId}
        version={editingOrder ? orderReadAt : quoteReadAt}
        className="max-h-[32rem] min-[1400px]:sticky min-[1400px]:top-0 min-[1400px]:max-h-[calc(100dvh-14rem)] min-[1400px]:self-start"
      />
      </div>

      {/* Barre des totaux — collée au bas de l'écran pendant le défilement
          (décalages : rembourrage de la zone de contenu). L'erreur s'y affiche pour
          rester visible où que l'on soit dans le document. */}
      <div className="doc-totals-bar sticky -bottom-6 z-30 -mx-4 -mb-6 mt-auto lg:-mx-[3.75rem]">
        {error && (
          <div className="bg-canvas px-4 pb-3 lg:px-[3.75rem]">
            <Notice tone="danger">{error}</Notice>
          </div>
        )}
        <Card className="rounded-none border-x-0 border-b-0 border-t border-line p-0 shadow-[0_-6px_16px_rgba(15,23,42,0.08)]">
          <div className="mx-auto flex w-full flex-wrap items-center justify-center gap-x-6 gap-y-2 px-6 py-3">
          <div className="text-body">
            <span className="text-muted">Sous-total HT : </span>
            <span className="font-medium text-ink">
              {formatCurrency(subTotal)}
            </span>
          </div>
          <div className="flex items-center gap-2 text-body">
            <span className="text-muted">Remise globale :</span>
            <NumberInput aria-label="Remise globale"
              min={0}
              className="h-8 w-28 text-right"
              value={globalDiscount}
              onChange={(v) => setGlobalDiscount(v || 0)}
            />
          </div>
          <div className="flex items-center gap-2 text-body">
            <span className="text-muted">TVA % :</span>
            <NumberInput aria-label="TVA (%)"
              min={0}
              max={100}
              className="h-8 w-16 text-right"
              value={taxPercent}
              onChange={(v) => setTaxPercent(v || 0)}
            />
            <span className="font-medium text-ink">
              {formatCurrency(taxAmount)}
            </span>
          </div>
          {/* Expédition : un bouton (au lieu d'un champ à compléter) ouvre le
              choix « Incluse / Non incluse ». En édition de commande ou sur
              un devis confirmé, les frais restent ceux du devis d'origine. */}
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-8 gap-1.5"
            onClick={() => setShippingOpen(true)}
            disabled={!!editOrderId || locked}
            title={
              editOrderId
                ? "Les frais d'expédition sont saisis sur le devis d'origine."
                : locked
                  ? "Devis confirmé ou annulé : l'expédition n'est pas modifiable."
                  : "Expédition incluse (port offert) ou montant forfaitaire ajouté après la remise globale."
            }
          >
            <Truck className="h-4 w-4 text-muted" />
            Expédition :{" "}
            {shippingSummary(shippingIncluded, shippingAmount, formatCurrency)}
          </Button>
          <div className="flex items-center gap-3">
            <div>
              <p className="text-small text-muted">Total</p>
              <p className="text-heading font-bold text-ink">
                {formatCurrency(grandTotal)}
              </p>
            </div>
            {!locked && (
              <Button onClick={() => void handleSave()} disabled={busy || !isDirty} size="lg">
                {busy ? "Enregistrement…" : "Enregistrer"}
              </Button>
            )}
          </div>
          </div>
        </Card>
      </div>
      {/* Configuration du produit (champ 1 de la ligne) */}
      <ProductConfigScreen
        open={configKey !== null}
        onClose={() => setConfigKey(null)}
        product={configProduct}
        valueIds={configLine?.variant_value_ids ?? []}
        quantity={configLine?.quantity ?? 1}
        sellByLength={configLine?.sell_by_length ?? false}
        onConfirm={(selection, quantity) =>
          configKey !== null && handleConfigConfirm(configKey, selection, quantity)
        }
      />
      {/* Écran « Expédition » — ouverte par le bouton de la barre des totaux */}
      <ShippingScreen
        open={shippingOpen}
        onClose={() => setShippingOpen(false)}
        included={shippingIncluded}
        amount={shippingAmount}
        onConfirm={(included, amount) => {
          setShippingIncluded(included);
          setShippingAmount(amount);
          setShippingOpen(false);
        }}
      />
    </FormPage>
  );
}
