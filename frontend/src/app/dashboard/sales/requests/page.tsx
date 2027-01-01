/**
 * Demandes de devis reçues du site : liste, détail et création du devis.
 */
"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import { EntityTable } from "@/components/ui/entity-table";
import { FormScreen } from "@/components/ui/form-screen";
import { PageHeader } from "@/components/ui/page-header";
import { RowsSkeleton } from "@/components/ui/skeleton";
import { usePermission } from "@/hooks/useAuth";
import { usePagedList } from "@/hooks/usePagedList";
import {
  useCreateQuoteFromRequest,
  useUpdateWebRequest,
  useWebRequest,
  WEB_REQUEST_STATUS,
  WEB_REQUESTS_KEY,
  type WebRequest,
  type WebRequestStatus,
} from "@/hooks/useWebRequests";
import { handleApiError } from "@/lib/api/client";
import { cn, formatDate, formatNumber, TONE_CLASSES } from "@/lib/utils";

const PAGE_SIZE = 20;
const PATH = "/dashboard/sales/requests";

const FILTERS = [
  ["open", "À traiter"],
  ["quoted", "Devis établi"],
  ["closed", "Sans suite"],
  ["", "Toutes"],
] as const;

const CHANNELS: Record<string, string> = {
  email: "E-mail",
  whatsapp: "WhatsApp",
  phone: "Téléphone",
};

function RequestStatus({ status }: { status: WebRequestStatus }) {
  const { label, tone } = WEB_REQUEST_STATUS[status];
  return (
    <span
      className={cn(
        "inline-block whitespace-nowrap rounded-chip px-2 py-0.5 text-tiny font-medium",
        TONE_CLASSES[tone],
      )}
    >
      {label}
    </span>
  );
}

export default function WebRequestsPage() {
  return (
    <Suspense fallback={<RowsSkeleton />}>
      <WebRequests />
    </Suspense>
  );
}

