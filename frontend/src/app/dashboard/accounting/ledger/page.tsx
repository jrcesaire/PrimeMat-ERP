/**
 * Page Grand livre — mouvements d'un compte du plan comptable.
 *
 * Complète la balance (soldes par compte) : ici on suit le détail des
 * mouvements d'un compte, avec le solde progressif et les soldes d'ouverture
 * et de clôture de la période. Le code du compte est saisi librement (411,
 * 4431, 601…) — l'endpoint ``/financial/ledger/{account_code}`` existait déjà
 * côté API, cette page le rend accessible.
 */
"use client";

import { useState } from "react";
import { Card, CardDescription } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { formatCurrency, formatDate } from "@/lib/utils";
import { useAccountLedger } from "@/hooks/useAccounting";

export default function AccountLedgerPage() {
  const [accountCode, setAccountCode] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const query = useAccountLedger(accountCode.trim(), dateFrom, dateTo);
  const data = query.data ?? null;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-page font-semibold leading-tight text-ink">Grand livre</h1>
          <p className="text-body text-muted">
            Mouvements d&apos;un compte du plan comptable, avec solde progressif
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <div>
            <label htmlFor="accounting-ledger-1" className="mb-1 block text-small text-muted">
              Compte
            </label>
            <Input id="accounting-ledger-1"
              value={accountCode}
              onChange={(e) => setAccountCode(e.target.value)}
              placeholder="ex. 411, 4431, 601"
              className="w-40"
            />
          </div>
          <div>
            <label htmlFor="accounting-ledger-2" className="mb-1 block text-small text-muted">Du</label>
            <Input id="accounting-ledger-2"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="w-40"
            />
          </div>
          <div>
            <label htmlFor="accounting-ledger-3" className="mb-1 block text-small text-muted">Au</label>
            <Input id="accounting-ledger-3"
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
            {data ? `${data.account_code} — ${data.account_name}` : "Saisissez un compte"}
          </p>
        </Card>
        <Card>
          <CardDescription>Débit de la période</CardDescription>
          <p className="mt-1 text-page font-semibold leading-tight tabular-nums text-ink">
            {data ? formatCurrency(data.total_debit) : "—"}
          </p>
          <p className="mt-1 text-small text-muted">
            {data ? `${data.movements.length} mouvement(s)` : "—"}
          </p>
        </Card>
        <Card>
          <CardDescription>Crédit de la période</CardDescription>
          <p className="mt-1 text-page font-semibold leading-tight tabular-nums text-ink">
            {data ? formatCurrency(data.total_credit) : "—"}
          </p>
          <p className="mt-1 text-small text-muted">
            Écritures publiées uniquement
          </p>
        </Card>
        <Card>
          <CardDescription>Solde de clôture</CardDescription>
          <p
            className={`mt-1 text-page font-semibold leading-tight tabular-nums ${
              data && data.closing_balance < 0 ? "text-info" : "text-ink"
            }`}
          >
            {data ? formatCurrency(data.closing_balance) : "—"}
          </p>
          <p className="mt-1 text-small text-muted">
            {data && data.closing_balance < 0
              ? "Solde créditeur"
              : "Solde débiteur"}
          </p>
        </Card>
      </div>

      <Card className="overflow-x-auto p-0">
        <div className="border-b border-line px-4 py-3">
          <h2 className="font-semibold text-ink">Mouvements</h2>
          <p className="text-small text-muted">
            Écritures publiées, du plus ancien au plus récent.
          </p>
        </div>
        <table className="w-full text-body">
          <thead>
            <tr className="border-b border-line text-left text-micro font-semibold uppercase tracking-[0.06em] text-muted [&_th]:font-semibold">
              <th className="px-4 py-2">Date</th>
              <th className="px-3 py-2">Référence</th>
              <th className="px-3 py-2">Journal</th>
              <th className="px-3 py-2">Libellé</th>
              <th className="px-3 py-2 text-right">Débit</th>
              <th className="px-3 py-2 text-right">Crédit</th>
              <th className="px-4 py-2 text-right">Solde</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {!accountCode.trim() && (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-faint">
                  Saisissez un code de compte (411, 4431, 601…) pour afficher
                  son grand livre.
                </td>
              </tr>
            )}
            {accountCode.trim() && query.isLoading && (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-faint">
                  Chargement…
                </td>
              </tr>
            )}
            {accountCode.trim() &&
              !query.isLoading &&
              (data?.movements.length ?? 0) === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-faint">
                    Aucun mouvement sur ce compte pour la période.
                  </td>
                </tr>
              )}
            {data?.movements.map((m, index) => (
              <tr key={`${m.entry_id}-${index}`} className="hover:bg-subtle">
                <td className="px-4 py-2 tabular-nums text-muted">
                  {formatDate(m.entry_date)}
                </td>
                <td className="px-3 py-2 tabular-nums text-small text-muted">
                  {m.reference}
                </td>
                <td className="px-3 py-2">
                  <span className="rounded bg-subtle px-2 py-0.5 text-small font-medium text-muted">
                    {m.journal_code}
                  </span>
                </td>
                <td className="px-3 py-2 text-muted">{m.label ?? "—"}</td>
                <td className="px-3 py-2 text-right tabular-nums text-ink">
                  {m.debit ? formatCurrency(m.debit) : ""}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-ink">
                  {m.credit ? formatCurrency(m.credit) : ""}
                </td>
                <td className="px-4 py-2 text-right font-semibold tabular-nums text-ink">
                  {formatCurrency(m.balance)}
                </td>
              </tr>
            ))}
            {data && data.movements.length > 0 && (
              <tr className="border-t border-line bg-subtle font-semibold">
                <td className="px-4 py-2" colSpan={4}>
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
