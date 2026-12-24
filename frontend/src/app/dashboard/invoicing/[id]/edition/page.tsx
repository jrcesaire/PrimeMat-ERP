/**
 * Édition d'une facture **brouillon** — lignes, remise, expédition, client et
 * adresses.
 *
 * Parcours de vente : un devis confirmé est figé ; la facture créée depuis ce
 * devis reste modifiable jusqu'à sa confirmation. C'est ici que les
 * corrections se font (produits, variantes, prix, remises, port, adresses).
 * Une facture confirmée est en lecture seule : la remise en brouillon
 * (fiche facture) supprime son écriture comptable et rouvre cet écran.
 */
"use client";

import { findSocleRow } from "@/lib/socle";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, CheckCircle2, Heading, Pencil, Plus, Printer, Save, Trash2 } from "lucide-react";

import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { ClientAutocomplete } from "@/components/crm/client-autocomplete";
import { ProductPicker } from "@/components/sales/product-picker";
import { ProductConfigDialog } from "@/components/sales/product-config-dialog";
import { CutsEditor, type LineState } from "@/components/sales/line-editors";
import { SectionTitleRow, SectionTotalRow } from "@/components/sales/section-rows";
import type { AttributeSelection } from "@/components/sales/variant-picker";
import {
  useInvoice,
  usePostInvoice,
  useUpdateInvoice,
} from "@/hooks/useOperations";
import type { InvoiceLine } from "@/hooks/useOperations";
import { useProducts } from "@/hooks/useCatalogue";
import { usePartners } from "@/hooks/useCRM";
import { printInvoice } from "@/lib/api/pdf";
import { handleApiError } from "@/lib/api/client";
import { partnerBillingAddress } from "@/lib/crm-address";
import {
  buildInvoiceLinesPayload,
  splitInvoiceLines,
} from "@/lib/invoice-lines";
import {
  documentSections,
  insertInSection,
  removeSectionedLine,
  sectionStarts,
} from "@/lib/document-sections";
import { lineTotals } from "@/lib/sales-lines";
import { formatCurrency, StatusBadge } from "@/lib/utils";
import type { Product } from "@/lib/types";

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

/** Message d'erreur lisible (détail FastAPI quand il existe). */
function describeError(err: unknown, fallback: string): string {
  const { message, status } = handleApiError(err);
  if (!message) return fallback;
  if (status && status >= 500) return `${fallback} (${message})`;
  return message;
}

/** Ligne API → état d'édition (coupes, pièce standard, variante). */
function toLineState(line: InvoiceLine, products: Product[]): LineState {
  const product = products.find((p) => p.id === line.product_id) ?? null;
  const cuts = (line.cuts ?? []).map((cut, index) => ({
    key: Date.now() + index,
    quantity: Number(cut.quantity),
    length: Number(cut.length),
  }));
  const standardPiece =
    product?.sale_mode === "dual" &&
    cuts.length === 1 &&
    product.unit_length != null &&
    Math.abs(cuts[0].length - Number(product.unit_length)) < 0.001;
  return {
    key: lineKey++,
    product_id: line.product_id,
    variant_id: line.variant_id ?? null,
    variant_name: line.variant_name ?? null,
    // Les valeurs cochées ne sont pas renvoyées par l'API : la ligne repart en
    // « attributs non précisés » (le libellé et le prix enregistrés restent).
    variant_value_ids: [],
    description: line.description ?? "",
    sell_by_length: line.sell_by_length && !standardPiece,
    standard_piece: standardPiece,
    quantity: standardPiece ? Number(cuts[0].quantity) : Number(line.quantity ?? 1),
    unit_price: Number(line.unit_price),
    discount_percent: Number(line.discount_percent ?? 0),
    cuts: cuts.length > 0 ? cuts : [{ key: Date.now(), quantity: 1, length: 0 }],
  };
}

