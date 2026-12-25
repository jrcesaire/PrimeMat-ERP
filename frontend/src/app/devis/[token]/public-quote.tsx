"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Download, Loader2 } from "lucide-react";

import { Button, buttonVariants } from "@/components/ui/button";
import { FormDialog } from "@/components/ui/form-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Notice } from "@/components/ui/notice";
import { formatCurrency, formatDate, formatNumber } from "@/lib/utils";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
const OFFLINE = "Connexion impossible. Vérifiez votre réseau, puis réessayez.";

interface QuoteLine {
  section: string | null;
  name: string;
  variant: string | null;
  description: string | null;
  cuts: string[];
  /** Déjà mise en forme, comme sur le PDF. */
  quantity: string;
  unit: string | null;
  unit_price: number;
  discount_percent: number;
  subtotal: number;
}

interface PublicQuoteData {
  reference: string;
  customer: string | null;
  quote_date: string | null;
  valid_until: string | null;
  terms: string | null;
  lines: QuoteLine[];
  amount_untaxed: number;
  discount_amount: number;
  tax_amount: number;
  shipping_amount: number;
  shipping_included: boolean;
  amount_total: number;
  version: string;
  state: "open" | "accepted" | "confirmed" | "expired" | "cancelled";
  accepted_at: string | null;
  company: { name: string; logo: string | null; phone: string | null; email: string | null };
}

/** Appel sans compte : `fetch` nu, pour ne jamais joindre une session de l'ERP. */
async function request(path: string, body?: unknown) {
  const response = await fetch(`${API_URL}/public/quotes/${path}`, {
    cache: "no-store",
    credentials: "omit",
    ...(body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {}),
  });
  const data = await response.json().catch(() => null);
  return { ok: response.ok, status: response.status, data };
}

const errorText = (data: unknown) => {
  const detail = (data as { detail?: unknown } | null)?.detail;
  return typeof detail === "string" ? detail : "Une erreur est survenue. Réessayez.";
};

