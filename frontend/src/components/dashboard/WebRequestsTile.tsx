/**
 * Tuile « Devis reçus du site » du tableau de bord : demandes à traiter, les
 * plus récentes d'abord. Placée sous les livraisons prévues.
 */
"use client";

import Link from "next/link";
import { ChevronRight, Globe, MapPin, Package } from "lucide-react";

import { useOpenWebRequests, WEB_REQUEST_STATUS } from "@/hooks/useWebRequests";
import { cn, formatDate, TONE_CLASSES } from "@/lib/utils";

export function WebRequestsTile({ className }: { className?: string }) {
  const { data, isLoading, isError } = useOpenWebRequests();
  const requests = data?.items ?? [];

  return (
    <section
      aria-labelledby="web-requests-title"
      className={cn("planned-tile flex flex-col rounded-card bg-surface p-4", className)}
    >
      <div className="flex shrink-0 items-center justify-between gap-2">
        <h2
          id="web-requests-title"
          className="flex items-center gap-2 text-body font-semibold text-ink"
        >
          <Globe className="h-4 w-4 text-primary" />
          Devis reçus du site
        </h2>
        <span className="rounded-chip bg-primary-soft px-2 py-0.5 text-micro font-medium text-primary">
          {data?.total ?? 0}
        </span>
      </div>

      <div className="planned-scroll mt-3 min-h-0 flex-1 overflow-y-auto pr-1">
        {isLoading ? (
          <div className="space-y-2">
            {[0, 1].map((index) => (
              <div key={index} className="h-[74px] animate-pulse rounded-control bg-subtle" />
            ))}
          </div>
        ) : requests.length === 0 ? (
          <p className="rounded-control bg-subtle px-3 py-4 text-small text-muted">
            {isError
              ? "Demandes indisponibles pour le moment."
              : "Aucune demande à traiter. Les demandes envoyées depuis le site s'affichent ici."}
          </p>
        ) : (
          <ul className="space-y-2">
            {requests.map((request) => {
              const status = WEB_REQUEST_STATUS[request.status];
              const place = request.city ?? request.locality;
              return (
                <li key={request.id}>
                  <Link
                    href={`/dashboard/sales/requests?id=${request.id}`}
                    className="block rounded-control border border-line bg-canvas p-3 hover:border-primary/40"
                  >
                    <span className="flex items-start justify-between gap-2">
                      <span className="min-w-0">
                        <span className="block truncate text-small font-semibold text-ink">
                          {request.company_name || request.full_name}
                        </span>
                        <span className="block tabular-nums text-tiny text-muted">
                          {request.reference}
                        </span>
                      </span>
                      <span
                        className={cn(
                          "shrink-0 rounded-chip px-2 py-0.5 text-micro font-medium",
                          TONE_CLASSES[status.tone],
                        )}
                      >
                        {status.label}
                      </span>
                    </span>
                    <span className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-tiny text-muted">
                      <span className="flex items-center gap-1.5">
                        <Package className="h-3 w-3 shrink-0" />
                        {request.items.length} produit{request.items.length > 1 ? "s" : ""}
                      </span>
                      {place && (
                        <span className="flex min-w-0 items-center gap-1.5">
                          <MapPin className="h-3 w-3 shrink-0" />
                          <span className="truncate">{place}</span>
                        </span>
                      )}
                      <span className="ml-auto">{formatDate(request.requested_at)}</span>
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <Link
        href="/dashboard/sales/requests"
        className="mt-3 flex shrink-0 items-center justify-center gap-1 border-t border-line pt-2 text-small text-primary hover:underline"
      >
        Voir toutes les demandes
        <ChevronRight className="h-3 w-3" />
      </Link>
    </section>
  );
}