export default function InvoiceEditPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const invoiceId = Number(params?.id) || 0;

  const { data: invoice, isLoading, error: loadError } = useInvoice(invoiceId);
  const { data: products = [] } = useProducts();
  const { data: partners = [] } = usePartners();
  const updateInvoice = useUpdateInvoice();
  const postInvoice = usePostInvoice();

  const [partnerId, setPartnerId] = useState<number | null>(null);
  const [billingAddress, setBillingAddress] = useState("");
  const [deliveryAddress, setDeliveryAddress] = useState("");
  const [invoiceDate, setInvoiceDate] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [notes, setNotes] = useState("");
  const [taxPercent, setTaxPercent] = useState(0);
  const [globalDiscount, setGlobalDiscount] = useState(0);
  const [shippingAmount, setShippingAmount] = useState(0);
  const [lines, setLines] = useState<LineState[]>([emptyLine()]);
  const [configKey, setConfigKey] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const loadedForRef = useRef<number | null>(null);
  const billingTouchedRef = useRef(false);

  const partner = findSocleRow(partners, partnerId) ?? null;
  const productOf = (line: LineState): Product | null =>
    products.find((p) => p.id === line.product_id) ?? null;
  const locked = invoice != null && invoice.status !== "draft";
  const saving = updateInvoice.isPending || postInvoice.isPending;

  // --- Hydratation (une seule fois par facture) ---------------------------
  useEffect(() => {
    if (!invoice || loadedForRef.current === invoice.id) return;
    loadedForRef.current = invoice.id;
    const footer = splitInvoiceLines(invoice.lines ?? []);
    setPartnerId(invoice.partner_id);
    setBillingAddress(invoice.billing_address ?? "");
    setDeliveryAddress(invoice.delivery_address ?? "");
    billingTouchedRef.current = Boolean(invoice.billing_address);
    setInvoiceDate(invoice.invoice_date?.slice(0, 10) ?? "");
    setDueDate(invoice.due_date?.slice(0, 10) ?? "");
    setNotes(invoice.notes ?? "");
    setTaxPercent(Number(invoice.tax_percent ?? 0));
    // Remise et expédition sont stockées en lignes forfaitaires : on les
    // présente comme deux champs, le serveur les reconstruira.
    setGlobalDiscount(footer.discount);
    setShippingAmount(footer.shipping);
    const starts = sectionStarts(footer.goods.map((line) => line.section_name));
    setLines(
      footer.goods.map((line, index) => ({
        ...toLineState(line, products),
        section: starts[index],
      })),
    );
  }, [invoice, products]);

  // L'adresse suit le client tant qu'elle n'a pas été saisie manuellement.
  useEffect(() => {
    if (billingTouchedRef.current) return;
    setBillingAddress(partnerBillingAddress(partner));
  }, [partner]);

  // --- Lignes -------------------------------------------------------------
  const updateLine = (key: number, patch: Partial<LineState>) =>
    setLines((current) =>
      current.map((line) => (line.key === key ? { ...line, ...patch } : line)),
    );

  const removeLine = (key: number) =>
    setLines((current) => removeSectionedLine(current, key));

  const addLine = () => setLines((current) => [...current, emptyLine()]);

  const addSection = () =>
    setLines((current) => [...current, { ...emptyLine(), section: "" }]);

  const sections = documentSections(lines);

  /** Produit choisi : mode de vente et prix viennent du catalogue. */
  const handleProductChange = (
    key: number,
    productId: number | null,
    product: Product | null,
  ) => {
    const line = lines.find((item) => item.key === key) ?? emptyLine();
    const sellsLength = product?.sale_mode === "length";
    const useMeter =
      product?.sale_mode === "length" || product?.sale_mode === "dual";
    const price = useMeter
      ? Number(product?.price_per_meter) || 0
      : Number(product?.selling_price) || 0;
    updateLine(key, {
      product_id: productId,
      variant_id: null,
      variant_name: null,
      variant_value_ids: [],
      description: product?.name ?? "",
      sell_by_length: sellsLength,
      standard_piece: false,
      quantity: 1,
      unit_price: productId === line.product_id ? line.unit_price : price,
      discount_percent: productId === line.product_id ? line.discount_percent : 0,
      cuts: [{ key: Date.now(), quantity: 1, length: 0 }],
    });
  };

  const handleConfigConfirm = (
    selection: AttributeSelection,
    quantity: number,
  ) => {
    if (configKey === null) return;
    const line = lines.find((item) => item.key === configKey);
    const product = line ? productOf(line) : null;
    const useMeter =
      !!product &&
      (product.sale_mode === "length" || product.sale_mode === "dual");
    const price = useMeter ? selection.pricePerMeter : selection.unitPrice;
    const patch: Partial<LineState> = {
      variant_value_ids: selection.valueIds,
      variant_id: null,
      variant_name: selection.label,
      quantity,
    };
    if (price !== null && price > 0) patch.unit_price = price;
    updateLine(configKey, patch);
    setConfigKey(null);
  };

  // --- Totaux -------------------------------------------------------------
  const subTotal = useMemo(
    () =>
      lines.reduce(
        (sum, line) => sum + lineTotals(line, productOf(line)).subtotal,
        0,
      ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [lines, products],
  );
  // Le serveur plafonne la remise au HT : on affiche la même valeur.
  const discount = Math.min(
    Math.max(Number(globalDiscount) || 0, 0),
    Math.max(subTotal, 0),
  );
  const base = Math.max(subTotal - discount, 0);
  const taxAmount = base * ((Number(taxPercent) || 0) / 100);
  const shipping = Math.max(Number(shippingAmount) || 0, 0);
  const grandTotal = base + taxAmount + shipping;

  // --- Enregistrement -----------------------------------------------------
  const handleSave = async (andPost = false) => {
    setError(null);
    setNotice(null);
    if (!partnerId) {
      setError("Sélectionnez un client.");
      return;
    }
    if (!lines.some((line) => line.product_id != null)) {
      setError("Ajoutez au moins une ligne avec un produit.");
      return;
    }
    try {
      await updateInvoice.mutateAsync({
        id: invoiceId,
        data: {
          partner_id: partnerId,
          invoice_date: invoiceDate || undefined,
          due_date: dueDate || null,
          notes: notes || null,
          billing_address: billingAddress.trim() || null,
          delivery_address: deliveryAddress.trim() || null,
          tax_percent: Number(taxPercent) || 0,
          discount_amount: discount,
          shipping_amount: shipping,
          lines: buildInvoiceLinesPayload(lines, productOf),
        },
      });
      if (andPost) {
        await postInvoice.mutateAsync(invoiceId);
        router.push(`/dashboard/invoicing/${invoiceId}`);
        return;
      }
      setNotice("Facture enregistrée.");
    } catch (err: unknown) {
      setError(describeError(err, "Enregistrement de la facture impossible."));
    }
  };

  if (isLoading) {
    return (
      <p className="p-6 text-body text-muted">Chargement de la facture…</p>
    );
  }
  if (loadError || !invoice) {
    return <p className="p-6 text-body text-danger">Facture introuvable.</p>;
  }

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      {/* Barre d'actions */}
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="ghost"
          size="sm"
          className="flex items-center gap-1"
          onClick={() => router.push(`/dashboard/invoicing/${invoice.id}`)}
        >
          <ArrowLeft className="h-4 w-4" />
          Retour
        </Button>
        <div className="mx-1 h-6 w-px bg-subtle" />
        {!locked && (
          <Button
            size="sm"
            className="flex items-center gap-2"
            onClick={() => void handleSave(false)}
            disabled={saving}
          >
            <Save className="h-4 w-4" />
            {saving ? "Enregistrement…" : "Enregistrer"}
          </Button>
        )}
        {!locked && (
          <Button
            variant="outline"
            size="sm"
            className="flex items-center gap-2"
            onClick={() => void handleSave(true)}
            disabled={saving}
          >
            <CheckCircle2 className="h-4 w-4 text-success" />
            Confirmer la facture
          </Button>
        )}
        <Button
          variant="outline"
          size="sm"
          className="flex items-center gap-2"
          onClick={() => printInvoice(invoice.id)}
        >
          <Printer className="h-4 w-4" />
          Imprimer
        </Button>
        <span className="ml-auto flex items-center gap-2 text-small text-muted">
          <StatusBadge status={invoice.status} />
        </span>
      </div>

      <div>
        <h1 className="text-page font-semibold leading-tight text-ink">
          Modifier {invoice.reference}
        </h1>
        <p className="text-body text-muted">
          Facture — {partner?.name ?? `Client #${invoice.partner_id}`}
        </p>
      </div>

      {locked && (
        <div
          role="status"
          className="rounded-control border border-line bg-subtle px-4 py-3 text-body text-muted"
        >
          Cette facture est confirmée : elle n&apos;est plus modifiable.
          Remettez-la en brouillon depuis sa fiche pour la corriger.
        </div>
      )}
      {error && (
        <div
          role="alert"
          className="rounded-control border border-danger/35 bg-danger-soft px-4 py-3 text-body text-danger"
        >
          {error}
        </div>
      )}
      {notice && (
        <div
          role="status"
          className="rounded-control border border-success/35 bg-success-soft px-4 py-3 text-body text-success"
        >
          {notice}
        </div>
      )}

      <fieldset disabled={locked} className="space-y-5">
        <Card className="grid grid-cols-1 gap-6 p-5 md:grid-cols-2">
          <div className="space-y-4">
            <div>
              <label className="mb-1 block text-small font-medium text-muted">
                Client *
              </label>
              <ClientAutocomplete
                value={partnerId}
                selectedLabel={partner?.name}
                onChange={(value) => {
                  setPartnerId(value);
                  billingTouchedRef.current = false;
                }}
              />
            </div>
            <div>
              <label htmlFor="invoicing-id-edition-1" className="mb-1 block text-small font-medium text-muted">
                Adresse de facturation
              </label>
              <textarea id="invoicing-id-edition-1"
                value={billingAddress}
                onChange={(event) => {
                  setBillingAddress(event.target.value);
                  billingTouchedRef.current = true;
                }}
                rows={2}
                maxLength={500}
                placeholder="Adresse imprimée sur la facture"
                className="w-full rounded-control border border-line px-3 py-2 text-body text-ink focus:border-primary focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="invoicing-id-edition-2" className="mb-1 block text-small font-medium text-muted">
                Adresse de livraison
              </label>
              <textarea id="invoicing-id-edition-2"
                value={deliveryAddress}
                onChange={(event) => setDeliveryAddress(event.target.value)}
                rows={2}
                maxLength={500}
                placeholder="Chantier, entrepôt ou lieu de livraison"
                className="w-full rounded-control border border-line px-3 py-2 text-body text-ink focus:border-primary focus:outline-none"
              />
            </div>
          </div>


          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-6">
              <div>
                <label htmlFor="invoicing-id-edition-3" className="mb-1 block text-small font-medium text-muted">
                  Date de facture
                </label>
                <Input id="invoicing-id-edition-3"
                  type="date"
                  value={invoiceDate}
                  onChange={(event) => setInvoiceDate(event.target.value)}
                />
              </div>
              <div>
                <label htmlFor="invoicing-id-edition-4" className="mb-1 block text-small font-medium text-muted">
                  Échéance
                </label>
                <Input id="invoicing-id-edition-4"
                  type="date"
                  value={dueDate}
                  onChange={(event) => setDueDate(event.target.value)}
                />
              </div>
            </div>
            <div>
              <label htmlFor="invoicing-id-edition-5" className="mb-1 block text-small font-medium text-muted">
                Notes (imprimées sur la facture)
              </label>
              <textarea id="invoicing-id-edition-5"
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
                rows={4}
                maxLength={2000}
                placeholder="Conditions, mentions particulières…"
                className="w-full rounded-control border border-line px-3 py-2 text-body text-ink focus:border-primary focus:outline-none"
              />
            </div>
          </div>
        </Card>

        <Card className="overflow-x-auto p-0">
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-line text-left text-micro font-semibold uppercase tracking-[0.06em] text-muted [&_th]:font-semibold">
                <th className="px-3 py-2">Produit</th>
                <th className="px-2 py-2 text-right">Qté</th>
                <th className="px-2 py-2 text-center">Unité</th>
                <th className="px-2 py-2 text-right">P.U.</th>
                <th className="px-2 py-2 text-right">Rem.%</th>
                <th className="px-3 py-2 text-right">Montant</th>
                <th className="w-10 px-2 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {sections.map((section, sectionIndex) => (
                <Fragment key={section.lines[0].key}>
                  {section.lines[0].section !== undefined && (
                    <SectionTitleRow
                      value={section.lines[0].section}
                      fallback={section.name ?? ""}
                      colSpan={7}
                      onChange={(value) => updateLine(section.lines[0].key, { section: value })}
                      onRemove={() =>
                        updateLine(section.lines[0].key, { section: undefined })
                      }
                    />
                  )}
                  {section.lines.map((line) => {
                    const product = productOf(line);
                    const totals = lineTotals(line, product);
                    const isBac = line.sell_by_length;
                    return (
                      <Fragment key={line.key}>
                        <tr className="align-top">
                          <td className="px-3 py-2">
                            <div className="flex items-center gap-2">
                              <ProductPicker
                                value={line.product_id}
                                products={products}
                                onChange={(productId, picked) =>
                                  handleProductChange(line.key, productId, picked)
                                }
                              />
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                className="h-8 w-8 p-0"
                                title="Variantes et quantité"
                                disabled={!product}
                                onClick={() => setConfigKey(line.key)}
                              >
                                <Pencil className="h-4 w-4" />
                              </Button>
                            </div>
                            {line.variant_name && (
                              <span className="mt-1 inline-block rounded border border-info/35 bg-info-soft px-1.5 text-tiny font-semibold text-info">
                                {line.variant_name}
                              </span>
                            )}
                            {line.description &&
                              line.description !== product?.name && (
                                <p className="mt-1 text-small text-muted">
                                  {line.description}
                                </p>
                              )}
                          </td>
                          <td className="px-2 py-2">
                            <NumberInput aria-label="Quantité"
                              min={0}
                              className="h-8 w-20 text-right"
                              value={isBac ? totals.totalLength : line.quantity}
                              onChange={(value) =>
                                updateLine(line.key, { quantity: value || 0 })
                              }
                              disabled={isBac || line.standard_piece}
                            />
                          </td>
                          <td className="px-2 py-2 text-center text-small text-muted">
                            {isBac
                              ? "ml"
                              : line.standard_piece
                                ? "pièce"
                                : ((product as unknown as { unit?: string } | null)
                                    ?.unit ?? "u")}
                          </td>
                          <td className="px-2 py-2">
                            <NumberInput aria-label="Prix unitaire"
                              min={0}
                              className="h-8 w-24 text-right"
                              value={line.unit_price}
                              onChange={(value) =>
                                updateLine(line.key, { unit_price: value || 0 })
                              }
                            />
                          </td>
                          <td className="px-2 py-2">
                            <NumberInput aria-label="Remise (%)"
                              min={0}
                              max={100}
                              className="h-8 w-16 text-right"
                              value={line.discount_percent}
                              onChange={(value) =>
                                updateLine(line.key, {
                                  discount_percent: value || 0,
                                })
                              }
                            />
                          </td>
                          <td className="px-3 py-2 text-right font-medium tabular-nums text-ink">
                            {formatCurrency(totals.subtotal)}
                          </td>
                          <td className="px-2 py-2 text-right">
                            <button
                              type="button"
                              title="Supprimer la ligne"
                              onClick={() => removeLine(line.key)}
                              className="rounded-control p-1.5 text-muted hover:bg-danger-soft hover:text-danger"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </td>
                        </tr>
                        {isBac && (
                          <tr>
                            <td colSpan={7} className="bg-subtle px-4 py-3">
                              <CutsEditor
                                line={line}
                                onLineChange={(patch) => updateLine(line.key, patch)}
                              />
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                  {section.name !== null && (
                    <SectionTotalRow
                      name={section.name}
                      total={section.lines.reduce(
                        (sum, line) => sum + lineTotals(line, productOf(line)).subtotal,
                        0,
                      )}
                      colSpan={7}
                      onAddProduct={
                        sectionIndex < sections.length - 1
                          ? () =>
                              setLines((current) =>
                                insertInSection(
                                  current, section.lines[0].key, emptyLine(),
                                ),
                              )
                          : undefined
                      }
                    />
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
          <div className="flex flex-wrap gap-2 border-t border-line px-3 py-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="flex items-center gap-1"
              onClick={addLine}
            >
              <Plus className="h-4 w-4" />
              Ajouter une ligne
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="flex items-center gap-1"
              onClick={addSection}
            >
              <Heading className="h-4 w-4" />
              Ajouter une section
            </Button>
          </div>
        </Card>
      </fieldset>

      {/* Totaux — mêmes règles que le devis : remise puis TVA, port hors TVA. */}
      <Card className="p-4">
        <div className="flex flex-wrap items-center justify-end gap-x-6 gap-y-3">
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
              onChange={(value) => setGlobalDiscount(value || 0)}
              disabled={locked}
            />
          </div>
          <div className="flex items-center gap-2 text-body">
            <span className="text-muted">TVA % :</span>
            <NumberInput aria-label="TVA (%)"
              min={0}
              max={100}
              className="h-8 w-16 text-right"
              value={taxPercent}
              onChange={(value) => setTaxPercent(value || 0)}
              disabled={locked}
            />
            <span className="font-medium text-ink">
              {formatCurrency(taxAmount)}
            </span>
          </div>
          <div className="flex items-center gap-2 text-body">
            <span className="text-muted">Expédition :</span>
            <NumberInput aria-label="Expédition"
              min={0}
              className="h-8 w-28 text-right"
              value={shippingAmount}
              onChange={(value) => setShippingAmount(value || 0)}
              disabled={locked}
            />
          </div>
          <div className="flex items-center gap-3">
            <div>
              <p className="text-small text-muted">Total</p>
              <p className="text-heading font-bold text-ink">
                {formatCurrency(grandTotal)}
              </p>
            </div>
            {!locked && (
              <Button onClick={() => void handleSave(false)} disabled={saving}>
                {saving ? "Enregistrement…" : "Enregistrer"}
              </Button>
            )}
          </div>
        </div>
      </Card>

      <ProductConfigDialog
        open={configKey !== null}
        onClose={() => setConfigKey(null)}
        product={
          configKey !== null
            ? productOf(
                lines.find((line) => line.key === configKey) ?? emptyLine(),
              )
            : null
        }
        valueIds={
          lines.find((line) => line.key === configKey)?.variant_value_ids ?? []
        }
        quantity={lines.find((line) => line.key === configKey)?.quantity ?? 1}
        sellByLength={
          lines.find((line) => line.key === configKey)?.sell_by_length ?? false
        }
        onConfirm={handleConfigConfirm}
      />
    </div>
  );
}

