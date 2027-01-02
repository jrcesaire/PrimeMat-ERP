/** Petits champs des panneaux de l'éditeur : nombre, couleur, case, fichier. */
"use client";

import { useEffect, useId, useState } from "react";
import { Ban } from "lucide-react";

import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

export function PanelSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3 border-t border-line pt-4 first:border-t-0 first:pt-0">
      <h3 className="text-body font-semibold text-ink">{title}</h3>
      {children}
    </section>
  );
}

/** La saisie en cours reste libre ; seule une valeur permise est appliquée. */
export function NumberField({
  label,
  value,
  min,
  max,
  step = 1,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (value: number) => void;
}) {
  const id = useId();
  const shown = String(Math.round(value * 100) / 100);
  const [text, setText] = useState(shown);
  useEffect(() => setText(shown), [shown]);

  return (
    <div className="min-w-0 space-y-1">
      <label htmlFor={id} className="block text-small text-muted">
        {label}
      </label>
      <Input
        id={id}
        type="number"
        className="h-9"
        value={text}
        min={min}
        max={max}
        step={step}
        onChange={(event) => {
          setText(event.target.value);
          const next = event.target.valueAsNumber;
          if (next >= min && next <= max) onChange(next);
        }}
        onBlur={() => {
          const next = Number(text);
          if (text && !(next >= min && next <= max)) {
            onChange(Math.min(max, Math.max(min, next)));
          }
          setText(shown);
        }}
      />
    </div>
  );
}

export function CheckField({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex min-h-8 cursor-pointer items-center gap-2 text-body text-ink">
      <input
        type="checkbox"
        className="h-4 w-4 shrink-0 accent-primary"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      {label}
    </label>
  );
}

/** Couleur libre, couleurs déjà utilisées dans le modèle, ou aucune. */
export function ColorField({
  label,
  value,
  used,
  none = "Aucune",
  onChange,
}: {
  label: string;
  value: string;
  used: string[];
  /** Ce que signifie l'absence de couleur. */
  none?: string;
  onChange: (value: string) => void;
}) {
  const id = useId();
  const ring = "ring-2 ring-primary ring-offset-2 ring-offset-surface";
  return (
    <div className="space-y-1" role="group" aria-labelledby={id}>
      <span id={id} className="block text-small text-muted">
        {label}
      </span>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          aria-label={`${label} : ${none}`}
          aria-pressed={!value}
          title={none}
          onClick={() => onChange("")}
          className={cn(
            "flex h-7 w-7 items-center justify-center rounded-control border border-line text-muted",
            !value && ring,
          )}
        >
          <Ban className="h-4 w-4" aria-hidden="true" />
        </button>
        {used.map((color) => (
          <button
            key={color}
            type="button"
            aria-label={`${label} : ${color}`}
            aria-pressed={value.toLowerCase() === color}
            title={color}
            onClick={() => onChange(color)}
            style={{ background: color }}
            className={cn(
              "h-7 w-7 rounded-control border border-line",
              value.toLowerCase() === color && ring,
            )}
          />
        ))}
        <input
          type="color"
          aria-label={`${label} : autre couleur`}
          title="Autre couleur"
          value={value || "#000000"}
          onChange={(event) => onChange(event.target.value)}
          className="h-8 w-10 cursor-pointer rounded-control border border-line bg-surface p-0.5"
        />
      </div>
    </div>
  );
}
