/**
 * Hooks pour la nomenclature des documents (Paramètres → Documents).
 *
 * Config stockée dans le paramètre JSON `doc_nomenclature` :
 *   { quote: { prefix, padding, reset, suffix_type, suffix_custom }, ... }
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

export interface DocNomenclature {
  prefix: string;
  padding: number;
  reset: "never" | "month" | "quarter" | "semester" | "year";
  suffix_type: "none" | "mmaa" | "aaaa" | "custom";
  suffix_custom: string;
  /** Place du suffixe : après la série (`…-000123-0127`) ou avant. */
  suffix_position: "after" | "before";
}

export type NomenclatureMap = Record<string, DocNomenclature>;

export const NOMENCLATURE_KEY = ["settings", "doc_nomenclature"];

export const DOC_MODELS: { key: string; label: string }[] = [
  { key: "quote", label: "Devis" },
  { key: "order", label: "Commandes" },
  { key: "invoice", label: "Factures" },
  { key: "delivery", label: "Bons de livraison" },
  { key: "payment", label: "Reçus / Paiements" },
  { key: "expense", label: "Dépenses" },
  { key: "employee", label: "Matricules employés" },
  { key: "payroll_contract", label: "Contrats de travail" },
  { key: "payslip", label: "Bulletins de paie" },
  { key: "payroll_run", label: "Lots de paie" },
  { key: "journal", label: "Écritures comptables" },
  { key: "product", label: "Références produits" },
];

/** Libellé d'un type de séquence (repli : le code du modèle). */
export const DOC_MODEL_LABELS: Record<string, string> = Object.fromEntries(
  DOC_MODELS.map((m) => [m.key, m.label]),
);

/**
 * Module backend dont dépend chaque séquence : une séquence rattachée à un
 * module **désactivé** n'est pas listée dans Paramètres → Séquences.
 */
export const MODEL_MODULE: Record<string, string> = {
  quote: "sales",
  order: "sales",
  invoice: "invoicing",
  delivery: "delivery",
  payment: "payments",
  expense: "finance",
  journal: "accounting",
  product: "catalogue",
  employee: "payroll",
  payroll_contract: "payroll",
  payslip: "payroll",
  payroll_run: "payroll",
};

/** Séquence **en vigueur** : règle appliquée + état du compteur. */
export interface SequenceEntry {
  model: string;
  prefix: string;
  padding: number;
  reset: DocNomenclature["reset"];
  suffix_type: DocNomenclature["suffix_type"];
  suffix_custom: string;
  /** Vrai dès qu'un numéro a été émis (compteur existant). */
  in_use: boolean;
  last_number: number;
  /** Prochaine référence (aperçu, sans consommer le compteur). */
  next_reference: string;
  /** Forme d'un numéro émis sans internet par un poste relais. */
  offline_reference?: string;
}

export const SEQUENCES_KEY = ["settings", "sequences"];

/** Réponse de ``/core/settings/sequences`` : compteurs du site actif (D-03). */
export interface SequencesPayload {
  agency_id: number | null;
  /** Code court de l'établissement, segment inséré dans les numéros. */
  agency_code: string;
  sequences: SequenceEntry[];
}

async function fetchSequences(): Promise<SequencesPayload> {
  const res = await apiClient.get("/core/settings/sequences");
  return {
    agency_id: (res.data?.agency_id ?? null) as number | null,
    agency_code: (res.data?.agency_code ?? "") as string,
    sequences: (res.data?.sequences ?? []) as SequenceEntry[],
  };
}

export function useSequences() {
  return useQuery({
    queryKey: SEQUENCES_KEY,
    queryFn: fetchSequences,
    select: (payload) => payload.sequences,
  });
}

/**
 * Établissement de la numérotation : identifiant et code court.
 *
 * Même requête que `useSequences` (clé partagée) : aucun appel supplémentaire.
 */
export function useSequenceScope(): { id: number | null; code: string } {
  const { data } = useQuery({
    queryKey: SEQUENCES_KEY,
    queryFn: fetchSequences,
    select: (payload) => ({ id: payload.agency_id, code: payload.agency_code }),
  });
  return data ?? { id: null, code: "" };
}

export const DEFAULT_NOMENCLATURE: DocNomenclature = {
  prefix: "",
  padding: 6,
  reset: "year",
  suffix_type: "none",
  suffix_custom: "",
  suffix_position: "after",
};

/**
 * Convertit la valeur brute du paramètre en nomenclature exploitable.
 *
 * Les anciennes versions enregistraient parfois une chaîne JSON doublement
 * encodée. Une valeur corrompue par un spread de chaîne produit quant à elle
 * un objet dont les clés sont des positions (`0`, `1`, …) : il ne faut surtout
 * pas l'exposer à l'interface, qui tenterait sinon de rendre des millions de
 * lignes. Dans ces cas, les valeurs par défaut du backend reprennent la main.
 */
export function asNomenclatureMap(value: unknown): NomenclatureMap {
  let data: unknown = value;
  for (let i = 0; i < 3 && typeof data === "string"; i += 1) {
    try {
      data = JSON.parse(data);
    } catch {
      return {};
    }
  }
  if (!data || typeof data !== "object" || Array.isArray(data)) return {};
  const entries = Object.entries(data as Record<string, unknown>);
  if (entries.length > 0 && entries.every(([key]) => /^\d+$/.test(key))) {
    return {};
  }
  return data as NomenclatureMap;
}

