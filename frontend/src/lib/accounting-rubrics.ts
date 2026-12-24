/**
 * Regroupement des pages de la Comptabilité par usage — logique pure.
 *
 * Les libellés, adresses et permissions viennent de `nav-config`. Une page qui
 * y serait ajoutée sans être rangée ici apparaît sous « Autres » : elle ne peut
 * pas disparaître de l'écran.
 */
import { NAV_ITEMS, isNavGroup, type NavLeaf } from "./nav-config";

const ROOT = "/dashboard/accounting";

const RUBRICS: { label: string; pages: string[] }[] = [
  { label: "États financiers", pages: ["balance", "income", "sheet", "cash-flow"] },
  { label: "Écritures", pages: ["entries", "ledger", "partner-ledger", "allocations"] },
  { label: "Suivi des tiers", pages: ["aged-balance", "payment-schedule", "credit-notes"] },
  { label: "Fiscalité et biens", pages: ["vat", "fiscal-regime", "fixed-assets"] },
  { label: "Clôture et contrôle", pages: ["fiscal-year", "audit"] },
];

export interface AccountingRubric {
  label: string;
  items: NavLeaf[];
}

export function accountingRubrics(
  isAllowed: (permission?: string) => boolean = () => true,
): AccountingRubric[] {
  const leaves = (NAV_ITEMS.find((item) => item.href === ROOT)?.children ?? [])
    .flatMap((child) => (isNavGroup(child) ? child.items : [child]))
    .filter((leaf) => isAllowed(leaf.permission));

  const ranked = RUBRICS.map(({ label, pages }) => ({
    label,
    items: pages.flatMap((page) =>
      leaves.filter((leaf) => leaf.href === `${ROOT}/${page}`),
    ),
  }));
  const placed = new Set(ranked.flatMap((rubric) => rubric.items));
  const others = leaves.filter((leaf) => !placed.has(leaf));
  return [...ranked, { label: "Autres", items: others }].filter(
    (rubric) => rubric.items.length > 0,
  );
}
