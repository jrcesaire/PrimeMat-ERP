/**
 * Saisie du compte auxiliaire d'un client ou d'un fournisseur.
 *
 * L'utilisateur ne saisit que le **numéro** ; le compte collectif (4111, 4011…)
 * est affiché devant et peut être changé (groupe, État…). Le prochain numéro
 * libre est proposé, jamais imposé : un client de passage n'en a pas besoin.
 */
"use client";

import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuxiliaryAccountSuggestion } from "@/hooks/useCRM";
import {
  composeAuxiliaryAccount,
  splitAuxiliaryAccount,
  type PartnerAccountKind,
} from "@/lib/auxiliary-account";

const LABELS: Record<PartnerAccountKind, string> = {
  customer: "Compte auxiliaire client",
  supplier: "Compte auxiliaire fournisseur",
};

export function AuxiliaryAccountField({
  kind,
  value,
  onChange,
}: {
  kind: PartnerAccountKind;
  /** Compte complet (4111001), ou chaîne vide. */
  value: string;
  onChange: (account: string) => void;
}) {
  const id = useId();
  // Collectif choisi avant qu'un numéro ne soit saisi.
  const [pickedRoot, setPickedRoot] = useState<string | undefined>();
  const { data: base } = useAuxiliaryAccountSuggestion(kind);
  const roots = base?.roots ?? [];
  const parts = splitAuxiliaryAccount(value, roots.map((item) => item.code));
  const root = value ? parts.root : pickedRoot ?? parts.root;
  const { data: suggestion } = useAuxiliaryAccountSuggestion(kind, root || undefined);

  const changeRoot = (next: string) => {
    setPickedRoot(next);
    if (parts.number) onChange(composeAuxiliaryAccount(next, parts.number) ?? "");
  };

  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-body font-medium text-muted">
        {LABELS[kind]}
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label={`Compte collectif ${kind === "customer" ? "client" : "fournisseur"}`}
          value={root}
          onChange={(event) => changeRoot(event.target.value)}
          className="h-10 min-w-0 max-w-[15rem] flex-1 rounded-control border border-line bg-surface px-2 text-body text-ink"
        >
          {roots.map((item) => (
            <option key={item.code} value={item.code}>
              {item.code} — {item.label}
            </option>
          ))}
        </select>
        <Input
          id={id}
          inputMode="numeric"
          autoComplete="off"
          value={parts.number}
          onChange={(event) => {
            setPickedRoot(root);
            const account = composeAuxiliaryAccount(root, event.target.value);
            // Un chiffre de trop est ignoré : la longueur du compte est fixe.
            if (account !== null) onChange(account);
          }}
          placeholder="N°"
          aria-describedby={`${id}-hint`}
          className="w-24 tabular-nums"
        />
        {!value && suggestion?.account && (
          <Button
            type="button"
            variant="outline"
            onClick={() => {
              setPickedRoot(suggestion.root);
              onChange(suggestion.account ?? "");
            }}
          >
            Attribuer le n° {suggestion.number}
          </Button>
        )}
      </div>
      <p id={`${id}-hint`} className="mt-1 text-tiny text-muted">
        {value ? (
          <>
            Grand livre auxiliaire :{" "}
            <span className="font-semibold tabular-nums text-ink">{value}</span>
          </>
        ) : (
          "Facultatif. À attribuer aux tiers réguliers."
        )}
      </p>
    </div>
  );
}
