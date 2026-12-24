/**
 * PaymentDialog — fenêtre d'encaissement d'une facture
 * (étape 4 du parcours de vente).
 *
 * Choix intégral / partiel (boutons radio), date, montant, méthode
 * (espèces, Mobile Money, virement, chèque, carte) et journal comptable
 * (caisse, banque…). Après enregistrement, le reçu PDF est proposé
 * (téléchargement nommé + aperçu) via printReceipt().
 */
"use client";
import { FormDialog } from "@/components/ui/form-dialog";
import { NumberInput } from "@/components/ui/number-input";

import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { useCreatePayment, useJournals } from "@/hooks/useOperations";
import { printReceipt } from "@/lib/api/pdf";

interface PaymentDialogProps {
  open: boolean;
  onClose: () => void;
  invoiceId: number;
  partnerId: number;
  remaining: number;
  currency: string;
}

const METHODS = [
  { value: "cash", label: "Espèces" },
  { value: "mobile_money", label: "Mobile Money" },
  { value: "bank_transfer", label: "Virement" },
  { value: "check", label: "Chèque" },
  { value: "card", label: "Carte" },
];

/** Journal suggéré par défaut selon la méthode de paiement. */
function suggestedJournalCode(
  journals: { code: string; name: string }[],
  method: string
): string {
  const codes = new Set(journals.map((j) => j.code));
  if (method === "cash" && codes.has("CAI")) return "CAI";
  if (method === "bank_transfer" || method === "check" || method === "card") {
    if (codes.has("BAN")) return "BAN";
  }
  if (method === "mobile_money") {
    const mobile = journals.find((j) =>
      /mobile|money|momo|mtn|moov|wave|orange/i.test(`${j.code} ${j.name}`)
    );
    if (mobile) return mobile.code;
    if (codes.has("BAN")) return "BAN";
  }
  return [...codes][0] ?? "";
}

