"use client";
import { usePartners } from "@/hooks/useCRM";
import { Select } from "@/components/ui/select";
import { FormDialog } from "@/components/ui/form-dialog";
import { NumberInput } from "@/components/ui/number-input";

import { useState } from "react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatCurrency, formatDate } from "@/lib/utils";
import {
  useCreditNotes,
  useCreateCreditNote,
  useIssueCreditNote,
  useApplyCreditNote,
} from "@/hooks/useAccounting";
import type {
  CreditNote,
  CreditNoteCreate,
  CreditNoteIssue,
  CreditNoteApply,
} from "@/lib/types";

type CnStatus = "draft" | "issued" | "applied";
type CnType = "customer" | "supplier";

const STATUS_LABEL: Record<string, { label: string; className: string }> = {
  draft: { label: "Brouillon", className: "bg-subtle text-muted" },
  issued: { label: "Émis", className: "bg-info-soft text-info" },
  applied: { label: "Imputé", className: "bg-success-soft text-success" },
};
const TYPE_LABEL: Record<string, string> = { customer: "Client", supplier: "Fournisseur" };

function errMsg(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: string } } })
    ?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  return fallback;
}

export default function CreditNotesPage() {
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [typeFilter, setTypeFilter] = useState<string>("");
  const [openCreate, setOpenCreate] = useState(false);
  const [openApply, setOpenApply] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [cnType, setCnType] = useState<CnType>("customer");
  const [partnerId, setPartnerId] = useState("");
  const [amountUntaxed, setAmountUntaxed] = useState("");
  const [taxAmount, setTaxAmount] = useState("");
  const [amountTotal, setAmountTotal] = useState("");
  const [creditDate, setCreditDate] = useState("");
  const [reason, setReason] = useState("");

  const [applyId, setApplyId] = useState("");
  const [applyInvoiceId, setApplyInvoiceId] = useState("");
  const [applyAmount, setApplyAmount] = useState("");

  const { data: notes = [], isLoading } = useCreditNotes({
    status: statusFilter || undefined,
    type: typeFilter || undefined,
  });
  const { data: partners = [] } = usePartners(
    cnType === "customer" ? "client" : "supplier",
  );
  const createCn = useCreateCreditNote();
  const issueCn = useIssueCreditNote();
  const applyCn = useApplyCreditNote();

  const handleCreate = async () => {
    setError(null);
    const payload: CreditNoteCreate = {
      type: cnType,
      partner_id: partnerId ? Number(partnerId) : undefined,
      amount_untaxed: amountUntaxed ? Number(amountUntaxed) : 0,
      tax_amount: taxAmount ? Number(taxAmount) : 0,
      amount_total: amountTotal ? Number(amountTotal) : 0,
      credit_date: creditDate || undefined,
      reason: reason || undefined,
    };
    try {
      await createCn.mutateAsync(payload);
      setOpenCreate(false);
      setCnType("customer");
      setPartnerId("");
      setAmountUntaxed("");
      setTaxAmount("");
      setAmountTotal("");
      setCreditDate("");
      setReason("");
    } catch (err: unknown) {
      setError(errMsg(err, "Impossible de créer l'avoir."));
    }
  };

  const handleIssue = async (id: number, reference: string) => {
    setError(null);
    try {
      await issueCn.mutateAsync({ id, data: {} });
    } catch (err: unknown) {
      setError(errMsg(err, `Impossible d'émettre l'avoir ${reference}.`));
    }
  };

  const handleApply = async () => {
    setError(null);
    if (!applyId || !applyInvoiceId) {
      setError("Choisissez un avoir et une facture.");
      return;
    }
    try {
      await applyCn.mutateAsync({
        id: Number(applyId),
        data: {
          invoice_id: Number(applyInvoiceId),
          amount_to_apply: applyAmount ? Number(applyAmount) : undefined,
        },
      });
      setOpenApply(false);
      setApplyId("");
      setApplyInvoiceId("");
      setApplyAmount("");
    } catch (err: unknown) {
      setError(errMsg(err, "Impossible d'imputer l'avoir."));
    }
  };

  const total = notes.reduce((s, n) => s + (n.amount_total ?? 0), 0);
  const issuedTotal = notes
    .filter((n) => n.status === "issued")
    .reduce((s, n) => s + (n.amount_total ?? 0), 0);
  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-page font-semibold leading-tight text-ink">Avoirs / notes de crédit</h1>
          <p className="text-body text-muted">
            Notes de crédit client et fournisseur (SYSCOHADA / OHADA)
          </p>
        </div>
        <Button
          onClick={() => {
            setError(null);
            setOpenCreate(true);
          }}
        >
          Nouvel avoir
        </Button>
      </div>

      {error && !openCreate && !openApply && (
        <div className="rounded-control border border-danger/35 bg-danger-soft px-4 py-3 text-body text-danger">
          {error}
        </div>
      )}

      <Card className="p-4">
        <div className="flex flex-wrap items-center gap-4 text-body">
          <span className="font-medium text-muted">Filtres :</span>
          <div className="flex items-center gap-2">
            <span className="text-muted">Statut</span>
            {["", "draft", "issued", "applied"].map((s) => (
              <button
                key={s}
                onClick={() => setStatusFilter(s)}
                className={`px-3 py-1 text-small rounded border ${
                  statusFilter === s
                    ? "bg-[var(--btn-primary-bg)] text-white border-primary"
                    : "bg-surface text-muted border-line hover:bg-subtle"
                }`}
              >
                {s ? STATUS_LABEL[s]?.label ?? s : "Tous"}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-muted">Type</span>
            {["", "customer", "supplier"].map((t) => (
              <button
                key={t}
                onClick={() => setTypeFilter(t)}
                className={`px-3 py-1 text-small rounded border ${
                  typeFilter === t
                    ? "bg-[var(--btn-primary-bg)] text-white border-primary"
                    : "bg-surface text-muted border-line hover:bg-subtle"
                }`}
              >
                {t ? TYPE_LABEL[t] : "Tous"}
              </button>
            ))}
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card className="p-4">
          <p className="text-small text-muted">Total avoirs</p>
          <p className="text-title font-semibold text-ink">
            {formatCurrency(total)} ({notes.length})
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-small text-muted">À imputer (émis)</p>
          <p className="text-title font-semibold text-ink">
            {formatCurrency(issuedTotal)}
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-small text-muted">Déjà imputés</p>
          <p className="text-title font-semibold text-ink">
            {notes.filter((n) => n.status === "applied").length}
          </p>
        </Card>
      </div>
      <Card className="overflow-hidden">
        <div className="border-b border-line bg-subtle px-4 py-3">
          <h2 className="text-body font-semibold text-ink">Liste des avoirs</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-line text-left text-small text-muted">
                <th className="px-4 py-3 tabular-nums">Référence</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Partenaire</th>
                <th className="px-4 py-3 text-right">HT</th>
                <th className="px-4 py-3 text-right">TVA</th>
                <th className="px-4 py-3 text-right">TTC</th>
                <th className="px-4 py-3">Statut</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {isLoading ? (
                <tr>
                  <td colSpan={9} className="px-4 py-10 text-center text-body text-faint">
                    Chargement…
                  </td>
                </tr>
              ) : notes.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-10 text-center text-body text-faint">
                    Aucun avoir trouvé.
                  </td>
                </tr>
              ) : (
                notes.map((n) => (
                  <tr key={n.id} className="hover:bg-subtle">
                    <td className="px-4 py-3 tabular-nums text-small font-medium text-ink">
                      {n.reference}
                    </td>
                    <td className="px-4 py-3 text-muted">
                      {formatDate(n.credit_date)}
                    </td>
                    <td className="px-4 py-3 text-muted">
                      {TYPE_LABEL[n.type]}
                    </td>
                    <td className="px-4 py-3 text-muted">
                      {n.partner_id ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-muted">
                      {formatCurrency(n.amount_untaxed)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-muted">
                      {formatCurrency(n.tax_amount)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums font-medium">
                      {formatCurrency(n.amount_total)}
                    </td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-small font-medium ${STATUS_LABEL[n.status]?.className ?? "bg-subtle text-muted"}`}>
                        {STATUS_LABEL[n.status]?.label ?? n.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex items-center justify-end gap-1">
                        {n.status === "draft" && (
                          <Button
                            size="sm"
                            onClick={() => handleIssue(n.id, n.reference)}
                            disabled={issueCn.isPending}
                            className="h-7 w-7 text-success hover:bg-success-soft disabled:opacity-50"
                            title={`Émettre ${n.reference}`}
                          >
                            ✓
                          </Button>
                        )}
                        {n.status === "issued" && (
                          <Button
                            size="sm"
                            onClick={() => {
                              setApplyId(String(n.id));
                              setApplyInvoiceId("");
                              setApplyAmount("");
                              setOpenApply(true);
                            }}
                            disabled={applyCn.isPending}
                            className="h-7 w-7 text-info hover:bg-info-soft disabled:opacity-50"
                            title={`Imputer ${n.reference}`}
                          >
                            ⇨
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>
      <FormDialog
        open={openCreate}
        onOpenChange={setOpenCreate}
        title="Nouvel avoir"
        description="Enregistré en brouillon, à valider ensuite."
        error={error}
        pending={createCn.isPending}
        submitLabel="Créer l'avoir"
        onSubmit={handleCreate}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="accounting-credit-notes-1" className="block text-small text-muted mb-1">Type</label>
              <select id="accounting-credit-notes-1"
                value={cnType}
                onChange={(e) => {
                  setCnType(e.target.value as CnType);
                  setPartnerId("");
                }}
                className="w-full h-10 rounded-control border border-line bg-surface px-3 text-body"
              >
                <option value="customer">Client</option>
                <option value="supplier">Fournisseur</option>
              </select>
            </div>
            <div>
              <label htmlFor="accounting-credit-notes-2" className="block text-small text-muted mb-1">
                {cnType === "customer" ? "Client" : "Fournisseur"}
              </label>
              <Select
                id="accounting-credit-notes-2"
                value={partnerId}
                onChange={(e) => setPartnerId(e.target.value)}
              >
                <option value="">— Choisir —</option>
                {partners.map((partner) => (
                  <option key={partner.id} value={partner.id}>
                    {partner.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <label htmlFor="accounting-credit-notes-3" className="block text-small text-muted mb-1">Montant HT</label>
              <NumberInput id="accounting-credit-notes-3"
                value={amountUntaxed}
                onChange={(v, raw) => setAmountUntaxed(raw === "" ? "" : String(v))}
                placeholder="0,00"
              />
            </div>
            <div>
              <label htmlFor="accounting-credit-notes-4" className="block text-small text-muted mb-1">TVA</label>
              <NumberInput id="accounting-credit-notes-4"
                value={taxAmount}
                onChange={(v, raw) => setTaxAmount(raw === "" ? "" : String(v))}
                placeholder="0,00"
              />
            </div>
            <div>
              <label htmlFor="accounting-credit-notes-5" className="block text-small text-muted mb-1">Montant TTC</label>
              <NumberInput id="accounting-credit-notes-5"
                value={amountTotal}
                onChange={(v, raw) => setAmountTotal(raw === "" ? "" : String(v))}
                placeholder="0,00"
              />
            </div>
            <div>
              <label htmlFor="accounting-credit-notes-6" className="block text-small text-muted mb-1">Date</label>
              <Input id="accounting-credit-notes-6"
                type="date"
                value={creditDate}
                onChange={(e) => setCreditDate(e.target.value)}
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="accounting-credit-notes-7" className="block text-small text-muted mb-1">Motif</label>
              <Input id="accounting-credit-notes-7"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Retour marchandise, facture erronée…"
              />
            </div>
        </div>
      </FormDialog>

      <FormDialog
        open={openApply}
        onOpenChange={setOpenApply}
        title="Imputer un avoir sur une facture"
        error={error}
        pending={applyCn.isPending}
        submitLabel="Imputer"
        onSubmit={handleApply}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="accounting-credit-notes-8" className="block text-small text-muted mb-1">Avoir (ID)</label>
              <Input id="accounting-credit-notes-8" value={applyId} readOnly className="bg-subtle" />
            </div>
            <div>
              <label htmlFor="accounting-credit-notes-9" className="block text-small text-muted mb-1">Facture (ID)</label>
              <Input id="accounting-credit-notes-9"
                value={applyInvoiceId}
                onChange={(e) => setApplyInvoiceId(e.target.value)}
                placeholder="ex. 105"
              />
            </div>
            <div>
              <label htmlFor="accounting-credit-notes-10" className="block text-small text-muted mb-1">
                Montant à imputer
              </label>
              <NumberInput id="accounting-credit-notes-10"
                value={applyAmount}
                onChange={(v, raw) => setApplyAmount(raw === "" ? "" : String(v))}
                placeholder="vide = total"
              />
            </div>
            <p className="text-small text-muted sm:col-span-2">
              Par défaut le montant total de l’avoir est imputé (plafonné par le solde de la facture).
            </p>
        </div>
      </FormDialog>
    </div>
  );
}
