/**
 * Saisie du compte auxiliaire d'un tiers.
 *
 * L'utilisateur ne saisit que le **numéro** ; le compte collectif (4111, 4011…)
 * est affiché devant et peut être changé (groupe, État…). Le prochain numéro
 * libre est proposé, jamais imposé : un client de passage n'en a pas besoin.
 *
 * Pour un « autre tiers », aucun compte ne s'impose : on choisit la classe, puis
 * le compte, et le prochain numéro libre est repris aussitôt.
 */
"use client";

import { useEffect, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuxiliaryAccountSuggestion } from "@/hooks/useCRM";
import {
  ACCOUNT_CLASSES,
  composeAuxiliaryAccount,
  splitAuxiliaryAccount,
  type PartnerAccountKind,
} from "@/lib/auxiliary-account";

const LABELS: Record<PartnerAccountKind, string> = {
  customer: "Compte auxiliaire client",
  supplier: "Compte auxiliaire fournisseur",
  other: "Compte comptable",
};

const ROOT_LABELS: Record<PartnerAccountKind, string> = {
  customer: "Compte collectif client",
  supplier: "Compte collectif fournisseur",
  other: "Compte de la classe",
};

const SELECT =
  "h-10 min-w-0 rounded-control border border-line bg-surface px-2 text-body text-ink focus:border-primary focus:outline-none focus:ring-2 focus:ring-[var(--btn-ring)]";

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
  const free = kind === "other";
  // Collectif choisi avant qu'un numéro ne soit saisi.
  const [pickedRoot, setPickedRoot] = useState<string | undefined>();
  const [pickedClass, setPickedClass] = useState<string | undefined>();
  // Compte dont le prochain numéro libre est attendu du serveur.
  const [awaitedRoot, setAwaitedRoot] = useState<string | null>(null);
  const { data: base } = useAuxiliaryAccountSuggestion(kind);
  const roots = base?.roots ?? [];
  const length = base?.length ?? 7;
  const parts = splitAuxiliaryAccount(value, roots.map((item) => item.code));
  const root = value ? parts.root : pickedRoot ?? (free ? "" : parts.root);
  const { data: suggestion } = useAuxiliaryAccountSuggestion(kind, root || undefined);

  const classNo = pickedClass ?? (root.charAt(0) || "4");
  const shown = free ? roots.filter((item) => item.code.startsWith(classNo)) : roots;
  const number = value ? parts.number : "";

  const changeRoot = (next: string) => {
    setPickedRoot(next);
    if (free) {
      onChange("");
      setAwaitedRoot(next || null);
    } else if (number) {
      onChange(composeAuxiliaryAccount(next, number, length) ?? "");
    }
  };

  useEffect(() => {
    if (!awaitedRoot || suggestion?.root !== awaitedRoot) return;
    setAwaitedRoot(null);
    if (suggestion.account) onChange(suggestion.account);
  }, [awaitedRoot, suggestion, onChange]);

  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-body font-medium text-muted">
        {LABELS[kind]}
      </label>
      <div className="flex flex-wrap items-center gap-2">
        {free && (
          <select
            aria-label="Classe du plan comptable"
            value={classNo}
            onChange={(event) => {
              setPickedClass(event.target.value);
              changeRoot("");
            }}
            className={`${SELECT} w-full sm:w-auto`}
          >
            {Object.entries(ACCOUNT_CLASSES).map(([code, label]) => (
              <option key={code} value={code}>
                Classe {code} — {label}
              </option>
            ))}
          </select>
        )}
        <select
          aria-label={ROOT_LABELS[kind]}
          value={root}
          onChange={(event) => changeRoot(event.target.value)}
          className={`${SELECT} flex-1 ${free ? "" : "max-w-[15rem]"}`}
        >
          {free && <option value="">— Choisir un compte —</option>}
          {shown.map((item) => (
            <option key={item.code} value={item.code}>
              {item.code} — {item.label}
            </option>
          ))}
        </select>
        <Input
          id={id}
          inputMode="numeric"
          autoComplete="off"
          disabled={!root}
          value={number}
          onChange={(event) => {
            setPickedRoot(root);
            const account = composeAuxiliaryAccount(root, event.target.value, length);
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
        ) : free ? (
          "Choisissez la classe, puis le compte : le numéro du tiers suit."
        ) : (
          "Facultatif. À attribuer aux tiers réguliers."
        )}
      </p>
    </div>
  );
}
