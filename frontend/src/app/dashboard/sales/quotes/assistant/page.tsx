/**
 * Devis par IA — demande client (texte, photo, document) → brouillon de devis,
 * ajusté ensuite à la main ou par conversation.
 */
"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowRight, Plus } from "lucide-react";
import { ClientAutocomplete } from "@/components/crm/client-autocomplete";
import { RequestChat } from "@/components/sales/ai-quote/request-chat";
import { RequestForm } from "@/components/sales/ai-quote/request-form";
import { RequestLines } from "@/components/sales/ai-quote/request-lines";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import {
  useAiQuoteAction,
  useAiQuoteRequest,
  useAiQuoteRequests,
  useAiStatus,
  type AiQuoteAction,
} from "@/hooks/useAiQuotes";
import type { AiQuoteRequest } from "@/lib/ai-quotes";
import { handleApiError } from "@/lib/api/client";
import { formatCurrency } from "@/lib/utils";

const PATH = "/dashboard/sales/quotes/assistant";

export default function AiQuotePage() {
  return (
    <Suspense fallback={null}>
      <AiQuotePageInner />
    </Suspense>
  );
}

function AiQuotePageInner() {
  const router = useRouter();
  const requestId = Number(useSearchParams().get("id")) || null;
  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Ventes"
        title="Devis par IA"
        subtitle="Envoyez la demande du client, l’assistant prépare le brouillon avec les produits du catalogue."
        actions={
          requestId !== null && (
            <Link href={PATH}>
              <Button variant="outline">
                <Plus className="h-4 w-4" aria-hidden="true" />
                Nouvelle demande
              </Button>
            </Link>
          )
        }
      />
      {requestId === null ? (
        <StartScreen onCreated={(id) => router.push(`${PATH}?id=${id}`)} />
      ) : (
        <RequestScreen key={requestId} id={requestId} />
      )}
    </div>
  );
}

function ErrorAlert({ message }: { message: string }) {
  return <Alert className="border-danger/30 bg-danger-soft text-danger">{message}</Alert>;
}

function StartScreen({ onCreated }: { onCreated: (id: number) => void }) {
  const status = useAiStatus();
  const { data: requests = [] } = useAiQuoteRequests();
  if (status.error) return <ErrorAlert message={handleApiError(status.error).message} />;
  if (!status.data) return null;

  return (
    <>
      {status.data.configured ? (
        <RequestForm status={status.data} onCreated={onCreated} />
      ) : (
        <Alert className="border-warning/30 bg-warning-soft text-warning">
          L’assistant n’est pas encore configuré. Choisissez le fournisseur et le modèle dans{" "}
          <Link href="/dashboard/settings/assistant-ia" className="font-medium underline">
            Paramètres › Assistant IA
          </Link>
          .
        </Alert>
      )}

      {requests.length > 0 && (
        <Card className="p-0">
          <h2 className="border-b border-line px-4 py-3 text-title font-semibold text-ink">
            Demandes récentes
          </h2>
          <ul className="divide-y divide-line">
            {requests.map((r) => (
              <li key={r.id}>
                <Link
                  href={`${PATH}?id=${r.id}`}
                  className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 text-body hover:bg-subtle"
                >
                  <span className="min-w-40 flex-1 font-medium text-ink">
                    {r.partner_name ?? "Client à choisir"}
                  </span>
                  <span className="min-w-0 max-w-60 truncate text-muted">
                    {r.source_name ?? "Texte collé"}
                  </span>
                  {r.pending_count > 0 && (
                    <Badge variant="warning">{r.pending_count} à vérifier</Badge>
                  )}
                  <span className="text-muted">{r.quote_reference ?? "Pas encore de devis"}</span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}

function RequestScreen({ id }: { id: number }) {
  const { data: request, error: loadError } = useAiQuoteRequest(id);
  if (loadError) return <ErrorAlert message={handleApiError(loadError).message} />;
  if (!request) return <p className="text-body text-muted">Chargement…</p>;
  return <RequestEditor request={request} />;
}

function RequestEditor({ request }: { request: AiQuoteRequest }) {
  const action = useAiQuoteAction(request.id);
  const [error, setError] = useState<string | null>(null);
  const [changingClient, setChangingClient] = useState(false);
  const { quote } = request;
  const locked = quote !== null && quote.status !== "draft";
  const pending = request.lines.filter((line) => !line.ready).length;

  const run = async (next: AiQuoteAction): Promise<boolean> => {
    setError(null);
    try {
      await action.mutateAsync(next);
      return true;
    } catch (err) {
      setError(handleApiError(err).message);
      return false;
    }
  };

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
      <div className="space-y-4">
        {error && <ErrorAlert message={error} />}

        <Card className="p-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="min-w-60 flex-1">
              <p className="mb-1 text-small text-muted">Client</p>
              {request.partner_id !== null && !changingClient ? (
                <p className="text-body font-medium text-ink">
                  {request.partner_name}
                  {!locked && (
                    <button
                      type="button"
                      onClick={() => setChangingClient(true)}
                      className="ml-3 text-small font-normal text-primary hover:underline"
                    >
                      Changer
                    </button>
                  )}
                </p>
              ) : (
                <>
                  <ClientAutocomplete
                    value={null}
                    onChange={async (partnerId) => {
                      if (partnerId === null) return;
                      if (await run({ type: "partner", partnerId })) setChangingClient(false);
                    }}
                  />
                  {request.client_hint && (
                    <p className="mt-1 text-small text-muted">
                      Nom lu dans la demande : {request.client_hint}
                    </p>
                  )}
                </>
              )}
            </div>
            {quote ? (
              <div className="flex items-center gap-4">
                <div className="text-right">
                  <p className="text-small text-muted">{quote.reference}</p>
                  <p className="text-heading font-semibold text-ink">
                    {formatCurrency(quote.amount_total)}
                  </p>
                  {quote.tax_amount > 0 && (
                    <p className="text-small text-faint">
                      dont TVA {formatCurrency(quote.tax_amount)}
                    </p>
                  )}
                </div>
                <Link href={`/dashboard/sales/quotes/new?id=${quote.id}`}>
                  <Button>
                    Ouvrir le devis
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Button>
                </Link>
              </div>
            ) : (
              <p className="max-w-60 text-body text-muted">
                {request.partner_id === null
                  ? "Choisissez le client pour créer le brouillon."
                  : "Le brouillon sera créé dès qu’une ligne est validée."}
              </p>
            )}
          </div>
          {request.remarks && (
            <p className="mt-3 border-t border-line pt-3 text-small text-muted">
              Précision du client : {request.remarks}
            </p>
          )}
        </Card>

        <Card className="p-0">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="text-title font-semibold text-ink">Articles demandés</h2>
            {pending > 0 ? (
              <Badge variant="warning">{pending} à vérifier</Badge>
            ) : (
              <Badge variant="success">Tout est identifié</Badge>
            )}
          </div>
          <RequestLines
            lines={request.lines}
            locked={locked}
            busy={action.isPending}
            onAction={(next) => void run(next)}
          />
        </Card>
      </div>

      <RequestChat
        request={request}
        locked={locked}
        busy={action.isPending}
        pendingMessage={
          action.isPending && action.variables.type === "message" ? action.variables.message : null
        }
        onSend={(message) => run({ type: "message", message })}
        onUndo={() => void run({ type: "undo" })}
      />
    </div>
  );
}
