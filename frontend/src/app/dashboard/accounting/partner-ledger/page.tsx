/**
 * Page Grand livre auxiliaire — mouvements comptables d'un tiers.
 *
 * Affiche, pour un client ou un fournisseur, les lignes d'écriture publiées qui
 * le portent (``JournalEntryLine.partner_id``), avec le solde progressif. C'est
 * le pendant analytique de la balance âgée : ici on voit *comment* le solde du
 * tiers s'est construit (factures, règlements, avoirs, lettrages).
 */
"use client";

import { useState } from "react";
import { Card, CardDescription } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { partnerLabel } from "@/lib/auxiliary-account";
import { formatCurrency, formatDate } from "@/lib/utils";
import { usePartnerLedger } from "@/hooks/useAccounting";
import { useClients, useSuppliers } from "@/hooks/useCRM";

export default function PartnerLedgerPage() {
  const [partnerType, setPartnerType] = useState<"customer" | "supplier">(
    "customer",
  );
  const [partnerId, setPartnerId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const { data: clients = [] } = useClients();
  const { data: suppliers = [] } = useSuppliers();
  const partners = partnerType === "customer" ? clients : suppliers;

  const query = usePartnerLedger(
    partnerId ? Number(partnerId) : null,
    dateFrom,
    dateTo,
    partnerType,
  );
  const data = query.data ?? null;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-page font-semibold leading-tight text-ink">
            Grand livre auxiliaire
          </h1>
          <p className="text-body text-muted">
            Mouvements comptables d&apos;un tiers, avec solde progressif
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <div className="flex rounded-control border border-line">
            {(["customer", "supplier"] as const).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => {
                  setPartnerType(t);
                  setPartnerId("");
                }}
                className={`px-3 py-1.5 text-body font-medium ${
                  partnerType === t
                    ? "rounded bg-[var(--btn-primary-bg)] text-white"
                    : "text-muted hover:text-ink"
                }`}
              >
                {t === "customer" ? "Clients" : "Fournisseurs"}
              </button>
            ))}
          </div>
          <div>
            <label htmlFor="accounting-partner-ledger-1" className="mb-1 block text-small text-muted">Tiers</label>
            <select id="accounting-partner-ledger-1"
              value={partnerId}
              onChange={(e) => setPartnerId(e.target.value)}
              className="h-10 w-64 rounded-control border border-line bg-surface px-2 text-body"
            >
              <option value="">— sélectionner un tiers —</option>
              {partners.map((p) => (
                <option key={p.id} value={p.id}>
                  {partnerLabel(
                    p.name,
                    partnerType === "customer" ? p.customer_account : p.supplier_account,
                  )}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="accounting-partner-ledger-2" className="mb-1 block text-small text-muted">Du</label>
            <Input id="accounting-partner-ledger-2"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="w-40"
            />
          </div>
          <div>
            <label htmlFor="accounting-partner-ledger-3" className="mb-1 block text-small text-muted">Au</label>
            <Input id="accounting-partner-ledger-3"
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="w-40"
            />
          </div>
        </div>
      </div>

      <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardDescription>Solde d&apos;ouverture</CardDescription>
          <p className="mt-1 text-page font-semibold leading-tight tabular-nums text-ink">
            {data ? formatCurrency(data.opening_balance) : "—"}
          </p>
          <p className="mt-1 text-small text-muted">
            {data
              ? partnerLabel(data.partner_name, data.auxiliary_account)
              : "Sélectionnez un tiers"}
          </p>
        </Card>
        <Card>
          <CardDescription>Débit de la période</CardDescription>
          <p className="mt-1 text-page font-semibold leading-tight tabular-nums text-ink">
            {data ? formatCurrency(data.total_debit) : "—"}
          </p>
          <p className="mt-1 text-small text-muted">
            Factures et débits du tiers
          </p>
        </Card>
        <Card>
          <CardDescription>Crédit de la période</CardDescription>
          <p className="mt-1 text-page font-semibold leading-tight tabular-nums text-ink">
            {data ? formatCurrency(data.total_credit) : "—"}
          </p>
          <p className="mt-1 text-small text-muted">
            Règlements et avoirs
          </p>
        </Card>
        <Card>
          <CardDescription>Solde de clôture</CardDescription>
          <p
            className={`mt-1 text-page font-semibold leading-tight tabular-nums ${
              data && data.closing_balance > 0
                ? "text-warning"
                : "text-ink"
            }`}
          >
            {data ? formatCurrency(data.closing_balance) : "—"}
          </p>
          <p className="mt-1 text-small text-muted">
            {data
              ? data.closing_balance > 0
                ? partnerType === "customer"
                  ? "Créance à recouvrer"
                  : "Solde débiteur (avance versée)"
                : data.closing_balance < 0
                ? partnerType === "customer"
                  ? "Solde créditeur (avance reçue)"
                  : "Dette fournisseur"
                : "Compte soldé"
              : "Ouverture + débit − crédit"}
          </p>
        </Card>
      </div>

      <Card className="overflow-x-auto p-0">
        <div className="border-b border-line px-4 py-3">
          <h2 className="font-semibold text-ink">
            {data
              ? `Grand livre ${partnerLabel(data.partner_name, data.auxiliary_account)}`
              : "Mouvements"}
          </h2>
          <p className="text-small text-muted">
            Écritures publiées portant ce tiers, du plus ancien au plus récent.
          </p>
        </div>
        <table className="w-full text-body">
          <thead>
            <tr className="border-b border-line text-left text-micro font-semibold uppercase tracking-[0.06em] text-muted [&_th]:font-semibold">
              <th className="px-4 py-2">Date</th>
              <th className="px-3 py-2">Référence</th>
              <th className="px-3 py-2">Journal</th>
              <th className="px-3 py-2">Compte</th>
              <th className="px-3 py-2">Libellé</th>
              <th className="px-3 py-2 text-right">Débit</th>
              <th className="px-3 py-2 text-right">Crédit</th>
              <th className="px-4 py-2 text-right">Solde</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {!partnerId && (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-faint">
                  Sélectionnez un tiers pour afficher son grand livre.
                </td>
              </tr>
            )}
            {partnerId && query.isLoading && (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-faint">
                  Chargement…
                </td>
              </tr>
            )}
            {partnerId && !query.isLoading && (data?.lines.length ?? 0) === 0 && (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-faint">
                  Aucun mouvement comptable pour ce tiers sur la période —
                  vérifiez que ses factures et règlements sont comptabilisés.
                </td>
              </tr>
            )}
            {data?.lines.map((l) => (
              <tr key={`${l.entry_id}-${l.account_code}`} className="hover:bg-subtle">
                <td className="px-4 py-2 tabular-nums text-muted">
                  {formatDate(l.entry_date)}
                </td>
                <td className="px-3 py-2 tabular-nums text-small text-muted">
                  {l.reference}
                </td>
                <td className="px-3 py-2">
                  <span className="rounded bg-subtle px-2 py-0.5 text-small font-medium text-muted">
                    {l.journal_code}
                  </span>
                </td>
                <td className="px-3 py-2 tabular-nums text-small text-muted">
                  {l.account_code}
                </td>
                <td className="px-3 py-2 text-muted">{l.label ?? "—"}</td>
                <td className="px-3 py-2 text-right tabular-nums text-ink">
                  {l.debit ? formatCurrency(l.debit) : ""}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-ink">
                  {l.credit ? formatCurrency(l.credit) : ""}
                </td>
                <td className="px-4 py-2 text-right font-semibold tabular-nums text-ink">
                  {formatCurrency(l.balance)}
                </td>
              </tr>
            ))}
            {data && data.lines.length > 0 && (
              <tr className="border-t border-line bg-subtle font-semibold">
                <td className="px-4 py-2" colSpan={5}>
                  Total de la période
                </td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {formatCurrency(data.total_debit)}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {formatCurrency(data.total_credit)}
                </td>
                <td className="px-4 py-2 text-right tabular-nums">
                  {formatCurrency(data.closing_balance)}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