function WebRequests() {
  const router = useRouter();
  const openId = Number(useSearchParams().get("id")) || null;
  const [status, setStatus] = useState<string>("open");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const { data, isLoading, error } = usePagedList<WebRequest>({
    queryKey: WEB_REQUESTS_KEY,
    endpoint: "/sales/web-requests",
    page,
    pageSize: PAGE_SIZE,
    search,
    filters: { status },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Ventes"
        title="Demandes du site"
        subtitle="Demandes de devis envoyées depuis le site web, à transformer en devis."
      />

      <EntityTable
        columns={[
          {
            key: "customer",
            header: "Client",
            render: (row) => (
              <>
                {/* Lien plutôt que simple ligne cliquable : utilisable au clavier. */}
                <Link
                  href={`${PATH}?id=${row.id}`}
                  scroll={false}
                  className="font-medium text-ink hover:underline"
                >
                  {row.company_name || row.full_name}
                </Link>
                <span className="block tabular-nums text-tiny text-muted">{row.reference}</span>
              </>
            ),
          },
          { key: "phone", header: "Téléphone", render: (row) => row.phone },
          { key: "city", header: "Ville", render: (row) => row.city ?? row.locality ?? "—" },
          { key: "items", header: "Produits", align: "right", render: (row) => row.items.length },
          { key: "date", header: "Reçue le", render: (row) => formatDate(row.requested_at) },
          {
            key: "status",
            header: "État",
            render: (row) => (
              <>
                <RequestStatus status={row.status} />
                {row.quote && (
                  <span className="mt-0.5 block tabular-nums text-tiny text-muted">
                    {row.quote.reference}
                  </span>
                )}
              </>
            ),
          },
        ]}
        rows={data?.items ?? []}
        rowKey={(row) => row.id}
        loading={isLoading}
        error={error ? handleApiError(error).message : null}
        emptyLabel={status === "open" ? "Aucune demande à traiter." : "Aucune demande."}
        onRowClick={(row) => router.push(`${PATH}?id=${row.id}`, { scroll: false })}
        search={search}
        onSearchChange={(value) => {
          setSearch(value);
          setPage(1);
        }}
        searchPlaceholder="Client, téléphone, référence…"
        toolbar={
          <div className="flex flex-wrap gap-1" role="group" aria-label="Filtrer par état">
            {FILTERS.map(([value, label]) => (
              <Button
                key={label}
                size="sm"
                variant={status === value ? "default" : "outline"}
                aria-pressed={status === value}
                onClick={() => {
                  setStatus(value);
                  setPage(1);
                }}
              >
                {label}
              </Button>
            ))}
          </div>
        }
        page={page}
        pageCount={Math.max(1, Math.ceil((data?.total ?? 0) / PAGE_SIZE))}
        total={data?.total}
        onPageChange={setPage}
      />

      {openId && (
        <RequestScreen
          key={openId}
          requestId={openId}
          onClose={() => router.replace(PATH, { scroll: false })}
        />
      )}
    </div>
  );
}

function RequestScreen({ requestId, onClose }: { requestId: number; onClose: () => void }) {
  const router = useRouter();
  const can = usePermission();
  const { data: request, error: loadError } = useWebRequest(requestId);
  const update = useUpdateWebRequest();
  const createQuote = useCreateQuoteFromRequest();
  const failure = loadError ?? update.error ?? createQuote.error;

  const changeStatus = (status: WebRequestStatus) => update.mutate({ id: requestId, status });
  const openQuote = () =>
    createQuote.mutate(requestId, {
      onSuccess: ({ quote_id }) => router.push(`/dashboard/sales/quotes/new?id=${quote_id}`),
    });

  const details: [string, React.ReactNode][] = request
    ? [
        ["Contact", request.full_name],
        [
          "Téléphone",
          <a key="tel" href={`tel:${request.phone}`} className="text-primary hover:underline">
            {request.phone}
          </a>,
        ],
        ["E-mail", request.email],
        ["Lieu", [request.city, request.locality].filter(Boolean).join(" — ")],
        ["Réponse souhaitée", CHANNELS[request.response_channel ?? ""]],
        [
          "Livraison",
          request.delivery_requested ? request.delivery_location || "Demandée" : "Non demandée",
        ],
      ]
    : [];

  return (
    <FormScreen
      open
      routed
      onOpenChange={(open) => !open && onClose()}
      title={request ? request.company_name || request.full_name : "Demande du site"}
      description={
        request
          ? `${request.reference} · reçue le ${new Date(request.requested_at).toLocaleString("fr-FR", { dateStyle: "long", timeStyle: "short" })}`
          : undefined
      }
      error={failure ? handleApiError(failure).message : undefined}
    >
      {!request ? (
        !loadError && <RowsSkeleton rows={4} />
      ) : (
        <>
          <RequestStatus status={request.status} />
          <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
            {details.map(
              ([label, value]) =>
                value && (
                  <div key={label}>
                    <dt className="text-small text-muted">{label}</dt>
                    <dd className="break-words text-body text-ink">{value}</dd>
                  </div>
                ),
            )}
          </dl>
          {request.notes && (
            <p className="whitespace-pre-line rounded-control bg-subtle px-3 py-2 text-body text-ink">
              {request.notes}
            </p>
          )}

          <div>
            <h2 className="text-body font-semibold text-ink">Produits demandés</h2>
            <ul className="mt-2 divide-y divide-line rounded-control border border-line">
              {request.items.map((item, index) => (
                <li key={index} className="flex items-start justify-between gap-4 px-3 py-2">
                  <span className="min-w-0 text-body text-ink">
                    {item.product_name}
                    {(item.product_reference || item.note) && (
                      <span className="block text-small text-muted">
                        {[item.product_reference, item.note].filter(Boolean).join(" · ")}
                      </span>
                    )}
                  </span>
                  <span className="shrink-0 text-body font-medium text-ink">
                    {formatNumber(item.quantity, Number.isInteger(item.quantity) ? 0 : 2)}{" "}
                    {item.unit_label ?? item.unit_code ?? ""}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="flex flex-col-reverse gap-2 border-t border-line pt-4 sm:flex-row sm:justify-end">
            {!request.quote && can("quote:edit") && (
              <>
                {request.status === "closed" ? (
                  <Button
                    variant="outline"
                    disabled={update.isPending}
                    onClick={() => changeStatus("in_progress")}
                  >
                    Rouvrir
                  </Button>
                ) : (
                  <Button
                    variant="outline"
                    disabled={update.isPending}
                    onClick={() => changeStatus("closed")}
                  >
                    Classer sans suite
                  </Button>
                )}
                {request.status === "new" && (
                  <Button
                    variant="outline"
                    disabled={update.isPending}
                    onClick={() => changeStatus("in_progress")}
                  >
                    Prendre en charge
                  </Button>
                )}
              </>
            )}
            {request.quote ? (
              <Link
                href={`/dashboard/sales/quotes/new?id=${request.quote.id}`}
                className={buttonVariants()}
              >
                Ouvrir le devis {request.quote.reference}
              </Link>
            ) : (
              request.status !== "closed" &&
              can("quote:create") && (
                <Button loading={createQuote.isPending} onClick={openQuote}>
                  Créer le devis
                </Button>
              )
            )}
          </div>
        </>
      )}
    </FormScreen>
  );
}
