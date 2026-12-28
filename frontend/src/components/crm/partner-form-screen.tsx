/**
 * Écran « Ajouter un tiers » — fournisseur, compte client ou autre tiers.
 *
 * Le même formulaire sert aux Contacts et aux Achats, en création comme en
 * modification.
 */
"use client";

import { useEffect, useState } from "react";
import { Layers, PenLine, Undo2 } from "lucide-react";

import { AuxiliaryAccountField } from "@/components/crm/auxiliary-account-field";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import { FormScreen } from "@/components/ui/form-screen";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { usePermission } from "@/hooks/useAuth";
import {
  useCreatePartner,
  useRestorePartnerOverride,
  useUpdatePartner,
} from "@/hooks/useCRM";
import { useCreateSupplier, useUpdateSupplier } from "@/hooks/usePurchases";
import { handleApiError } from "@/lib/api/client";
import {
  emptyPartnerForm,
  isClient,
  isSupplier,
  OTHER_TYPES,
  PARTNER_KINDS,
  partnerFormError,
  partnerFormValues,
  partnerPayload,
  type PartnerFormValues,
  type PartnerKind,
} from "@/lib/partner-form";
import { canRestoreGroupVersion, socleState } from "@/lib/socle";
import type { Partner, Supplier } from "@/lib/types";
import { cn } from "@/lib/utils";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Ouvert par son adresse (`/contacts/new`) plutôt que par un bouton. */
  routed?: boolean;
  /** Fiche à modifier ; absente, le formulaire crée un tiers. */
  partner?: Partner | Supplier | null;
  /** Nature proposée à l'ouverture. */
  defaultKind?: PartnerKind;
  /** Nom déjà saisi ailleurs, repris dans la fiche à créer. */
  defaultName?: string;
  /** Module Achats : enregistre avec les droits d'achat. */
  fromPurchases?: boolean;
  onSaved?: (partner: Partner | Supplier) => void;
}

