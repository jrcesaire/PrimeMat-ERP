/**
 * Autocomplete client — saisie libre, suggestions, création à la volée.
 *
 * - Tape ≥ 2 caractères → recherche API (`/crm/partners?search=…`)
 * - Si des clients correspondent → sélection dans la liste
 * - Sinon deux actions :
 *   1. « Créer et continuer » — crée le client (nom seul) et le sélectionne
 *   2. « Créer et compléter » — crée puis ouvre le formulaire détaillé
 *      (téléphone, e-mail, adresse…) avant de reprendre le devis
 */
"use client";

import { FormDialog } from "@/components/ui/form-dialog";
import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, UserPlus, PencilLine } from "lucide-react";
import { AuxiliaryAccountField } from "@/components/crm/auxiliary-account-field";
import { apiClient, handleApiError } from "@/lib/api/client";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import type { Partner } from "@/lib/types";

interface Props {
  value: number | null;
  onChange: (partnerId: number | null) => void;
  /** Nom du client déjà enregistré, affiché à la réouverture du document. */
  selectedLabel?: string | null;
  /** Nombre de propositions affichées au clic sur un champ vide. */
  limit?: number;
}

interface QuickForm {
  name: string;
  phone: string;
  email: string;
  city: string;
  line_1: string;
  account: string;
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
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<Partner | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [form, setForm] = useState<QuickForm>({
    name: "", phone: "", email: "", city: "", line_1: "", account: ""
  });
  const boxRef = useRef<HTMLDivElement>(null);
  const [initialized, setInitialized] = useState(false);

  /** Charge les premiers clients (propositions par défaut au clic). */
  const loadProposals = useCallback(async () => {
    try {
      const res = await apiClient.get(
        `/crm/partners?role=client&limit=${limit}`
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
          `/crm/partners?role=client&search=${encodeURIComponent(q)}&limit=${limit}`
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


  const createPartner = async (detailed: boolean) => {
    if (!query.trim() || busy) return;
    // Garde-fou : un client sélectionné ne doit jamais être recréé (le nom
    // déjà porté par la fiche ne doit pas générer un doublon).
    if (value !== null) return;
    setBusy(true);
    try {
      const res = await apiClient.post("/crm/partners", {
        name: query.trim(),
        role: "client",
        entity_type: "individual",
      });
      const p: Partner = res.data;
      onChange(p.id);
      setSelectedName(p.name);
      setQuery(p.name);
      setResults([]);
      setOpen(false);
      if (detailed) {
        setEditing(p);
        setForm({
          name: p.name, phone: p.phone ?? "", email: p.email ?? "",
          city: "", line_1: "", account: p.customer_account ?? "",
        });
      }
    } finally {
      setBusy(false);
    }
  };

  const saveDetails = async () => {
    if (!editing || busy) return;
    setBusy(true);
    setSaveError(null);
    try {
      await apiClient.put(`/crm/partners/${editing.id}`, {
        name: form.name || editing.name,
        phone: form.phone || undefined,
        email: form.email || undefined,
        customer_account: form.account,
      });
      if (form.line_1 || form.city) {
        await apiClient.post(`/crm/partners/${editing.id}/addresses`, {
          address_type: "delivery",
          line_1: form.line_1 || undefined,
          city: form.city || undefined,
          is_primary: true,
        });
      }
      setEditing(null);
    } catch (error: unknown) {
      setSaveError(handleApiError(error).message);
    } finally {
      setBusy(false);
    }
  };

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
            ) : (
              <>
                <Button
                  size="sm"
                  className="flex w-full items-center gap-2"
                  disabled={busy}
                  onClick={() => createPartner(false)}
                >
                  <UserPlus className="h-4 w-4" />
                  {query.trim()
                    ? `Créer « ${query.trim()} » et continuer le devis`
                    : "Créer un client et continuer le devis"}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  className="mt-2 flex w-full items-center gap-2"
                  disabled={busy}
                  onClick={() => createPartner(true)}
                >
                  <PencilLine className="h-4 w-4" />
                  Créer et compléter le contact
                </Button>
              </>
            )}
          </div>
        </div>
      )}

      <FormDialog
        open={editing !== null}
        onOpenChange={(open) => !open && setEditing(null)}
        title="Compléter le contact"
        error={saveError}
        pending={busy}
        onSubmit={saveDetails}
      >
            <div className="space-y-3">
              <div>
                <label htmlFor="crm-client-autocomplete-1" className="mb-1 block text-small font-medium text-muted">Nom</label>
                <Input id="crm-client-autocomplete-1" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="crm-client-autocomplete-2" className="mb-1 block text-small font-medium text-muted">Téléphone</label>
                  <Input id="crm-client-autocomplete-2" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
                </div>
                <div>
                  <label htmlFor="crm-client-autocomplete-3" className="mb-1 block text-small font-medium text-muted">E-mail</label>
                  <Input id="crm-client-autocomplete-3" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
                </div>
              </div>
              <div>
                <label htmlFor="crm-client-autocomplete-4" className="mb-1 block text-small font-medium text-muted">Adresse</label>
                <Input id="crm-client-autocomplete-4" value={form.line_1} onChange={(e) => setForm({ ...form, line_1: e.target.value })} placeholder="Rue, quartier…" />
              </div>
              <div>
                <label htmlFor="crm-client-autocomplete-5" className="mb-1 block text-small font-medium text-muted">Ville</label>
                <Input id="crm-client-autocomplete-5" value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} />
              </div>
            </div>
            <div>
              <AuxiliaryAccountField
                kind="customer"
                value={form.account}
                onChange={(account) => setForm({ ...form, account })}
              />
            </div>
      </FormDialog>
    </div>
  );
}
