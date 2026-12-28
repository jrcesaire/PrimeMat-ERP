/**
 * Formulaire « tiers » — logique pure, partagée par Contacts et Achats.
 *
 * On choisit d'abord la nature du tiers : fournisseur, compte client, ou autre
 * tiers (associé, bailleur…) dont le type est saisi librement. Un client peut
 * aussi être fournisseur, et inversement.
 */
import { partnerRole } from "@/lib/auxiliary-account";
import type { Partner, PartnerCreate, Supplier } from "@/lib/types";

export type PartnerKind = "supplier" | "client" | "other";

export const PARTNER_KINDS: { key: PartnerKind; label: string; hint: string }[] = [
  { key: "supplier", label: "Fournisseur", hint: "Vous lui achetez" },
  { key: "client", label: "Compte client", hint: "Vous lui vendez" },
  { key: "other", label: "Autre tiers", hint: "Associé, bailleur…" },
];

/** Suggestions de types d'« autre tiers » ; la saisie reste libre. */
export const OTHER_TYPES = [
  "Associé",
  "Bailleur",
  "Transporteur",
  "Organisme social",
  "Administration fiscale",
  "Établissement financier",
  "Assureur",
  "Débiteur divers",
  "Créditeur divers",
];

export interface PartnerFormValues {
  kind: PartnerKind;
  /** Client **et** fournisseur. */
  both: boolean;
  name: string;
  code: string;
  phone: string;
  email: string;
  /** Rue, quartier : imprimé sur les documents. */
  street: string;
  city: string;
  paymentTerms: string;
  deliveryDays: string;
  customerAccount: string;
  supplierAccount: string;
  otherType: string;
  otherAccount: string;
}

export function emptyPartnerForm(kind: PartnerKind): PartnerFormValues {
  return {
    kind,
    both: false,
    name: "",
    code: "",
    phone: "",
    email: "",
    street: "",
    city: "",
    paymentTerms: "",
    deliveryDays: "",
    customerAccount: "",
    supplierAccount: "",
    otherType: "",
    otherAccount: "",
  };
}

export function partnerFormValues(partner: Partner | Supplier): PartnerFormValues {
  const text = (value: string | number | null | undefined) =>
    value == null ? "" : String(value);
  const full = partner as Partial<Partner>;
  // La même que celle que le serveur met à jour.
  const address =
    partner.addresses?.find((item) => item.is_primary) ?? partner.addresses?.[0];
  return {
    kind:
      partner.role === "other"
        ? "other"
        : partner.role === "supplier"
          ? "supplier"
          : "client",
    both: partner.role === "both",
    name: partner.name,
    code: text(partner.code),
    phone: text(partner.phone),
    email: text(partner.email),
    street: text(address?.line_1),
    city: text(address?.city),
    paymentTerms: text(partner.payment_terms_days),
    deliveryDays: text(partner.delivery_days),
    customerAccount: text(full.customer_account),
    supplierAccount: text(partner.supplier_account),
    otherType: text(full.other_type),
    otherAccount: text(full.other_account),
  };
}

export const isClient = (values: PartnerFormValues) =>
  values.kind === "client" || (values.kind === "supplier" && values.both);

export const isSupplier = (values: PartnerFormValues) =>
  values.kind === "supplier" || (values.kind === "client" && values.both);

/** Premier défaut de saisie, ou `null`. */
export function partnerFormError(
  values: PartnerFormValues,
  isEdit: boolean,
): string | null {
  if (!values.name.trim()) return "Le nom est obligatoire.";
  if (values.kind === "other") {
    if (!values.otherType.trim()) return "Précisez le type de ce tiers.";
    if (!isEdit && !values.otherAccount) {
      return "Choisissez le compte comptable de ce tiers.";
    }
  }
  return null;
}

/**
 * Données envoyées. En modification, un champ vidé part vide pour être effacé ;
 * à la création, il est simplement omis.
 */
export function partnerPayload(
  values: PartnerFormValues,
  isEdit: boolean,
): PartnerCreate {
  const text = (value: string) => value.trim() || (isEdit ? "" : undefined);
  const days = (value: string) => (value === "" ? undefined : Number(value));
  const client = isClient(values);
  const supplier = isSupplier(values);
  const other = values.kind === "other";
  const city = values.city.trim();
  const line_1 = values.street.trim();
  return {
    name: values.name.trim(),
    role: other ? "other" : partnerRole(client, supplier),
    code: text(values.code),
    phone: text(values.phone),
    email: text(values.email),
    payment_terms_days: other ? undefined : days(values.paymentTerms),
    delivery_days: supplier ? days(values.deliveryDays) : undefined,
    customer_account: client ? values.customerAccount : "",
    supplier_account: supplier ? values.supplierAccount : "",
    other_type: other ? values.otherType.trim() : undefined,
    other_account: other ? values.otherAccount : "",
    addresses:
      city || line_1 || isEdit ? [{ address_type: "main", line_1, city }] : undefined,
  };
}