export function PublicQuote({ token }: { token: string }) {
  const [quote, setQuote] = useState<PublicQuoteData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [name, setName] = useState("");
  const [pending, setPending] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);
  const path = encodeURIComponent(token);

  const load = useCallback(async () => {
    setError(null);
    try {
      const { ok, data } = await request(path);
      if (ok) setQuote(data);
      else setError(errorText(data));
    } catch {
      setError(OFFLINE);
    }
  }, [path]);

  useEffect(() => {
    void load();
  }, [load]);

  const accept = async () => {
    if (!quote) return;
    setPending(true);
    setRefusal(null);
    try {
      const { ok, status, data } = await request(`${path}/accept`, {
        name: name.trim(),
        version: quote.version,
      });
      if (ok) {
        setQuote(data);
        setConfirming(false);
        window.scrollTo({ top: 0 });
      } else {
        setRefusal(errorText(data));
        // Devis modifié entre-temps : la page montre la nouvelle version.
        if (status === 409) await load();
      }
    } catch {
      setRefusal(OFFLINE);
    } finally {
      setPending(false);
    }
  };

  if (!quote) {
    return (
      <main className="flex min-h-dvh flex-col items-center justify-center gap-4 bg-canvas p-6 text-center">
        {error ? (
          <>
            <h1 className="text-page font-semibold text-ink">Devis indisponible</h1>
            <p className="max-w-md text-body text-muted" role="alert">
              {error}
              {error !== OFFLINE && " Demandez un nouveau lien à votre commercial."}
            </p>
            {error === OFFLINE && <Button onClick={() => void load()}>Réessayer</Button>}
          </>
        ) : (
          <p role="status" className="flex items-center gap-2 text-body text-muted">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Ouverture du devis…
          </p>
        )}
      </main>
    );
  }

  const { company } = quote;
  const totals: [string, string][] = [
    ["Sous-total HT", formatCurrency(quote.amount_untaxed)],
    ...(quote.discount_amount > 0
      ? [["Remise", `− ${formatCurrency(quote.discount_amount)}`] as [string, string]]
      : []),
    ...(quote.tax_amount > 0
      ? [["TVA", formatCurrency(quote.tax_amount)] as [string, string]]
      : []),
    ...(quote.shipping_included
      ? [["Livraison", "Incluse"] as [string, string]]
      : quote.shipping_amount > 0
        ? [["Livraison", formatCurrency(quote.shipping_amount)] as [string, string]]
        : []),
  ];
  const agreed = quote.state === "confirmed" || quote.state === "accepted";

  return (
    <div className="min-h-dvh bg-canvas">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-4xl items-center gap-3 px-4 py-4 sm:px-6">
          {company.logo && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={company.logo} alt="" className="h-10 w-auto max-w-32 object-contain" />
          )}
          <p className="text-title font-semibold text-ink">{company.name}</p>
        </div>
      </header>

      <main className="mx-auto max-w-4xl space-y-6 px-4 py-6 sm:px-6 sm:py-8">
        {agreed && (
          <div
            role="status"
            className="flex items-start gap-3 rounded-card bg-success-soft p-4 text-success"
          >
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="text-body font-semibold">
                Devis validé
                {quote.accepted_at ? ` le ${formatDate(quote.accepted_at)}` : ""}
              </p>
              <p className="text-body">
                {quote.state === "confirmed"
                  ? "Votre commande est enregistrée. Nous préparons votre facture."
                  : "Votre accord est enregistré. Nous finalisons votre commande et revenons vers vous."}
              </p>
            </div>
          </div>
        )}
        {quote.state === "expired" && (
          <Notice tone="danger">
            La validité de ce devis est dépassée. Contactez-nous pour le faire renouveler.
          </Notice>
        )}
        {quote.state === "cancelled" && <Notice tone="danger">Ce devis a été annulé.</Notice>}

        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-page font-semibold leading-tight text-ink">
              Devis {quote.reference}
            </h1>
            <p className="mt-1 text-body text-muted">
              {[
                quote.customer,
                quote.quote_date && `établi le ${formatDate(quote.quote_date)}`,
                quote.valid_until && `valable jusqu'au ${formatDate(quote.valid_until)}`,
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          <a
            href={`${API_URL}/public/quotes/${path}/pdf`}
            target="_blank"
            rel="noreferrer"
            className={buttonVariants({ variant: "outline" })}
          >
            <Download className="h-4 w-4" aria-hidden="true" />
            Ouvrir le PDF
          </a>
        </div>

        <section
          aria-label="Détail du devis"
          className="overflow-hidden rounded-card border border-line bg-surface"
        >
          <ul className="divide-y divide-line">
            {quote.lines.map((line, index) => (
              <li key={index}>
                {line.section && line.section !== quote.lines[index - 1]?.section && (
                  <p className="border-b border-line bg-subtle px-4 py-2 text-small font-semibold text-ink sm:px-6">
                    {line.section}
                  </p>
                )}
                <div className="flex items-start justify-between gap-4 px-4 py-3 sm:px-6">
                  <div className="min-w-0">
                    <p className="break-words text-body font-medium text-ink">
                      {line.name}
                      {line.variant ? ` — ${line.variant}` : ""}
                    </p>
                    <p className="text-small text-muted">
                      {line.quantity} {line.unit} × {formatCurrency(line.unit_price)}
                      {line.discount_percent > 0 &&
                        ` · remise ${formatNumber(line.discount_percent, 0)} %`}
                    </p>
                    {line.cuts.length > 0 && (
                      <p className="text-small text-muted">{line.cuts.join(", ")}</p>
                    )}
                    {line.description && (
                      <p className="break-words text-small text-muted">{line.description}</p>
                    )}
                  </div>
                  <p className="shrink-0 text-body font-semibold text-ink">
                    {formatCurrency(line.subtotal)}
                  </p>
                </div>
              </li>
            ))}
          </ul>
          <dl className="space-y-1.5 border-t border-line px-4 py-4 sm:ml-auto sm:max-w-sm sm:px-6">
            {totals.map(([label, value]) => (
              <div key={label} className="flex justify-between gap-4 text-body">
                <dt className="text-muted">{label}</dt>
                <dd className="text-ink">{value}</dd>
              </div>
            ))}
            <div className="flex justify-between gap-4 border-t border-line pt-2 text-title font-semibold text-ink">
              <dt>Total</dt>
              <dd>{formatCurrency(quote.amount_total)}</dd>
            </div>
          </dl>
        </section>

        {quote.terms && (
          <section>
            <h2 className="text-body font-semibold text-ink">Conditions</h2>
            <p className="mt-1 whitespace-pre-line text-body text-muted">{quote.terms}</p>
          </section>
        )}

        {quote.state === "open" && (
          <div className="sticky bottom-0 -mx-4 border-t border-line bg-canvas px-4 py-4 sm:static sm:mx-0 sm:border-0 sm:p-0">
            <Button
              variant="success"
              size="lg"
              className="w-full sm:w-auto"
              onClick={() => {
                setRefusal(null);
                setConfirming(true);
              }}
            >
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
              Valider ce devis
            </Button>
          </div>
        )}

        {(company.phone || company.email) && (
          <p className="text-body text-muted">
            Une question ?{" "}
            {company.phone && (
              <a
                href={`tel:${company.phone.replace(/\s/g, "")}`}
                className="text-primary underline"
              >
                {company.phone}
              </a>
            )}
            {company.phone && company.email && " ou "}
            {company.email && (
              <a href={`mailto:${company.email}`} className="break-all text-primary underline">
                {company.email}
              </a>
            )}
          </p>
        )}
      </main>

      <FormDialog
        open={confirming}
        onOpenChange={setConfirming}
        title={`Valider le devis ${quote.reference}`}
        description={`Montant total : ${formatCurrency(quote.amount_total)}`}
        size="sm"
        error={refusal}
        onSubmit={accept}
        submitLabel="Je valide le devis"
        pending={pending}
        submitDisabled={name.trim().length < 2 || quote.state !== "open"}
      >
        <p className="text-body text-muted">
          En validant, vous passez commande des articles de ce devis à {company.name}.
        </p>
        <div>
          <Label htmlFor="accept-name">Votre nom</Label>
          <Input
            id="accept-name"
            className="mt-1"
            value={name}
            onChange={(event) => setName(event.target.value)}
            autoComplete="name"
            maxLength={200}
            required
          />
        </div>
      </FormDialog>
    </div>
  );
}
