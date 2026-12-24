/**
 * Éditeur d'attributs du formulaire produit.
 *
 * - suggestions dès les premières lettres (« contient », sans accents/casse) ;
 * - création à la volée si la propriété n'existe pas ;
 * - valeurs optionnelles, ajoutées à la bibliothèque de la propriété.
 *
 * Aucun attribut n'est appliqué par défaut : la liste vide est l'état normal.
 */
"use client";

import { useId, useMemo, useState } from "react";
import { Plus, Sparkles, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useProperties } from "@/hooks/useCatalogue";
import { hasExactProperty, matchProperties, normalizeLabel } from "@/lib/catalogue";
import type { ProductAttributeDraft, ProductProperty } from "@/lib/types";
import { cn } from "@/lib/utils";

export function ProductAttributesEditor({
  value,
  onChange,
  disabled,
}: {
  value: ProductAttributeDraft[];
  onChange: (next: ProductAttributeDraft[]) => void;
  disabled?: boolean;
}) {
  const { data: properties = [], isLoading } = useProperties();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState(-1);
  const [valueInputs, setValueInputs] = useState<Record<number, string>>({});
  const listId = useId();

  const activeProperties = useMemo(
    () => properties.filter((property) => property.is_active !== false),
    [properties],
  );
  const selectedIds = useMemo(
    () =>
      new Set(
        value
          .filter((draft) => draft.propertyId !== null)
          .map((draft) => draft.propertyId as number),
      ),
    [value],
  );
  const suggestions = useMemo(
    () =>
      matchProperties(
        activeProperties.filter((property) => !selectedIds.has(property.id)),
        query,
        8,
      ),
    [activeProperties, query, selectedIds],
  );
  const canCreate =
    query.trim().length > 0 && !hasExactProperty(activeProperties, query);
  const currentHighlight = Math.min(highlight, suggestions.length - 1);

  const addExisting = (property: ProductProperty) => {
    onChange([
      ...value,
      { propertyId: property.id, name: property.name, values: [] },
    ]);
    setQuery("");
    setOpen(false);
    setHighlight(-1);
  };

  const addFreeText = () => {
    const label = query.trim();
    if (!label) return;
    const existing = activeProperties.find(
      (property) => normalizeLabel(property.name) === normalizeLabel(label),
    );
    if (existing) {
      if (!selectedIds.has(existing.id)) addExisting(existing);
      else {
        setQuery("");
        setOpen(false);
      }
      return;
    }
    onChange([...value, { propertyId: null, name: label, values: [] }]);
    setQuery("");
    setOpen(false);
    setHighlight(-1);
  };

  const removeDraft = (index: number) => {
    onChange(value.filter((_, position) => position !== index));
    setValueInputs({});
  };

  const addValue = (index: number) => {
    const raw = (valueInputs[index] ?? "").trim();
    if (!raw) return;
    const draft = value[index];
    if (draft.values.some((item) => normalizeLabel(item) === normalizeLabel(raw))) {
      setValueInputs((current) => ({ ...current, [index]: "" }));
      return;
    }
    onChange(
      value.map((item, position) =>
        position === index ? { ...item, values: [...item.values, raw] } : item,
      ),
    );
    setValueInputs((current) => ({ ...current, [index]: "" }));
  };

  const removeValue = (index: number, valueIndex: number) => {
    onChange(
      value.map((item, position) =>
        position === index
          ? { ...item, values: item.values.filter((_, i) => i !== valueIndex) }
          : item,
      ),
    );
  };

  return (
    <div className="space-y-3">
      <div className="relative">
        <div className="flex gap-2">
          <Input aria-label="Rechercher une propriété ou en créer une (ex. Couleur)"
            value={query}
            disabled={disabled}
            placeholder="Rechercher une propriété ou en créer une (ex. Couleur)"
            role="combobox"
            aria-expanded={open}
            aria-controls={listId}
            aria-autocomplete="list"
            onChange={(event) => {
              setQuery(event.target.value);
              setOpen(true);
              setHighlight(-1);
            }}
            onFocus={() => setOpen(true)}
            onKeyDown={(event) => {
              if (event.key === "ArrowDown") {
                event.preventDefault();
                setOpen(true);
                setHighlight((current) =>
                  suggestions.length === 0
                    ? -1
                    : (Math.min(current, suggestions.length - 1) + 1) %
                      suggestions.length,
                );
              } else if (event.key === "ArrowUp") {
                event.preventDefault();
                setHighlight((current) =>
                  suggestions.length === 0
                    ? -1
                    : (Math.min(current, suggestions.length - 1) +
                        suggestions.length -
                        1) %
                      suggestions.length,
                );
              } else if (event.key === "Enter") {
                event.preventDefault();
                if (currentHighlight >= 0 && suggestions[currentHighlight]) {
                  addExisting(suggestions[currentHighlight]);
                } else {
                  addFreeText();
                }
              } else if (event.key === "Escape") {
                setOpen(false);
              }
            }}
          />
          <Button
            type="button"
            variant="outline"
            onClick={addFreeText}
            disabled={disabled || !query.trim()}
          >
            <Plus className="h-4 w-4" />
            Ajouter
          </Button>
        </div>
        {open && !disabled && (suggestions.length > 0 || canCreate) && (
          <ul
            id={listId}
            role="listbox"
            className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-card border border-line bg-surface py-1 shadow-lg"
          >
            {suggestions.map((property, index) => (
              <li
                key={property.id}
                role="option"
                aria-selected={index === currentHighlight}
              >
                <button
                  type="button"
                  className={cn(
                    "flex w-full items-center justify-between px-3 py-2 text-left text-body",
                    index === currentHighlight
                      ? "bg-primary-soft text-primary"
                      : "text-ink hover:bg-subtle",
                  )}
                  onMouseEnter={() => setHighlight(index)}
                  onClick={() => addExisting(property)}
                >
                  <span>{property.name}</span>
                  <span className="text-tiny text-faint">
                    {property.values?.length ?? 0} valeur(s)
                  </span>
                </button>
              </li>
            ))}
            {canCreate && (
              <li role="option" aria-selected={false}>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 border-t border-line px-3 py-2 text-left text-body text-primary hover:bg-subtle"
                  onClick={addFreeText}
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Créer «&nbsp;{query.trim()}&nbsp;»
                </button>
              </li>
            )}
          </ul>
        )}
      </div>

      {isLoading && <p className="text-body text-muted">Chargement des propriétés…</p>}
      {value.length === 0 ? (
        <p className="rounded-card border border-dashed border-line px-3 py-4 text-center text-body text-muted">
          Aucun attribut : ce produit sera vendu sans déclinaison. Les attributs
          disponibles ne sont jamais appliqués automatiquement.
        </p>
      ) : (
        <div className="space-y-2">
          {value.map((draft, index) => (
            <div
              key={`${draft.propertyId ?? "new"}-${draft.name}-${index}`}
              className="rounded-card border border-line p-2.5"
            >
              <div className="flex items-center justify-between gap-2">
                <p className="flex items-center gap-2 text-body font-medium text-ink">
                  {draft.name}
                  {draft.propertyId === null && (
                    <span className="rounded-chip bg-warning-soft px-2 py-0.5 text-micro font-medium text-warning">
                      nouvelle propriété
                    </span>
                  )}
                </p>
                {!disabled && (
                  <button
                    type="button"
                    className="rounded p-1 text-faint hover:bg-danger-soft hover:text-danger"
                    title="Retirer cet attribut"
                    onClick={() => removeDraft(index)}
                  >
                    <X className="h-4 w-4" />
                  </button>
                )}
              </div>

              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                {draft.values.map((item, valueIndex) => (
                  <span
                    key={`${item}-${valueIndex}`}
                    className="inline-flex items-center gap-1 rounded-chip bg-subtle px-2 py-0.5 text-small text-ink"
                  >
                    {item}
                    {!disabled && (
                      <button
                        type="button"
                        className="text-faint hover:text-danger"
                        title="Retirer cette valeur"
                        onClick={() => removeValue(index, valueIndex)}
                      >
                        <X className="h-3 w-3" />
                      </button>
                    )}
                  </span>
                ))}
                <Input aria-label="Ajouter une valeur"
                  value={valueInputs[index] ?? ""}
                  disabled={disabled}
                  className="h-8 w-44"
                  placeholder="Ajouter une valeur…"
                  onChange={(event) =>
                    setValueInputs((current) => ({
                      ...current,
                      [index]: event.target.value,
                    }))
                  }
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      addValue(index);
                    }
                  }}
                />
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-8"
                  disabled={disabled || !(valueInputs[index] ?? "").trim()}
                  onClick={() => addValue(index)}
                >
                  <Plus className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      <p className="text-small text-muted">
        Les valeurs ajoutées enrichissent la bibliothèque de la propriété pour
        tous les produits. La génération des variantes reste une action
        explicite, sur la fiche du produit.
      </p>
    </div>
  );
}