export function PaymentDialog(props: PaymentDialogProps) {
  return <PaymentDialogBody {...props} />;
}
function PaymentDialogBody({
  open,
  onClose,
  invoiceId,
  partnerId,
  remaining,
  currency,
}: PaymentDialogProps) {
  const createPayment = useCreatePayment();
  const { data: journals = [] } = useJournals();
  const [mode, setMode] = useState<"full" | "partial">("full");
  const [amount, setAmount] = useState("");
  const [payDate, setPayDate] = useState("");
  const [method, setMethod] = useState("cash");
  const [journalCode, setJournalCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [justPaidId, setJustPaidId] = useState<number | null>(null);

  useEffect(() => {
    if (open) {
      setMode("full");
      setAmount(String(remaining));
      setPayDate(new Date().toISOString().slice(0, 10));
      setMethod("cash");
      setError(null);
      setJustPaidId(null);
    }
  }, [open, remaining]);

  useEffect(() => {
    if (open && journals.length > 0) {
      setJournalCode((current) => {
        const known = journals.some((j) => j.code === current);
        if (current && known) return current;
        return suggestedJournalCode(journals, method);
      });
    }
  }, [open, journals, method]);

  const parsedAmount = useMemo(
    () => parseFloat(amount.replace(",", ".")),
    [amount]
  );
  const handleModeChange = (next: "full" | "partial") => {
    setMode(next);
    setError(null);
    if (next === "full") setAmount(String(remaining));
  };

  const handleSubmit = async () => {
    setError(null);
    if (!parsedAmount || parsedAmount <= 0) {
      return setError("Saisissez un montant positif.");
    }
    if (parsedAmount > remaining + 0.005) {
      return setError("Le montant dépasse le reste dû.");
    }
    if (!payDate) {
      return setError("Choisissez la date du paiement.");
    }
    try {
      const payment = await createPayment.mutateAsync({
        partner_id: partnerId,
        invoice_id: invoiceId,
        method,
        amount: parsedAmount,
        payment_date: payDate,
        journal_code: journalCode || undefined,
        direction: "in",
      });
      setJustPaidId(payment.id);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      setError(
        typeof detail === "string"
          ? detail
          : "Erreur lors de l'enregistrement du paiement"
      );
    }
  };

  return (
    <FormDialog
      open={open}
      onOpenChange={(next) => !next && onClose()}
      title="Enregistrer un paiement"
      description={`Reste dû : ${remaining} ${currency}`}
      size="sm"
      error={error}
      pending={createPayment.isPending}
      submitLabel="Encaisser"
      onSubmit={justPaidId ? undefined : handleSubmit}
    >
      <PaymentFields
        onClose={onClose}
        remaining={remaining}
        justPaidId={justPaidId}
        mode={mode}
        onModeChange={handleModeChange}
        payDate={payDate}
        onPayDateChange={setPayDate}
        amount={amount}
        onAmountChange={setAmount}
        method={method}
        onMethodChange={setMethod}
        journalCode={journalCode}
        onJournalChange={setJournalCode}
        journals={journals}
      />
    </FormDialog>
  );
}

interface PaymentFieldsProps {
  onClose: () => void;
  remaining: number;
  justPaidId: number | null;
  mode: "full" | "partial";
  onModeChange: (next: "full" | "partial") => void;
  payDate: string;
  onPayDateChange: (v: string) => void;
  amount: string;
  onAmountChange: (v: string) => void;
  method: string;
  onMethodChange: (v: string) => void;
  journalCode: string;
  onJournalChange: (v: string) => void;
  journals: { code: string; name: string }[];
}

function PaymentFields(p: PaymentFieldsProps) {
  return (
    <>
      {p.justPaidId ? (
        <div className="space-y-3 rounded-control bg-success-soft p-4 text-body text-success">
          <p className="font-medium">Paiement enregistré avec succès.</p>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => printReceipt(p.justPaidId as number)}>
              Imprimer le reçu
            </Button>
            <Button size="sm" variant="outline" onClick={p.onClose}>
              Fermer
            </Button>
          </div>
        </div>
      ) : (
        <>
          <fieldset className="text-body">
            <legend className="mb-1 text-small font-medium text-muted">
              Type de paiement
            </legend>
            <div className="flex gap-4">
              <label className="flex items-center gap-2">
                <input
                  type="radio"
                  name="pay-mode"
                  checked={p.mode === "full"}
                  onChange={() => p.onModeChange("full")}
                />
                Intégral
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="radio"
                  name="pay-mode"
                  checked={p.mode === "partial"}
                  onChange={() => p.onModeChange("partial")}
                />
                Partiel
              </label>
            </div>
          </fieldset>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="sales-paymentdialog-1" className="block text-small font-medium text-muted">
                Date
              </label>
              <input id="sales-paymentdialog-1"
                type="date"
                value={p.payDate}
                onChange={(e) => p.onPayDateChange(e.target.value)}
                className="mt-1 w-full rounded-control border border-line px-3 py-2 text-body"
              />
            </div>
            <div>
              <label htmlFor="sales-paymentdialog-2" className="block text-small font-medium text-muted">
                Montant
              </label>
              <NumberInput id="sales-paymentdialog-2"
                min="0"
                step="any"
                value={p.amount}
                readOnly={p.mode === "full"}
                onChange={(v, raw) => p.onAmountChange(raw === "" ? "" : String(v))}
                placeholder={String(p.remaining)}
                className="mt-1 w-full rounded-control border border-line px-3 py-2 text-body disabled:bg-subtle"
              />
            </div>
          </div>

          <div>
            <label htmlFor="sales-paymentdialog-3" className="block text-small font-medium text-muted">
              Méthode
            </label>
            <select id="sales-paymentdialog-3"
              value={p.method}
              onChange={(e) => p.onMethodChange(e.target.value)}
              className="mt-1 w-full rounded-control border border-line px-3 py-2 text-body"
            >
              {METHODS.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-small font-medium text-muted">
              Journal comptable
            </label>
            {p.journals.length > 0 ? (
              <>
                <select aria-label="Journal comptable"
                  value={p.journalCode}
                  onChange={(e) => p.onJournalChange(e.target.value)}
                  className="mt-1 w-full rounded-control border border-line px-3 py-2 text-body"
                >
                  {p.journals.map((j) => (
                    <option key={j.code} value={j.code}>
                      {j.code} — {j.name}
                    </option>
                  ))}
                </select>
                <p className="mt-1 text-small text-muted">
                  Registre où le paiement sera comptabilisé (caisse, banque…).
                </p>
              </>
            ) : (
              <p className="mt-1 text-small text-muted">
                Journal déduit automatiquement du mode de paiement
                (comptabilisation automatique).
              </p>
            )}
          </div>

        </>
      )}
    </>
  );
}