export function PartnerFormScreen({
  open,
  onOpenChange,
  routed = false,
  partner = null,
  defaultKind = "client",
  defaultName = "",
  fromPurchases = false,
  onSaved,
}: Props) {
  const isEdit = partner !== null;
  const can = usePermission();
  // Un acheteur sans droit sur les contacts n'ajoute que des fournisseurs.
  const supplierOnly = fromPurchases && (isEdit || !can("partner:create"));

  const createPartner = useCreatePartner();
  const updatePartner = useUpdatePartner();
  const createSupplier = useCreateSupplier();
  const updateSupplier = useUpdateSupplier();
  const restorePartner = useRestorePartnerOverride();
  const confirm = useConfirm();

  const [values, setValues] = useState<PartnerFormValues>(() =>
    emptyPartnerForm(defaultKind),
  );
  const [error, setError] = useState<string | null>(null);

  // Chaque ouverture repart de la fiche, ou d'un formulaire vierge.
  useEffect(() => {
    if (!open) return;
    setError(null);
    setValues(
      partner
        ? partnerFormValues(partner)
        : { ...emptyPartnerForm(defaultKind), name: defaultName },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps -- une relecture de la fiche en arrière-plan n'efface pas la saisie en cours
  }, [open, partner?.id, defaultKind, defaultName]);

  const set = (patch: Partial<PartnerFormValues>) =>
    setValues((current) => ({ ...current, ...patch }));
  const pending = [createPartner, updatePartner, createSupplier, updateSupplier].some(
    (mutation) => mutation.isPending,
  );
  const socle = partner && !fromPurchases ? (partner as Partner) : null;

  const submit = async () => {
    const invalid = partnerFormError(values, isEdit);
    setError(invalid);
    if (invalid) return;
    const data = partnerPayload(values, isEdit);
    try {
      let saved: Partner | Supplier;
      if (supplierOnly) {
        // Les Achats ne connaissent ni le rôle ni les autres comptes du tiers.
        const supplier = {
          name: data.name,
          code: data.code,
          phone: data.phone,
          email: data.email,
          payment_terms_days: data.payment_terms_days,
          delivery_days: data.delivery_days,
          supplier_account: data.supplier_account,
          addresses: data.addresses,
        };
        saved = partner
          ? await updateSupplier.mutateAsync({ id: partner.id, data: supplier })
          : await createSupplier.mutateAsync(supplier);
      } else {
        saved = partner
          ? await updatePartner.mutateAsync({ id: partner.id, data })
          : await createPartner.mutateAsync(data);
      }
      onOpenChange(false);
      onSaved?.(saved);
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  /** « Rétablir la version groupe » (D-06) : supprime la personnalisation. */
  const restore = async () => {
    if (!partner) return;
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
      await restorePartner.mutateAsync(partner.id);
      onOpenChange(false);
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  return (
    <FormScreen
      open={open}
      onOpenChange={onOpenChange}
      routed={routed}
      title={
        isEdit
          ? `Modifier « ${partner.name} »`
          : supplierOnly
            ? "Ajouter un fournisseur"
            : "Ajouter un tiers"
      }
      description={
        supplierOnly ? undefined : "Fournisseur, client ou autre tiers, avec son compte."
      }
      error={error}
      pending={pending}
      submitLabel={isEdit ? "Enregistrer les modifications" : "Ajouter"}
      onSubmit={submit}
    >
      {/* Socle partagé (D-06) : la nature de la fiche est annoncée avant toute
          saisie — modifier une fiche du groupe crée une version locale. */}
      {socleState(socle) === "group" && (
        <p className="flex items-start gap-2 rounded-control bg-info-soft p-3 text-body text-info">
          <Layers className="mt-0.5 h-4 w-4 shrink-0" />
          Fiche partagée par tous les établissements. Depuis un établissement,
          l&apos;enregistrement en crée une version locale, sans changer celle du groupe.
        </p>
      )}
      {canRestoreGroupVersion(socle) && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-control bg-primary-soft p-3 text-body text-primary">
          <span className="flex items-start gap-2">
            <PenLine className="mt-0.5 h-4 w-4 shrink-0" />
            Version personnalisée pour votre établissement.
          </span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void restore()}
            disabled={restorePartner.isPending}
          >
            <Undo2 className="h-4 w-4" />
            Rétablir la version groupe
          </Button>
        </div>
      )}

      {!supplierOnly && (
        <fieldset>
          <legend className="mb-1.5 text-body font-medium text-muted">
            Type de tiers
          </legend>
          <div className="grid gap-2 sm:grid-cols-3">
            {PARTNER_KINDS.map((kind) => (
              <label
                key={kind.key}
                className={cn(
                  "flex cursor-pointer items-start gap-2 rounded-control border p-3",
                  values.kind === kind.key
                    ? "border-primary bg-primary-soft"
                    : "border-line hover:bg-subtle",
                )}
              >
                <input
                  type="radio"
                  name="partner-kind"
                  checked={values.kind === kind.key}
                  onChange={() => set({ kind: kind.key })}
                  className="mt-1 accent-primary"
                />
                <span>
                  <span className="block text-body font-medium text-ink">{kind.label}</span>
                  <span className="block text-small text-muted">{kind.hint}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
      )}

      {values.kind === "other" && (
        <Field
          label="Type du tiers"
          required
          hint="Choisissez une proposition ou saisissez le vôtre."
        >
          {({ id, describedBy }) => (
            <>
              <Input
                id={id}
                aria-describedby={describedBy}
                list={`${id}-types`}
                maxLength={60}
                value={values.otherType}
                onChange={(e) => set({ otherType: e.target.value })}
                placeholder="Ex. : Associé, Bailleur…"
              />
              <datalist id={`${id}-types`}>
                {OTHER_TYPES.map((type) => (
                  <option key={type} value={type} />
                ))}
              </datalist>
            </>
          )}
        </Field>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Nom ou raison sociale" required className="sm:col-span-2">
          {({ id }) => (
            <Input
              id={id}
              value={values.name}
              onChange={(e) => set({ name: e.target.value })}
              placeholder="Ex. : Boutique Chez Fatou"
            />
          )}
        </Field>
        <Field label="Téléphone">
          {({ id }) => (
            <Input
              id={id}
              type="tel"
              value={values.phone}
              onChange={(e) => set({ phone: e.target.value })}
              placeholder="+225 …"
            />
          )}
        </Field>
        <Field label="E-mail">
          {({ id }) => (
            <Input
              id={id}
              type="email"
              value={values.email}
              onChange={(e) => set({ email: e.target.value })}
            />
          )}
        </Field>
        <Field label="Adresse">
          {({ id }) => (
            <Input
              id={id}
              value={values.street}
              onChange={(e) => set({ street: e.target.value })}
              placeholder="Rue, quartier…"
            />
          )}
        </Field>
        <Field label="Ville">
          {({ id }) => (
            <Input
              id={id}
              value={values.city}
              onChange={(e) => set({ city: e.target.value })}
            />
          )}
        </Field>
        <Field label="Code interne">
          {({ id }) => (
            <Input
              id={id}
              maxLength={30}
              value={values.code}
              onChange={(e) => set({ code: e.target.value })}
            />
          )}
        </Field>
        {values.kind !== "other" && (
          <Field label="Délai de paiement (jours)">
            {({ id }) => (
              <NumberInput
                id={id}
                min="0"
                value={values.paymentTerms}
                onChange={(v, raw) => set({ paymentTerms: raw === "" ? "" : String(v) })}
              />
            )}
          </Field>
        )}
        {isSupplier(values) && (
          <Field label="Délai de livraison (jours)">
            {({ id }) => (
              <NumberInput
                id={id}
                min="0"
                value={values.deliveryDays}
                onChange={(v, raw) => set({ deliveryDays: raw === "" ? "" : String(v) })}
              />
            )}
          </Field>
        )}
      </div>

      {values.kind !== "other" && !supplierOnly && (
        <label className="flex cursor-pointer items-center gap-2 text-body text-ink">
          <input
            type="checkbox"
            checked={values.both}
            onChange={(e) => set({ both: e.target.checked })}
            className="h-4 w-4 accent-primary"
          />
          {values.kind === "client"
            ? "Ce client est aussi un fournisseur"
            : "Ce fournisseur est aussi un client"}
        </label>
      )}

      {isClient(values) && !supplierOnly && (
        <AuxiliaryAccountField
          kind="customer"
          value={values.customerAccount}
          onChange={(customerAccount) => set({ customerAccount })}
        />
      )}
      {(isSupplier(values) || supplierOnly) && (
        <AuxiliaryAccountField
          kind="supplier"
          value={values.supplierAccount}
          onChange={(supplierAccount) => set({ supplierAccount })}
        />
      )}
      {values.kind === "other" && (
        <AuxiliaryAccountField
          kind="other"
          value={values.otherAccount}
          onChange={(otherAccount) => set({ otherAccount })}
        />
      )}
    </FormScreen>
  );
}
