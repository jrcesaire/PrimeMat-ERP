/**
 * Création / édition d'un contact (client ou fournisseur).
 * - Sans `?id=`  → création
 * - Avec `?id=`  → édition (pré-remplie)
 */
"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Layers, PenLine, Undo2 } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { AuxiliaryAccountField } from "@/components/crm/auxiliary-account-field";
import { useConfirm } from "@/components/ui/confirm";
import {
  useCreatePartner,
  usePartner,
  useRestorePartnerOverride,
  useUpdatePartner,
} from "@/hooks/useCRM";
import { partnerRole } from "@/lib/auxiliary-account";
import { canRestoreGroupVersion, socleState } from "@/lib/socle";

export default function NewContactPage() {
  return (
    <Suspense fallback={null}>
      <NewContactPageInner />
    </Suspense>
  );
}

function NewContactPageInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const editId = Number(searchParams.get("id")) || null;
  const createPartner = useCreatePartner();
  const updatePartner = useUpdatePartner();
  const restorePartner = useRestorePartnerOverride();
  const confirm = useConfirm();
  const { data: existing } = usePartner(editId ?? 0);

  const isEdit = !!editId;

  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [city, setCity] = useState("");
  const [isClient, setIsClient] = useState(true);
  const [isSupplier, setIsSupplier] = useState(false);
  const [customerAccount, setCustomerAccount] = useState("");
  const [supplierAccount, setSupplierAccount] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  /** « Rétablir la version groupe » (D-06) : supprime la personnalisation. */
  const handleRestore = async () => {
    if (!editId) return;
    const { confirmed } = await confirm({
      title: "Rétablir la version groupe ?",
      description:
        "Votre personnalisation sera définitivement supprimée : cet " +
        "établissement reverra la fiche partagée du groupe.",
      confirmLabel: "Rétablir",
      cancelLabel: "Annuler",
      tone: "warning",
    });
    if (!confirmed) return;
    try {
      await restorePartner.mutateAsync(editId);
      router.push("/dashboard/contacts");
    } catch {
      setError(
        "Rétablissement impossible : réessayez ou contactez un administrateur.",
      );
    }
  };

  // Pré-remplissage en mode édition (une seule fois)
  useEffect(() => {
    if (!existing || loaded) return;
    setLoaded(true);
    setName(existing.name);
    setPhone(existing.phone ?? "");
    setEmail(existing.email ?? "");
    setCity(existing.addresses?.[0]?.city ?? "");
    setIsClient(existing.role !== "supplier");
    setIsSupplier(existing.role === "supplier" || existing.role === "both");
    setCustomerAccount(existing.customer_account ?? "");
    setSupplierAccount(existing.supplier_account ?? "");
  }, [existing, loaded]);

  const handleSubmit = async () => {
    setError(null);
    if (!name.trim()) return setError("Nom requis.");
    if (!isClient && !isSupplier) {
      return setError("Indiquez si ce contact est client, fournisseur ou les deux.");
    }
    const data = {
      name: name.trim(),
      phone: phone || undefined,
      email: email || undefined,
      role: partnerRole(isClient, isSupplier),
      customer_account: isClient ? customerAccount : "",
      supplier_account: isSupplier ? supplierAccount : "",
      addresses: city ? [{ address_type: "main", city }] : undefined,
    };
    try {
      if (isEdit) {
        await updatePartner.mutateAsync({ id: editId, data });
      } else {
        await createPartner.mutateAsync(data);
      }
      router.push("/dashboard/contacts");
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail;
      setError(
        typeof detail === "string"
          ? detail
          : `Erreur lors de ${isEdit ? "la modification" : "la création"}`
      );
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-8">
      <div>
        <h1 className="text-page font-semibold leading-tight text-ink">
          {isEdit ? "Modifier le contact" : "Nouveau contact"}
        </h1>
        <p className="text-body text-muted">Client, fournisseur ou les deux</p>
      </div>

      {/* Socle partagé (D-06) : la nature de la fiche est annoncée avant toute
          saisie — modifier une fiche du groupe crée une version locale. */}
      {isEdit && socleState(existing) === "group" && (
        <div className="flex items-start gap-2 rounded-control bg-info-soft p-3 text-body text-info">
          <Layers className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            Fiche partagée par tous les établissements. Enregistrer créera une
            version propre à votre établissement : la fiche du groupe restera
            inchangée pour les autres sites.
          </span>
        </div>
      )}

      {isEdit && canRestoreGroupVersion(existing) && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-control bg-primary-soft p-3 text-body text-primary">
          <span className="flex items-start gap-2">
            <PenLine className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              Version personnalisée pour votre établissement. Les autres sites
              voient toujours la fiche du groupe.
            </span>
          </span>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleRestore()}
            disabled={restorePartner.isPending}
          >
            <Undo2 className="mr-1 h-4 w-4" />
            Rétablir la version groupe
          </Button>
        </div>
      )}

      <Card className="space-y-4 p-4">
        {error && <div className="rounded-control bg-danger-soft p-3 text-body text-danger">{error}</div>}
        <div>
          <label htmlFor="contacts-new-1" className="mb-1 block text-body font-medium text-muted">Nom *</label>
          <Input id="contacts-new-1" value={name} onChange={(e) => setName(e.target.value)} placeholder="Ex : Boutique Chez Fatou" />
        </div>
        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
          <div>
            <label htmlFor="contacts-new-2" className="mb-1 block text-body font-medium text-muted">Téléphone</label>
            <Input id="contacts-new-2" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+225 …" />
          </div>
          <div>
            <label htmlFor="contacts-new-3" className="mb-1 block text-body font-medium text-muted">E-mail</label>
            <Input id="contacts-new-3" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
        </div>
        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
          <div>
            <label htmlFor="contacts-new-4" className="mb-1 block text-body font-medium text-muted">Ville</label>
            <Input id="contacts-new-4" value={city} onChange={(e) => setCity(e.target.value)} />
          </div>
          <fieldset>
            <legend className="mb-1 text-body font-medium text-muted">Rôle *</legend>
            <div className="flex h-10 items-center gap-5">
              <label className="flex cursor-pointer items-center gap-2 text-body text-ink">
                <input
                  type="checkbox"
                  checked={isClient}
                  onChange={(e) => setIsClient(e.target.checked)}
                />
                Client
              </label>
              <label className="flex cursor-pointer items-center gap-2 text-body text-ink">
                <input
                  type="checkbox"
                  checked={isSupplier}
                  onChange={(e) => setIsSupplier(e.target.checked)}
                />
                Fournisseur
              </label>
            </div>
          </fieldset>
        </div>
        {isClient && (
          <AuxiliaryAccountField
            kind="customer"
            value={customerAccount}
            onChange={setCustomerAccount}
          />
        )}
        {isSupplier && (
          <AuxiliaryAccountField
            kind="supplier"
            value={supplierAccount}
            onChange={setSupplierAccount}
          />
        )}
        <div className="flex gap-2">
          <Button onClick={handleSubmit} disabled={createPartner.isPending || updatePartner.isPending}>
            {createPartner.isPending || updatePartner.isPending
              ? "Enregistrement…"
              : isEdit
                ? "Enregistrer les modifications"
                : "Créer le contact"}
          </Button>
          <Button variant="outline" onClick={() => router.push("/dashboard/contacts")}>
            Annuler
          </Button>
        </div>
      </Card>
    </div>
  );
}