/** Réponse de ``/core/settings/doc_nomenclature`` : valeur effective + portée. */
interface NomenclaturePayload {
  config: NomenclatureMap;
  /** ``agency`` | ``company`` | ``global`` | ``default`` (aucune règle). */
  scope: string;
}

async function fetchNomenclature(): Promise<NomenclaturePayload> {
  const res = await apiClient.get("/core/settings/doc_nomenclature");
  return {
    config: asNomenclatureMap(res.data?.value),
    scope: (res.data?.scope ?? "") as string,
  };
}

export function useNomenclature() {
  return useQuery({
    queryKey: NOMENCLATURE_KEY,
    queryFn: fetchNomenclature,
    select: (payload) => payload.config,
  });
}

/**
 * Niveau de la règle appliquée (D-07) : ``global``, ``company``, ``agency`` ou
 * ``default`` (aucune règle en base, valeurs du code).
 */
export function useNomenclatureScope(): string {
  const { data } = useQuery({
    queryKey: NOMENCLATURE_KEY,
    queryFn: fetchNomenclature,
    select: (payload) => payload.scope,
  });
  return data ?? "";
}

/**
 * Enregistre la nomenclature.
 *
 * ``agencyId`` renseigné → **surcharge de cet établissement** (D-07) ; omis, la
 * règle écrite reste au niveau de l'entreprise.
 */
export function useSaveNomenclature() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      config,
      agencyId,
    }: {
      config: NomenclatureMap;
      agencyId?: number | null;
    }) => {
      await apiClient.post("/core/settings/", {
        key: "doc_nomenclature",
        // Le service sérialise une seule fois les paramètres de type « json ».
        value: config,
        type: "json",
        is_public: true,
        ...(agencyId ? { agency_id: agencyId } : {}),
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: NOMENCLATURE_KEY });
      queryClient.invalidateQueries({ queryKey: SEQUENCES_KEY });
    },
  });
}

/** « Revenir au réglage du groupe » : supprime la surcharge du site (D-07). */
export function useResetNomenclature() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (): Promise<void> => {
      await apiClient.delete("/core/settings/doc_nomenclature/override");
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: NOMENCLATURE_KEY });
      queryClient.invalidateQueries({ queryKey: SEQUENCES_KEY });
    },
  });
}

/** Suffixe daté, à la date donnée : MMAA (« 0127 ») ou AAAA (« 2027 »). */
export function dateSuffix(type: "mmaa" | "aaaa", now = new Date()): string {
  const year = String(now.getFullYear());
  return type === "aaaa"
    ? year
    : `${String(now.getMonth() + 1).padStart(2, "0")}${year.slice(-2)}`;
}

/** Aperçu local de la référence, composé comme le fait le serveur. */
export function previewReference(
  cfg: DocNomenclature,
  { code = "", number = 1, now = new Date() }: { code?: string; number?: number; now?: Date } = {},
): string {
  const pad = Math.min(8, Math.max(3, cfg.padding || 6));
  let suffix = "";
  if (cfg.suffix_type === "mmaa" || cfg.suffix_type === "aaaa") {
    suffix = dateSuffix(cfg.suffix_type, now);
  } else if (cfg.suffix_type === "custom") {
    suffix = (cfg.suffix_custom || "").trim();
  }
  const prefix = (cfg.prefix || "").trim().replace(/^-+|-+$/g, "");
  const serial = String(number).padStart(pad, "0");
  const tail = cfg.suffix_position === "before" ? [suffix, serial] : [serial, suffix];
  return [prefix, code, ...tail].filter(Boolean).join("-");
}

/**
 * Prochaine référence selon la règle **à l'écran**, enregistrée ou non.
 *
 * Règle inchangée : la référence du serveur fait foi. Sinon elle est recomposée
 * avec le même numéro ; changer la réinitialisation ouvre une nouvelle période,
 * donc une série qui repart à 1 (sauf « Jamais », qui continue).
 */
export function nextReference(
  saved: DocNomenclature,
  edited: DocNomenclature,
  state: { next: string; lastNumber: number; code: string },
): { reference: string; changed: boolean } {
  const { code } = state;
  const changed = (Object.keys(DEFAULT_NOMENCLATURE) as (keyof DocNomenclature)[]).some(
    (field) =>
      saved[field] !== edited[field] &&
      // Le texte personnalisé ne compte que si ce suffixe est choisi.
      (field !== "suffix_custom" || edited.suffix_type === "custom") &&
      (field !== "suffix_position" || edited.suffix_type !== "none"),
  );
  if (!changed && state.next) return { reference: state.next, changed };
  let number = edited.reset === "never" ? state.lastNumber + 1 : 1;
  if (saved.reset === edited.reset) {
    const head = [saved.prefix.trim().replace(/^-+|-+$/g, ""), code].filter(Boolean).join("-");
    const serial = state.next.startsWith(head)
      ? (saved.suffix_position === "before" ? /(\d+)$/ : /^-?(\d+)/).exec(
          state.next.slice(head.length),
        )
      : null;
    number = serial ? Number(serial[1]) : state.lastNumber + 1;
  }
  return { reference: previewReference(edited, { code, number }), changed };
}
