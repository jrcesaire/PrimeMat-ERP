/**
 * Assistant IA — lignes relevées : produit trouvé, quantité, points à régler.
 */
"use client";

import { useState } from "react";
import { Check, Trash2, TriangleAlert } from "lucide-react";
import { ProductPicker } from "@/components/sales/product-picker";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { AiQuoteAction } from "@/hooks/useAiQuotes";
import { useProducts } from "@/hooks/useCatalogue";
import { cutsLabel, parseCuts, parseQuantity, type AiQuoteLine } from "@/lib/ai-quotes";
import { cn, formatCurrency, formatNumber } from "@/lib/utils";

interface Props {
  lines: AiQuoteLine[];
  /** Devis confirmé : consultation seule. */
  locked: boolean;
  busy: boolean;
  onAction: (action: AiQuoteAction) => void;
}

export function RequestLines({ lines, locked, busy, onAction }: Props) {
  if (lines.length === 0) {
    return <p className="p-6 text-body text-muted">Aucune ligne. Ajoutez un produit avec le chat.</p>;
  }
  return (
    <ul className="divide-y divide-line">
      {lines.map((line) => (
        <LineRow key={line.id} line={line} disabled={locked || busy} locked={locked} onAction={onAction} />
      ))}
    </ul>
  );
}

function LineRow({
  line,
  disabled,
  locked,
  onAction,
}: {
  line: AiQuoteLine;
  disabled: boolean;
  locked: boolean;
  onAction: (action: AiQuoteAction) => void;
}) {
  const [changing, setChanging] = useState(false);
  const { data: products = [] } = useProducts();
  const choose = (productId: number) => {
    setChanging(false);
    onAction({ type: "line", lineId: line.id, data: { product_id: productId } });
  };
  const alternatives = line.suggestions.filter((s) => s.product_id !== line.product_id);

  return (
    <li className={cn("px-4 py-3", !line.ready && "bg-warning-soft/40")}>
      <div className="flex flex-wrap items-start gap-x-4 gap-y-2">
        <div className="min-w-48 flex-1">
          <p className="break-words text-small text-muted">« {line.raw_text} »</p>
          {line.product_name ? (
            <p className="break-words text-body font-medium text-ink">
              {line.product_name}
              {line.variant_label && ` (${line.variant_label})`}
              {line.reference && (
                <span className="ml-2 text-small font-normal text-faint">{line.reference}</span>
              )}
            </p>
          ) : (
            <p className="text-body font-medium text-warning">Produit non identifié</p>
          )}
          {!locked && line.product_id !== null && !changing && (
            <button
              type="button"
              disabled={disabled}
              onClick={() => setChanging(true)}
              className="text-small text-primary hover:underline disabled:opacity-50"
            >
              Changer de produit
            </button>
          )}
        </div>

        <AmountField
          // Remonte le champ quand le serveur renvoie une autre valeur.
          key={`${line.quantity}-${cutsLabel(line.cuts)}-${line.by_length}`}
          line={line}
          disabled={disabled}
          onAction={onAction}
        />

        <div className="w-28 text-right">
          {line.ready && line.subtotal !== null ? (
            <>
              <p className="text-body font-medium text-ink">{formatCurrency(line.subtotal)}</p>
              <p className="text-small text-faint">
                {formatCurrency(line.unit_price)}
                {line.cuts.length > 0 && "/m"}
                {line.discount_percent > 0 && ` −${formatNumber(line.discount_percent, 2)} %`}
              </p>
            </>
          ) : (
            <p className="text-small text-muted">{line.ready ? "En attente" : "Hors devis"}</p>
          )}
        </div>

        {!locked && (
          <Button
            variant="ghost"
            size="sm"
            disabled={disabled}
            aria-label={`Retirer la ligne ${line.raw_text}`}
            onClick={() => onAction({ type: "remove", lineId: line.id })}
          >
            <Trash2 className="h-4 w-4" />
          </Button>
        )}
      </div>

      {line.issue && (
        <p className="mt-2 flex items-start gap-2 text-small text-warning">
          <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          {line.issue}
        </p>
      )}

      {!locked && (!line.ready || changing) && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {!line.ready && line.product_id !== null && (
            <Button
              size="sm"
              disabled={disabled}
              onClick={() => onAction({ type: "line", lineId: line.id, data: { confirm: true } })}
            >
              <Check className="h-4 w-4" aria-hidden="true" />
              Valider ce produit
            </Button>
          )}
          {alternatives.map((s) => (
            <Button
              key={s.product_id}
              size="sm"
              variant="outline"
              disabled={disabled}
              className="h-auto min-h-8 whitespace-normal py-1 text-left"
              onClick={() => choose(s.product_id)}
            >
              {s.name}
            </Button>
          ))}
          <div className="w-64 max-w-full">
            <ProductPicker
              value={null}
              products={products}
              disabled={disabled}
              onChange={(id) => id !== null && choose(id)}
            />
          </div>
        </div>
      )}
    </li>
  );
}

/** Quantité, ou longueurs de coupe (« 20 × 6 m ») pour les tôles. */
function AmountField({
  line,
  disabled,
  onAction,
}: {
  line: AiQuoteLine;
  disabled: boolean;
  onAction: (action: AiQuoteAction) => void;
}) {
  const asCuts = line.by_length || line.cuts.length > 0;
  const initial = asCuts
    ? cutsLabel(line.cuts)
    : line.quantity === null
      ? ""
      : formatNumber(line.quantity, 4);
  const [value, setValue] = useState(initial);
  const [invalid, setInvalid] = useState(false);

  const commit = () => {
    if (value.trim() === initial) return;
    const data = asCuts ? { cuts: parseCuts(value) } : { quantity: parseQuantity(value) };
    const parsed = Object.values(data)[0];
    setInvalid(parsed === null);
    if (parsed !== null) onAction({ type: "line", lineId: line.id, data: data as object });
  };

  return (
    <div className={asCuts ? "w-44" : "w-28"}>
      <Input
        value={value}
        disabled={disabled}
        aria-invalid={invalid || undefined}
        aria-label={asCuts ? "Longueurs de coupe" : "Quantité"}
        placeholder={asCuts ? "20 x 6" : "Quantité"}
        className={cn("text-right", invalid && "border-danger")}
        onChange={(e) => setValue(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
      />
      <p className={cn("mt-1 text-right text-small", invalid ? "text-danger" : "text-faint")}>
        {invalid
          ? asCuts
            ? "Exemple : 20 x 6 + 5 x 4,5"
            : "Nombre attendu"
          : asCuts
            ? "pièces × longueur"
            : (line.unit ?? "")}
      </p>
    </div>
  );
}
