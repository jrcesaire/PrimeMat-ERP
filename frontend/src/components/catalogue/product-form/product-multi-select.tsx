"use client";

import { useState } from "react";
import { Search, X } from "lucide-react";
import { useProducts } from "@/hooks/useCatalogue";
import { selectable } from "@/lib/archive";

export interface SelectedProduct {
  id: number;
  name: string;
}

/**
 * Sélecteur multi-produits avec recherche serveur (produits liés).
 */
export function ProductMultiSelect({
  value,
  onChange,
  placeholder,
  excludeId,
  disabled,
}: {
  value: SelectedProduct[];
  onChange: (next: SelectedProduct[]) => void;
  placeholder?: string;
  excludeId?: number;
  disabled?: boolean;
}) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const { data: products = [] } = useProducts(query, 20);
  const selectedIds = new Set(value.map((item) => item.id));

  const options = selectable(products)
    .filter((product) => product.id !== excludeId && !selectedIds.has(product.id))
    .slice(0, 8);

  const add = (id: number, name: string) => {
    if (selectedIds.has(id)) return;
    onChange([...value, { id, name }]);
    setQuery("");
    setOpen(false);
  };

  return (
    <div className="space-y-1.5">
      {value.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {value.map((item) => (
            <span
              key={item.id}
              className="inline-flex items-center gap-1 rounded-chip bg-subtle px-2 py-0.5 text-small text-ink"
            >
              {item.name}
              {!disabled && (
                <button
                  type="button"
                  className="text-faint hover:text-danger"
                  title="Retirer"
                  onClick={() => onChange(value.filter((selected) => selected.id !== item.id))}
                >
                  <X className="h-3 w-3" />
                </button>
              )}
            </span>
          ))}
        </div>
      )}

      {!disabled && (
        <div className="relative">
          <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-faint" />
          <input
            value={query}
            placeholder={placeholder ?? "Rechercher un produit…"}
            className="h-9 w-full rounded-control border border-line bg-surface pl-7 pr-3 text-body text-ink outline-none placeholder:text-faint focus:border-primary"
            onChange={(event) => {
              setQuery(event.target.value);
              setOpen(true);
            }}
            onFocus={() => setOpen(true)}
            onBlur={() => window.setTimeout(() => setOpen(false), 150)}
          />
          {open && options.length > 0 && (
            <ul className="absolute z-20 mt-1 max-h-56 w-full overflow-auto rounded-card border border-line bg-surface py-1 shadow-lg">
              {options.map((product) => (
                <li key={product.id}>
                  <button
                    type="button"
                    className="flex w-full items-center justify-between px-3 py-2 text-left text-body text-ink hover:bg-subtle"
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => add(product.id, product.name)}
                  >
                    <span className="truncate">{product.name}</span>
                    <span className="ml-2 shrink-0 tabular-nums text-micro text-faint">
                      {product.reference}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
