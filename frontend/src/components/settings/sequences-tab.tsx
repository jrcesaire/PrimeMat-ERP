/**
 * Onglet Paramètres → Séquences.
 *
 * N'affiche que les séquences **en vigueur** : les types réellement définis par
 * la nomenclature (`doc_nomenclature`) et rattachés à un module **actif** —
 * aucune liste statique. Pour chacune : la règle appliquée (préfixe, longueur
 * de série, réinitialisation, suffixe), le **dernier numéro émis** et la
 * **prochaine référence**.
 *
 * Le filigrane et les CGV restent dans l'onglet « Documents ».
 */
"use client";
import { NumberInput } from "@/components/ui/number-input";

import { useEffect, useState } from "react";
import { Hash, Loader2, PenLine, Undo2 } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { useModuleStates } from "@/hooks/useModules";
import {
  DEFAULT_NOMENCLATURE,
  DOC_MODELS,
  DOC_MODEL_LABELS,
  MODEL_MODULE,
  useNomenclature,
  useNomenclatureScope,
  useResetNomenclature,
  useSaveNomenclature,
  useSequenceScope,
  useSequences,
  dateSuffix,
  nextReference,
  type DocNomenclature,
} from "@/hooks/useNomenclature";

const RESET_OPTIONS: { value: DocNomenclature["reset"]; label: string }[] = [
  { value: "never", label: "Jamais" },
  { value: "month", label: "Mensuel" },
  { value: "quarter", label: "Trimestriel" },
  { value: "semester", label: "Semestriel" },
  { value: "year", label: "Annuel" },
];

const SUFFIX_OPTIONS: { value: DocNomenclature["suffix_type"]; label: string }[] = [
  { value: "none", label: "Aucun" },
  { value: "mmaa", label: `MMAA (ex. ${dateSuffix("mmaa")})` },
  { value: "aaaa", label: `AAAA (ex. ${dateSuffix("aaaa")})` },
  { value: "custom", label: "Personnalisé" },
];

