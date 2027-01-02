/**
 * Autocomplete client — saisie libre, suggestions, création à la volée.
 *
 * - Tape ≥ 2 caractères → recherche API (`/crm/partners?search=…`)
 * - Si des clients correspondent → sélection dans la liste
 * - Sinon :
 *   1. « Créer « nom » et continuer » — crée le client (nom seul) et le choisit
 *   2. « Créer avec ses coordonnées » — ouvre la fiche client, nom déjà rempli ;
 *      seule proposition tant qu'aucun nom n'est saisi. Rien n'est créé avant
 *      l'enregistrement de la fiche.
 */
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, UserPlus, PencilLine } from "lucide-react";
import { PartnerFormScreen } from "@/components/crm/partner-form-screen";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { usePermission } from "@/hooks/useAuth";
import { useCreatePartner } from "@/hooks/useCRM";
import { apiClient, handleApiError } from "@/lib/api/client";
import type { Partner } from "@/lib/types";

interface Props {
  value: number | null;
  onChange: (partnerId: number | null) => void;
  /** Nom du client déjà enregistré, affiché à la réouverture du document. */
  selectedLabel?: string | null;
  /** Nombre de propositions affichées au clic sur un champ vide. */
  limit?: number;
}

export function ClientAutocomplete({
  value,
  onChange,
  selectedLabel,
  limit = 5,
}: Props) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Partner[]>([]);
  const [selectedName, setSelectedName] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  /** Fiche client ouverte pour une création complète. */
  const [formOpen, setFormOpen] = useState(false);
  const createPartner = useCreatePartner();
  const canCreate = usePermission()("partner:create");
  const boxRef = useRef<HTMLDivElement>(null);
  const [initialized, setInitialized] = useState(false);

  /** Charge les premiers clients (propositions par défaut au clic). */
  const loadProposals = useCallback(async () => {
    try {
      const res = await apiClient.get(
        `/crm/partners?role=client&archived=false&limit=${limit}`
      );
      setResults(res.data ?? []);
      setOpen(true);
    } catch {
      setResults([]);
    }
  }, [limit]);

  /** Recherche full-text dès que l'utilisateur tape. Retourne une fonction d'annulation. */
  const search = useCallback((q: string) => {
    let cancelled = false;
    const t = setTimeout(async () => {
      if (cancelled) return;
      try {
        const res = await apiClient.get(
          `/crm/partners?role=client&archived=false&search=${encodeURIComponent(q)}&limit=${limit}`
        );
        if (cancelled) return;
        setResults(res.data ?? []);
        setOpen(true);
      } catch {
        if (!cancelled) setResults([]);
      }
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [limit]);

  useEffect(() => {
    // Réinitialise la sélection quand la valeur externe change.
    if (value && selectedName && query === selectedName) return;
    if (!value) {
      setSelectedName(null);
    }
  }, [value, selectedName, query]);

  useEffect(() => {
    if (value === null || !selectedLabel || selectedName !== null) return;
    setSelectedName(selectedLabel);
    setQuery(selectedLabel);
  }, [value, selectedLabel, selectedName]);

  useEffect(() => {
    // Client déjà choisi : son nom n'est pas une recherche.
    if (selectedName !== null && query === selectedName) return;
    // Saisie utilisateur : recherche si ≥ 2 car., sinon vide.
    if (query.trim().length >= 2) {
      const cancel = search(query.trim());
      return () => cancel();
    }
    setResults([]);
  }, [query, search, selectedName]);

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node))
        setOpen(false);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);
  const select = (p: Partner) => {
    onChange(p.id);
    setSelectedName(p.name);
    setQuery(p.name);
    setOpen(false);
  };

  /** Un contact est déjà choisi : plus aucune proposition de création. */
  const selected = value !== null;

  const createByName = () =>
    createPartner.mutate(
      { name: query.trim(), role: "client", entity_type: "individual" },
      { onSuccess: select },
    );

  return (
    <div ref={boxRef} className="relative">
      <Input aria-label="Tapez le nom du client"
        value={query}
        onChange={(e) => {
          const next = e.target.value;
          setQuery(next);
          // Modifier le texte après sélection invalide le choix : l'utilisateur
          // peut alors créer ou choisir un autre contact.
          if (value !== null && next !== selectedName) {
            onChange(null);
            setSelectedName(null);
          }
        }}
        onFocus={() => {
          if (query.trim().length >= 2) {
            setOpen(true);
            return;
          }
          if (!initialized) {
            loadProposals();
            setInitialized(true);
          } else {
            setOpen(true);
          }
        }}
        placeholder="Tapez le nom du client…"
      />
      {open && (
        <div className="absolute z-20 mt-1 w-full rounded-control border border-line bg-surface shadow-lg">
          {results.length > 0 ? (
            results.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => select(p)}
                className="flex w-full items-center justify-between px-3 py-2 text-left text-body hover:bg-subtle"
              >
                <span className="font-medium text-ink">{p.name}</span>
                <span className="text-small text-muted">{p.phone ?? ""}</span>
              </button>
            ))
          ) : (
            <div className="px-3 py-2 text-small text-faint">
              Aucun client trouvé
            </div>
          )}
          <div className="border-t border-line p-2">
            {selected ? (
              <p className="flex items-center gap-2 px-1 py-1 text-small text-success">
                <CheckCircle2 className="h-4 w-4" />
                <span className="truncate">{selectedName} sélectionné</span>
              </p>
            ) : canCreate ? (
              <>
                {query.trim() && (
                  <Button
                    type="button"
                    size="sm"
                    className="mb-2 flex w-full items-center gap-2"
                    loading={createPartner.isPending}
                    onClick={createByName}
                  >
                    <UserPlus className="h-4 w-4" />
                    <span className="truncate">Créer « {query.trim()} » et continuer</span>
                  </Button>
                )}
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="flex w-full items-center gap-2"
                  disabled={createPartner.isPending}
                  onClick={() => {
                    createPartner.reset();
                    setOpen(false);
                    setFormOpen(true);
                  }}
                >
                  <PencilLine className="h-4 w-4" />
                  {query.trim() ? "Créer avec ses coordonnées" : "Créer un nouveau client"}
                </Button>
                {createPartner.isError && (
                  <Notice tone="danger" className="mt-2">
                    {handleApiError(createPartner.error).message}
                  </Notice>
                )}
              </>
            ) : (
              <p className="px-1 py-1 text-small text-muted">
                Votre compte ne permet pas de créer un client.
              </p>
            )}
          </div>
        </div>
      )}

      <PartnerFormScreen
        open={formOpen}
        onOpenChange={setFormOpen}
        defaultName={query.trim()}
        onSaved={(partner) => select(partner as Partner)}
      />
    </div>
  );
}