export function SequencesTab() {
  const { data: config, isLoading } = useNomenclature();
  const {
    data: sequences,
    isLoading: loadingSequences,
    isError: stateUnavailable,
  } = useSequences();
  const { data: moduleStates } = useModuleStates();
  // Établissement actif (code court + identifiant) et portée de la nomenclature.
  const agency = useSequenceScope();
  const agencyCode = agency.code;
  const nomenclatureScope = useNomenclatureScope();
  const resetNomenclature = useResetNomenclature();
  const save = useSaveNomenclature();
  const [draft, setDraft] = useState<Record<string, DocNomenclature>>({});
  const [saved, setSaved] = useState(false);
  // D-07 : enregistrer la règle pour ce site plutôt que pour l'entreprise.
  const [scopeToAgency, setScopeToAgency] = useState(false);

  useEffect(() => {
    if (config) setDraft({ ...config });
  }, [config]);

  // Le site a ses propres réglages : enregistrer pour le groupe n'aurait aucun
  // effet visible ici, la règle du site restant prioritaire.
  useEffect(() => {
    if (nomenclatureScope === "agency") setScopeToAgency(true);
  }, [nomenclatureScope]);

  // Modules actifs — `null` tant que la liste n'est pas chargée (ou vide, ce qui
  // ne renseigne pas) : on n'applique alors aucun filtre, pour ne jamais
  // masquer les séquences par erreur.
  const activeModules =
    moduleStates && moduleStates.length > 0
      ? new Set(
          moduleStates
            .filter((m) => m.is_active && m.status === "active")
            .map((m) => m.name),
        )
      : null;

  // La **nomenclature est la source** des séquences en vigueur : la liste
  // s'affiche donc toujours. L'endpoint d'état (dernier n° émis, prochaine
  // référence) l'enrichit **quand il est disponible** — sans lui, on retombe
  // sur l'aperçu calculé localement.
  const stateByModel = new Map((sequences ?? []).map((s) => [s.model, s]));
  // Types affichés = ceux de la nomenclature ; si celle-ci est vide (valeur
  // enregistrée vide, ou service non chargé), on retombe sur la liste complète
  // des types connus — les séquences ne peuvent donc **jamais** disparaître.
  const configuredModels = Object.keys(config ?? {});
  const sourceModels = configuredModels.length
    ? configuredModels
    : DOC_MODELS.map((m) => m.key);
  const visible = sourceModels
    .filter((model) => {
      const moduleName = MODEL_MODULE[model];
      return !moduleName || !activeModules || activeModules.has(moduleName);
    })
    .map((model) => {
      const rule = { ...DEFAULT_NOMENCLATURE, ...(config?.[model] ?? {}) };
      const state = stateByModel.get(model);
      return {
        model,
        rule,
        inUse: state?.in_use ?? false,
        lastNumber: state?.last_number ?? 0,
        next: state?.next_reference ?? "",
        offline: state?.offline_reference ?? "",
      };
    });

  const update = (model: string, patch: Partial<DocNomenclature>) =>
    setDraft((d) => ({
      ...d,
      [model]: { ...DEFAULT_NOMENCLATURE, ...d[model], ...patch },
    }));

  const handleSave = async () => {
    setSaved(false);
    // On enregistre l'**union** : séquences affichées + surcharges locales.
    // Écrire un objet partiel (ou vide) effacerait la nomenclature et ferait
    // disparaître toutes les séquences.
    const payload: Record<string, DocNomenclature> = { ...draft };
    for (const entry of visible) {
      payload[entry.model] = {
        ...DEFAULT_NOMENCLATURE,
        ...entry.rule,
        ...(draft[entry.model] ?? {}),
      };
    }
    if (Object.keys(payload).length === 0) return;
    await save.mutateAsync({
      config: payload,
      // Surcharge d'établissement si l'option est cochée (D-07), sinon règle
      // d'entreprise/globale comme auparavant.
      agencyId: scopeToAgency ? agency.id : null,
    });
    setSaved(true);
    setTimeout(() => setSaved(false), 3000);
  };

  /** « Revenir au réglage du groupe » : supprime la surcharge du site. */
  const handleResetScope = async () => {
    setSaved(false);
    await resetNomenclature.mutateAsync();
    setScopeToAgency(false);
  };

  const loading = isLoading || loadingSequences;

  return (
    <Card className="p-6">
      <h2 className="mb-1 flex items-center gap-2 text-title font-semibold">
        <Hash className="h-5 w-5 text-info" />
        Séquences en vigueur
      </h2>
      <p className="mb-5 text-body text-muted">
        Format : <span className="tabular-nums">PRÉFIXE-CODE-SERIE-SUFFIXE</span> — ex.{" "}
        <span className="tabular-nums">
          MAT{agencyCode ? `-${agencyCode}` : ""}-0001
        </span>{" "}
        (matricule d&apos;un salarié) ou{" "}
        <span className="tabular-nums">
          FAC{agencyCode ? `-${agencyCode}` : ""}-000123-{dateSuffix("mmaa")}
        </span>
        . Chaque établissement possède sa propre série, préfixée par son code.
        Seules les séquences réellement utilisées par les modules{" "}
        <strong>activés</strong> sont listées.
      </p>
      {agencyCode && (
        <p className="mb-5 inline-flex items-center gap-2 rounded-chip bg-info-soft px-3 py-1 text-small text-info">
          <Hash className="h-3.5 w-3.5" />
          Numérotation de l&apos;établissement actif — code{" "}
          <span className="tabular-nums font-semibold">{agencyCode}</span>
        </p>
      )}
      {nomenclatureScope === "agency" && (
        <p className="mb-5 flex flex-wrap items-center gap-3 rounded-control bg-primary-soft px-3 py-2 text-small text-primary">
          <PenLine className="h-3.5 w-3.5 shrink-0" />
          <span>
            Réglages propres à cet établissement
            {agencyCode ? ` (${agencyCode})` : ""}. Les autres sites conservent la
            règle du groupe.
          </span>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleResetScope()}
            disabled={resetNomenclature.isPending}
          >
            <Undo2 className="mr-1 h-4 w-4" />
            Revenir au réglage du groupe
          </Button>
        </p>
      )}
      {stateUnavailable && (
        <p className="mb-5 rounded-control bg-warning-soft px-3 py-2 text-small text-warning">
          L&apos;état des compteurs est indisponible : les séquences restent
          modifiables et la prochaine référence est estimée localement.
        </p>
      )}
      {loading ? (
        <p className="flex items-center gap-2 text-muted">
          <Loader2 className="h-4 w-4 animate-spin" /> Chargement…
        </p>
      ) : visible.length === 0 ? (
        <p className="text-body text-muted">
          Aucune séquence en vigueur : activez les modules concernés ou définissez
          une nomenclature.
        </p>
      ) : (
        <div className="space-y-4">
          {visible.map((entry) => {
            const key = entry.model;
            const cfg = { ...DEFAULT_NOMENCLATURE, ...draft[key] };
            const label = DOC_MODEL_LABELS[key] ?? key;
            const { reference, changed } = nextReference(entry.rule, cfg, {
              next: entry.next,
              lastNumber: entry.lastNumber,
              code: agencyCode,
            });
            return (
              <div key={key} className="rounded-card border border-line p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-medium text-ink">{label}</h3>
                  <div className="flex flex-wrap items-center gap-2">
                    {entry.inUse ? (
                      <span className="rounded-control bg-success-soft px-2 py-0.5 text-small text-success">
                        Dernier n° émis : {entry.lastNumber}
                      </span>
                    ) : (
                      <span className="rounded-control bg-subtle px-2 py-0.5 text-small text-muted">
                        Prête — aucun numéro émis
                      </span>
                    )}
                    <span className="rounded-control bg-info-soft px-3 py-1 tabular-nums text-body text-info">
                      Prochaine : {reference}
                    </span>
                    {changed && (
                      <span className="rounded-control bg-warning-soft px-2 py-0.5 text-small text-warning">
                        À enregistrer
                      </span>
                    )}
                  </div>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div>
                    <label className="mb-1 block text-small font-medium text-muted">
                      Préfixe
                    </label>
                    <Input aria-label="Préfixe"
                      value={cfg.prefix}
                      onChange={(e) =>
                        update(key, { prefix: e.target.value.toUpperCase() })
                      }
                      placeholder="DEV"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-small font-medium text-muted">
                      Longueur de la série
                    </label>
                    <NumberInput aria-label="Longueur de la série"
                      min={3}
                      max={8}
                      value={cfg.padding}
                      onChange={(v) => update(key, { padding: v || 6 })}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-small font-medium text-muted">
                      Réinitialisation
                    </label>
                    <select aria-label="Réinitialisation"
                      className="w-full rounded-control border border-line px-3 py-2 text-body"
                      value={cfg.reset}
                      onChange={(e) =>
                        update(key, {
                          reset: e.target.value as DocNomenclature["reset"],
                        })
                      }
                    >
                      {RESET_OPTIONS.map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-small font-medium text-muted">
                      Suffixe
                    </label>
                    <select aria-label="Suffixe"
                      className="w-full rounded-control border border-line px-3 py-2 text-body"
                      value={cfg.suffix_type}
                      onChange={(e) =>
                        update(key, {
                          suffix_type: e.target
                            .value as DocNomenclature["suffix_type"],
                        })
                      }
                    >
                      {SUFFIX_OPTIONS.map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                {cfg.suffix_type !== "none" && (
                  <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    <div>
                      <label className="mb-1 block text-small font-medium text-muted">
                        Place du suffixe
                      </label>
                      <select aria-label="Place du suffixe"
                        className="w-full rounded-control border border-line px-3 py-2 text-body"
                        value={cfg.suffix_position}
                        onChange={(e) =>
                          update(key, {
                            suffix_position: e.target
                              .value as DocNomenclature["suffix_position"],
                          })
                        }
                      >
                        <option value="after">Après la série</option>
                        <option value="before">Avant la série</option>
                      </select>
                    </div>
                    {cfg.suffix_type === "custom" && (
                      <div>
                        <label className="mb-1 block text-small font-medium text-muted">
                          Suffixe personnalisé
                        </label>
                        <Input aria-label="Suffixe personnalisé"
                          value={cfg.suffix_custom}
                          onChange={(e) => update(key, { suffix_custom: e.target.value })}
                          placeholder="GEA"
                        />
                      </div>
                    )}
                  </div>
                )}
                {entry.offline && !changed && (
                  <p className="mt-3 text-small text-muted">
                    Sans internet :{" "}
                    <span className="tabular-nums text-ink">{entry.offline}</span>
                  </p>
                )}
              </div>
            );
          })}
        </div>
      )}

      <div className="mt-5 flex flex-wrap items-center gap-4">
        <Button onClick={handleSave} disabled={save.isPending || loading}>
          {save.isPending ? "Enregistrement…" : "Enregistrer les séquences"}
        </Button>
        {agencyCode && (
          <label className="flex items-center gap-2 text-body text-muted">
            <Switch
              checked={scopeToAgency}
              onCheckedChange={setScopeToAgency}
              label="Enregistrer pour cet établissement uniquement"
            />
            Enregistrer pour cet établissement uniquement
          </label>
        )}
        {saved && (
          <span className="text-body text-success">
            Séquences enregistrées ✓ — appliquées aux prochains numéros.
          </span>
        )}
      </div>
    </Card>
  );
}

